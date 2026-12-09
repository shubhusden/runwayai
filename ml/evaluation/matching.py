"""False-positive / false-negative analysis core (Phase 4). Pure Python + NumPy.

Predictions are matched to ground truth per image, greedily in descending
confidence, at an IoU threshold (0.5 by default, the mAP@0.5 convention).
Every prediction and every ground-truth box gets an outcome and, for errors,
a type that says *why* it is an error:

False positives
    ``duplicate``        same-class GT already matched by a stronger box
    ``class_confusion``  overlaps (IoU >= thr) a GT of another class
    ``localization``     same-class GT nearby but 0.1 <= IoU < thr
    ``background``       nothing there: pavement texture, shadow, joint, ...

False negatives
    ``wrong_class``        a prediction of another class covers it
    ``poor_localization``  a same-class prediction overlaps, but IoU < thr
    ``missed``             no prediction near it at all

Size buckets use the box area relative to the image, scaled to a 640 x 640
frame (the COCO 32^2 / 96^2 pixel limits): ``small`` < 0.25 %, ``medium`` <
2.25 %, else ``large``. Small objects are where FOD recall usually drops.

Because matching is greedy by confidence, whether a prediction is a true
positive never depends on lower-confidence predictions. That makes the
per-class threshold sweep exact: raising a threshold only removes rows.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Iterable

import numpy as np

from runway_cv.postprocess import box_iou

NEAR_IOU = 0.1
SMALL_RATIO = (32 * 32) / (640 * 640)
MEDIUM_RATIO = (96 * 96) / (640 * 640)

FP_TYPES = ("duplicate", "class_confusion", "localization", "background")
FN_TYPES = ("wrong_class", "poor_localization", "missed")


@dataclass
class Box:
    category: str
    xyxy: tuple[float, float, float, float]
    confidence: float | None = None  # None for ground truth and demo output


@dataclass
class PredRecord:
    image: str
    category: str
    confidence: float
    xyxy: tuple[float, float, float, float]
    outcome: str  # "tp" | "fp"
    error_type: str | None
    iou: float
    matched_gt: int | None


@dataclass
class GtRecord:
    image: str
    category: str
    xyxy: tuple[float, float, float, float]
    size: str
    outcome: str  # "tp" | "fn"
    error_type: str | None
    best_iou: float


@dataclass
class ImageMatch:
    image: str
    preds: list[PredRecord] = field(default_factory=list)
    gts: list[GtRecord] = field(default_factory=list)


def size_bucket(xyxy, width: int, height: int) -> str:
    ratio = max(0.0, (xyxy[2] - xyxy[0]) * (xyxy[3] - xyxy[1])) / float(width * height)
    if ratio < SMALL_RATIO:
        return "small"
    if ratio < MEDIUM_RATIO:
        return "medium"
    return "large"


def yolo_label_to_boxes(lines: Iterable[str], names: dict[int, str], width: int, height: int) -> list[Box]:
    """Parse YOLO ``cls cx cy w h`` (normalized) lines into pixel boxes."""
    out: list[Box] = []
    for line in lines:
        parts = line.split()
        if len(parts) != 5:
            continue
        cls, cx, cy, w, h = int(float(parts[0])), *map(float, parts[1:])
        if cls not in names:
            continue
        out.append(Box(names[cls], (
            (cx - w / 2) * width, (cy - h / 2) * height, (cx + w / 2) * width, (cy + h / 2) * height,
        )))
    return out


def match_image(
    image: str, preds: list[Box], gts: list[Box], width: int, height: int, iou_threshold: float = 0.5
) -> ImageMatch:
    order = sorted(range(len(preds)), key=lambda i: (-(preds[i].confidence or 0.0), i))
    p_xyxy = np.array([preds[i].xyxy for i in order], dtype=float).reshape(-1, 4)
    g_xyxy = np.array([g.xyxy for g in gts], dtype=float).reshape(-1, 4)
    ious = box_iou(p_xyxy, g_xyxy)
    g_cat = [g.category for g in gts]
    matched: dict[int, int] = {}  # gt index -> pred rank

    result = ImageMatch(image=image)
    for rank, i in enumerate(order):
        p = preds[i]
        row = ious[rank] if len(gts) else np.zeros(0)
        same = [j for j in range(len(gts)) if g_cat[j] == p.category]
        free = [j for j in same if j not in matched]
        best_free = max(free, key=lambda j: row[j], default=None)
        conf = float(p.confidence if p.confidence is not None else 1.0)
        if best_free is not None and row[best_free] >= iou_threshold:
            matched[best_free] = rank
            result.preds.append(PredRecord(image, p.category, conf, p.xyxy, "tp", None,
                                           float(row[best_free]), best_free))
            continue
        best_same = max((row[j] for j in same), default=0.0)
        best_other = max((row[j] for j in range(len(gts)) if g_cat[j] != p.category), default=0.0)
        if best_same >= iou_threshold:
            kind = "duplicate"
        elif best_other >= iou_threshold:
            kind = "class_confusion"
        elif best_same >= NEAR_IOU:
            kind = "localization"
        else:
            kind = "background"
        result.preds.append(PredRecord(image, p.category, conf, p.xyxy, "fp", kind,
                                       float(max(best_same, best_other)), None))

    for j, g in enumerate(gts):
        col = ious[:, j] if len(preds) else np.zeros(0)
        size = size_bucket(g.xyxy, width, height)
        if j in matched:
            result.gts.append(GtRecord(image, g.category, g.xyxy, size, "tp", None, float(col[matched[j]])))
            continue
        ranks_same = [r for r, i in enumerate(order) if preds[i].category == g.category]
        ranks_other = [r for r, i in enumerate(order) if preds[i].category != g.category]
        best_same = max((col[r] for r in ranks_same), default=0.0)
        best_other = max((col[r] for r in ranks_other), default=0.0)
        if best_other >= iou_threshold:
            kind = "wrong_class"
        elif best_same >= NEAR_IOU:
            kind = "poor_localization"
        else:
            kind = "missed"
        result.gts.append(GtRecord(image, g.category, g.xyxy, size, "fn", kind,
                                   float(max(best_same, best_other))))
    return result


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4)}


def summarize(matches: list[ImageMatch], categories: list[str]) -> dict:
    """Per-class and overall counts, error types, size recall and confusion."""
    per_class: dict[str, dict] = {}
    confusion: dict[str, Counter] = defaultdict(Counter)
    for m in matches:
        for g in m.gts:
            if g.outcome == "tp":
                confusion[g.category][g.category] += 1
            elif g.error_type == "wrong_class":
                # Which class took it: the best-overlapping other-class prediction.
                other = max((p for p in m.preds if p.category != g.category),
                            key=lambda p: float(box_iou(np.array([p.xyxy]), np.array([g.xyxy]))[0, 0]))
                confusion[g.category][other.category] += 1
            else:
                confusion[g.category]["(missed)"] += 1
        for p in m.preds:
            if p.outcome == "fp" and p.error_type in {"background", "localization"}:
                confusion["(background)"][p.category] += 1

    all_preds = [p for m in matches for p in m.preds]
    all_gts = [g for m in matches for g in m.gts]
    for c in categories:
        preds = [p for p in all_preds if p.category == c]
        gts = [g for g in all_gts if g.category == c]
        tp = sum(p.outcome == "tp" for p in preds)
        stats = _prf(tp, len(preds) - tp, sum(g.outcome == "fn" for g in gts))
        stats["ground_truth"] = len(gts)
        stats["fp_types"] = {t: sum(p.error_type == t for p in preds) for t in FP_TYPES}
        stats["fn_types"] = {t: sum(g.error_type == t for g in gts) for t in FN_TYPES}
        stats["recall_by_size"] = {}
        for size in ("small", "medium", "large"):
            sg = [g for g in gts if g.size == size]
            if sg:
                stats["recall_by_size"][size] = {
                    "ground_truth": len(sg),
                    "recall": round(sum(g.outcome == "tp" for g in sg) / len(sg), 4),
                }
        per_class[c] = stats

    tp = sum(p.outcome == "tp" for p in all_preds)
    overall = _prf(tp, len(all_preds) - tp, sum(g.outcome == "fn" for g in all_gts))
    overall["images"] = len(matches)
    overall["ground_truth"] = len(all_gts)
    overall["fp_types"] = dict(Counter(p.error_type for p in all_preds if p.outcome == "fp"))
    overall["fn_types"] = dict(Counter(g.error_type for g in all_gts if g.outcome == "fn"))
    return {
        "overall": overall,
        "per_class": per_class,
        "confusion": {k: dict(v) for k, v in sorted(confusion.items())},
    }


def sweep_thresholds(
    matches: list[ImageMatch],
    categories: list[str],
    thresholds: Iterable[float] | None = None,
    min_recall: dict[str, float] | None = None,
) -> dict:
    """Exact per-class P/R/F1 curve over confidence thresholds.

    The recommended threshold maximizes F1, subject to ``min_recall`` for that
    class when given (for example keep FOD recall >= 0.8 even if F1 drops).
    Classes without ground truth or predictions get no recommendation.
    """
    ts = sorted({round(float(t), 3) for t in (thresholds or np.arange(0.05, 0.951, 0.025))})
    min_recall = min_recall or {}
    out: dict[str, dict] = {}
    for c in categories:
        preds = [p for m in matches for p in m.preds if p.category == c]
        n_gt = sum(1 for m in matches for g in m.gts if g.category == c)
        curve = []
        for t in ts:
            kept = [p for p in preds if p.confidence >= t]
            tp = sum(p.outcome == "tp" for p in kept)
            curve.append({"threshold": t, **_prf(tp, len(kept) - tp, n_gt - tp)})
        rec = None
        if n_gt and preds:
            floor = min_recall.get(c)
            eligible = [pt for pt in curve if floor is None or pt["recall"] >= floor] or curve
            best = max(eligible, key=lambda pt: (pt["f1"], pt["recall"], -pt["threshold"]))
            rec = {**best, "min_recall_constraint": floor,
                   "constraint_met": floor is None or best["recall"] >= floor}
        out[c] = {"ground_truth": n_gt, "predictions": len(preds), "curve": curve, "recommended": rec}
    return out


def records_for_csv(matches: list[ImageMatch]) -> list[dict]:
    rows = []
    for m in matches:
        for p in m.preds:
            if p.outcome == "fp":
                rows.append({"image": p.image, "kind": "false_positive", "category": p.category,
                             "error_type": p.error_type, "confidence": round(p.confidence, 4),
                             "iou": round(p.iou, 4), "x1": p.xyxy[0], "y1": p.xyxy[1],
                             "x2": p.xyxy[2], "y2": p.xyxy[3], "size": ""})
        for g in m.gts:
            if g.outcome == "fn":
                rows.append({"image": g.image, "kind": "false_negative", "category": g.category,
                             "error_type": g.error_type, "confidence": "", "iou": round(g.best_iou, 4),
                             "x1": g.xyxy[0], "y1": g.xyxy[1], "x2": g.xyxy[2], "y2": g.xyxy[3],
                             "size": g.size})
    return rows


__all__ = [
    "Box", "GtRecord", "ImageMatch", "PredRecord", "FP_TYPES", "FN_TYPES",
    "match_image", "records_for_csv", "size_bucket", "summarize", "sweep_thresholds",
    "yolo_label_to_boxes",
]
