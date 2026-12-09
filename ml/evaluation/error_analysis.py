"""False-positive / false-negative analysis and per-class threshold tuning (Phase 4).

Runs the SAME detector code the inference service uses (preprocessing, tiling,
class mapping) over a labelled split, matches its boxes to the ground truth and
explains every error. Run from the repo root (no Docker):

    # 1. Tune per-class thresholds on the VALIDATION split and save them with the model
    python ml/evaluation/error_analysis.py --split val --device 0 --tune-thresholds --min-recall fod=0.8

    # 2. Report errors on the held-out TEST split at the tuned thresholds
    python ml/evaluation/error_analysis.py --split test --device 0 --save-examples 25

    # Pipeline check without a model (labelled demo heuristic, not a model score)
    python ml/evaluation/error_analysis.py --mode demo --split val

Outputs in ``--out`` (default ``ml/runs/error_analysis/<split>-<timestamp>/``):

* ``report.json``   precision / recall / F1 per class, FP and FN types, recall by
                    object size, class confusion, threshold sweep curves and the
                    recommended threshold per class
* ``errors.csv``    one row per false positive and false negative
* ``examples/``     the images with the most errors, drawn with GT (green),
                    true positives (blue), false positives (red) and misses (orange)

``--tune-thresholds`` writes ``tuned_thresholds`` into ``<weights>.json``; the
inference service applies them on its next start. Tuning on the test split is
refused: thresholds chosen on test data make the test metrics meaningless.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # ml/ on path

from evaluation.matching import (  # noqa: E402
    Box,
    ImageMatch,
    match_image,
    records_for_csv,
    summarize,
    sweep_thresholds,
    yolo_label_to_boxes,
)
from runway_cv.detectors import DetectorSettings, build_detector  # noqa: E402
from runway_cv.detectors.base import BaseDefectDetector  # noqa: E402
from runway_cv.postprocess import ClassThresholds  # noqa: E402
from runway_cv.preprocessing import ImageValidationError, PreprocessConfig, preprocess_image  # noqa: E402
from training.common import DEFAULT_DATA, DEFAULT_MODELS_DIR, DEFAULT_RUNS_DIR, load_data_yaml  # noqa: E402

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def split_dirs(data_yaml: Path, split: str) -> tuple[Path, Path]:
    data = load_data_yaml(data_yaml)
    root = Path(data.get("path") or data_yaml.parent)
    if not root.is_absolute():
        root = (data_yaml.parent / root).resolve()
    images = root / data.get(split, f"images/{split}")
    # Ultralytics convention: the labels path is the images path with its last
    # "images" folder renamed to "labels".
    parts = list(images.parts)
    if "images" in parts:
        i = len(parts) - 1 - parts[::-1].index("images")
        parts[i] = "labels"
        return images, Path(*parts)
    return images, root / "labels" / split


def predictions_for(detector: BaseDefectDetector, data: bytes, preprocess: PreprocessConfig):
    pre = preprocess_image(data, preprocess)
    dets = detector.detect(pre)
    boxes = [Box(d.category, (d.bbox.x1, d.bbox.y1, d.bbox.x2, d.bbox.y2), d.confidence) for d in dets]
    return pre, boxes


def run_analysis(
    detector: BaseDefectDetector,
    images_dir: Path,
    labels_dir: Path,
    names: dict[int, str],
    iou_threshold: float = 0.5,
    preprocess: PreprocessConfig | None = None,
    limit: int | None = None,
) -> tuple[list[ImageMatch], dict[str, tuple], list[str]]:
    """Detect + match every image. Returns matches, {image: (path, preds, gts)}, skipped."""
    preprocess = preprocess or PreprocessConfig()
    files = sorted(p for p in images_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS)
    if limit:
        files = files[:limit]
    matches: list[ImageMatch] = []
    raw: dict[str, tuple] = {}
    skipped: list[str] = []
    for path in files:
        try:
            pre, preds = predictions_for(detector, path.read_bytes(), preprocess)
        except ImageValidationError as exc:
            skipped.append(f"{path.name}: {exc}")
            continue
        w, h = pre.original_width, pre.original_height
        lbl = labels_dir / f"{path.stem}.txt"
        lines = lbl.read_text(encoding="utf-8").splitlines() if lbl.is_file() else []
        gts = yolo_label_to_boxes(lines, names, w, h)
        matches.append(match_image(path.name, preds, gts, w, h, iou_threshold))
        raw[path.name] = (path, preds, gts, w, h)
    return matches, raw, skipped


def rematch(raw: dict[str, tuple], thresholds: ClassThresholds, iou_threshold: float) -> list[ImageMatch]:
    """Matches at operating thresholds (drops predictions below each class threshold)."""
    out = []
    for name, (_path, preds, gts, w, h) in raw.items():
        kept = [p for p in preds if p.confidence is None or thresholds.accepts(p.category, p.confidence)]
        out.append(match_image(name, kept, gts, w, h, iou_threshold))
    return out


def save_examples(matches: list[ImageMatch], raw: dict[str, tuple], out_dir: Path, n: int) -> list[str]:
    import cv2  # noqa: PLC0415

    def errors(m: ImageMatch) -> int:
        return sum(p.outcome == "fp" for p in m.preds) + sum(g.outcome == "fn" for g in m.gts)

    worst = sorted((m for m in matches if errors(m)), key=lambda m: (-errors(m), m.image))[:n]
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for m in worst:
        path = raw[m.image][0]
        pre = preprocess_image(path.read_bytes())
        img = pre.image_bgr.copy()
        thick = max(2, round(max(img.shape[:2]) / 500))

        def rect(xyxy, color, label):
            p1, p2 = (round(xyxy[0]), round(xyxy[1])), (round(xyxy[2]), round(xyxy[3]))
            cv2.rectangle(img, p1, p2, color, thick)
            cv2.putText(img, label, (p1[0], max(12, p1[1] - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1,
                        cv2.LINE_AA)

        for g in m.gts:
            rect(g.xyxy, (0, 200, 0) if g.outcome == "tp" else (0, 140, 255),
                 f"GT {g.category}" if g.outcome == "tp" else f"MISS {g.category} ({g.error_type})")
        for p in m.preds:
            if p.outcome == "tp":
                rect(p.xyxy, (255, 120, 0), f"TP {p.confidence:.2f}")
            else:
                rect(p.xyxy, (0, 0, 255), f"FP {p.category} {p.confidence:.2f} ({p.error_type})")
        dest = out_dir / f"{errors(m):03d}_{Path(m.image).stem}.jpg"
        cv2.imwrite(str(dest), img)
        written.append(dest.name)
    return written


def write_tuned_thresholds(weights: Path, sweep: dict, meta: dict) -> Path:
    sidecar = weights.with_suffix(weights.suffix + ".json")
    data = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else {}
    tuned = {c: s["recommended"]["threshold"] for c, s in sweep.items() if s["recommended"]}
    data["tuned_thresholds"] = tuned
    data["threshold_tuning"] = meta
    sidecar.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return sidecar


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", type=Path, default=DEFAULT_MODELS_DIR / "runway_defect_yolo.pt")
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--split", default="val", choices=["val", "test"])
    ap.add_argument("--mode", default="yolo", choices=["yolo", "demo"])
    ap.add_argument("--iou", type=float, default=0.5, help="IoU for a match (mAP@0.5 convention)")
    ap.add_argument("--sweep-floor", type=float, default=0.05, help="lowest confidence collected for the sweep")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", default="0")
    ap.add_argument("--tile-size", type=int, default=0, help="evaluate with tiled inference (match the service)")
    ap.add_argument("--clahe", action="store_true", help="evaluate with CLAHE preprocessing")
    ap.add_argument("--tune-thresholds", action="store_true", help="save recommended thresholds to the sidecar")
    ap.add_argument("--min-recall", default="", help='per-class recall floor, e.g. "fod=0.8"')
    ap.add_argument("--save-examples", type=int, default=12, help="annotated worst images to save (0 = none)")
    ap.add_argument("--limit", type=int, help="only the first N images (quick check)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--force", action="store_true", help="allow --tune-thresholds on the test split")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.tune_thresholds and args.split == "test" and not args.force:
        print("Refusing to tune thresholds on the test split; use --split val.", file=sys.stderr)
        return 2
    if args.tune_thresholds and args.mode == "demo":
        print("Demo output has no confidence; there is nothing to tune.", file=sys.stderr)
        return 2

    names = load_data_yaml(args.data)["names"]
    categories = [names[i] for i in sorted(names)]
    images_dir, labels_dir = split_dirs(args.data, args.split)
    if not images_dir.is_dir():
        print(f"No images at {images_dir}. Run ml/datasets/prepare_dataset.py first.", file=sys.stderr)
        return 2

    settings = DetectorSettings(mode=args.mode, weights_path=str(args.weights), confidence_threshold=0.35,
                                image_size=args.imgsz, device=args.device, tile_size=args.tile_size)
    detector = build_detector(settings)
    operating = getattr(detector, "thresholds", ClassThresholds())
    if args.mode == "yolo":
        # Collect everything above the floor; operating thresholds are applied afterwards.
        detector.thresholds = ClassThresholds(default=args.sweep_floor)

    matches_all, raw, skipped = run_analysis(
        detector, images_dir, labels_dir, names, args.iou,
        PreprocessConfig(apply_clahe=args.clahe), args.limit,
    )
    if not matches_all:
        print("No images could be analysed.", file=sys.stderr)
        return 2

    is_demo = detector.mode == "demo"
    operating_matches = matches_all if is_demo else rematch(raw, operating, args.iou)
    sweep = {} if is_demo else sweep_thresholds(matches_all, categories,
                                                min_recall=ClassThresholds.parse(args.min_recall))
    stamp = datetime.now(timezone.utc)
    out = args.out or DEFAULT_RUNS_DIR / "error_analysis" / f"{args.split}-{stamp:%Y%m%d-%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)

    report = {
        "generated_at": stamp.isoformat(),
        "split": args.split,
        "inference_mode": detector.mode,
        "model_version": detector.model_version,
        "demo_notice": "DEMO heuristic output, not a model: use only to check the pipeline." if is_demo else None,
        "iou_threshold": args.iou,
        "detector_params": detector.analysis_params(),
        "operating_thresholds": None if is_demo else operating.as_dict(),
        "at_operating_thresholds": summarize(operating_matches, categories),
        "threshold_sweep": sweep,
        "recommended_thresholds": {c: s["recommended"]["threshold"] for c, s in sweep.items() if s["recommended"]},
        "skipped_images": skipped,
        "note": "Dataset metrics only; not a certification of field performance.",
    }
    if sweep:
        tuned = ClassThresholds(default=operating.default, per_class=report["recommended_thresholds"])
        report["at_recommended_thresholds"] = summarize(rematch(raw, tuned, args.iou), categories)

    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    rows = records_for_csv(operating_matches)
    with (out / "errors.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["image", "kind", "category", "error_type", "confidence", "iou",
                                                "x1", "y1", "x2", "y2", "size"])
        writer.writeheader()
        writer.writerows(rows)
    examples = save_examples(operating_matches, raw, out / "examples", args.save_examples) if args.save_examples else []

    o = report["at_operating_thresholds"]["overall"]
    print(f"{len(matches_all)} images, {o['ground_truth']} GT boxes: P={o['precision']:.3f} R={o['recall']:.3f} "
          f"F1={o['f1']:.3f}  FP types={o['fp_types']}  FN types={o['fn_types']}")
    if report["recommended_thresholds"]:
        print("Recommended thresholds:", report["recommended_thresholds"])
    print(f"Report: {out / 'report.json'}  ({len(rows)} error rows, {len(examples)} example images)")

    if args.tune_thresholds:
        sidecar = write_tuned_thresholds(args.weights, sweep, {
            "tuned_at": stamp.isoformat(), "split": args.split, "iou_threshold": args.iou,
            "min_recall": ClassThresholds.parse(args.min_recall), "images": len(matches_all),
            "report": str(out / "report.json"),
        })
        print(f"Saved tuned thresholds to {sidecar}; restart the inference service to apply them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
