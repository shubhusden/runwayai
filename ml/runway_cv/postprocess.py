"""Detection post-processing used for accuracy tuning (Phase 4).

Pure NumPy, no model needed, so everything here is unit-tested:

* ``make_tiles``        overlapping tiles for small-object (FOD) inference
* ``nms`` / ``merge_detections``  class-wise NMS to merge tile + full-image boxes
* ``ClassThresholds``   per-category confidence thresholds (tuned on the
  validation split by ``ml/evaluation/error_analysis.py --tune-thresholds``)
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


def make_tiles(width: int, height: int, tile: int, overlap: float = 0.2) -> list[tuple[int, int, int, int]]:
    """Cover a ``width`` x ``height`` image with ``tile``-sized windows.

    Returns ``(x1, y1, x2, y2)`` windows. Neighbours overlap by ``overlap`` of a
    tile so an object cut by one border is whole in the next tile. Windows at
    the right/bottom edge are shifted inwards instead of padded.
    """
    if tile <= 0:
        raise ValueError("tile must be positive")
    if not 0.0 <= overlap < 0.9:
        raise ValueError("overlap must be in [0, 0.9)")
    step = max(1, int(round(tile * (1.0 - overlap))))

    def starts(size: int) -> list[int]:
        if size <= tile:
            return [0]
        out = list(range(0, size - tile, step))
        out.append(size - tile)
        return sorted(set(out))

    return [
        (x, y, min(x + tile, width), min(y + tile, height))
        for y in starts(height)
        for x in starts(width)
    ]


def box_iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU matrix between ``a`` (N, 4) and ``b`` (M, 4) xyxy boxes."""
    a = np.asarray(a, dtype=float).reshape(-1, 4)
    b = np.asarray(b, dtype=float).reshape(-1, 4)
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    ix1 = np.maximum(a[:, None, 0], b[None, :, 0])
    iy1 = np.maximum(a[:, None, 1], b[None, :, 1])
    ix2 = np.minimum(a[:, None, 2], b[None, :, 2])
    iy2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(ix2 - ix1, 0, None) * np.clip(iy2 - iy1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / np.maximum(union, 1e-12), 0.0)


def nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float = 0.5) -> list[int]:
    """Greedy non-maximum suppression. Returns kept indices, best score first."""
    boxes = np.asarray(boxes, dtype=float).reshape(-1, 4)
    scores = np.asarray(scores, dtype=float).reshape(-1)
    order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))
    keep: list[int] = []
    suppressed = np.zeros(len(scores), dtype=bool)
    ious = box_iou(boxes, boxes)
    for i in order:
        if suppressed[i]:
            continue
        keep.append(i)
        suppressed |= ious[i] > iou_threshold
    return keep


def merge_detections(
    boxes: np.ndarray, scores: np.ndarray, classes: np.ndarray, iou_threshold: float = 0.5
) -> list[int]:
    """Class-wise NMS: boxes of different classes never suppress each other."""
    classes = np.asarray(classes).reshape(-1)
    keep: list[int] = []
    for c in sorted(set(classes.tolist())):
        idx = np.flatnonzero(classes == c)
        keep.extend(int(idx[k]) for k in nms(np.asarray(boxes)[idx], np.asarray(scores)[idx], iou_threshold))
    return sorted(keep, key=lambda i: (-float(np.asarray(scores)[i]), i))


@dataclass
class ClassThresholds:
    """Confidence threshold per RunwayAI category, with a default for the rest."""

    default: float = 0.35
    per_class: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for k, v in [("default", self.default), *self.per_class.items()]:
            if not 0.0 <= float(v) <= 1.0:
                raise ValueError(f"threshold for {k} must be in [0, 1], got {v}")

    def for_category(self, category: str) -> float:
        return float(self.per_class.get(category, self.default))

    @property
    def minimum(self) -> float:
        """Lowest threshold in use: what the model must be asked for."""
        return min([self.default, *self.per_class.values()])

    def accepts(self, category: str, confidence: float) -> bool:
        return confidence >= self.for_category(category)

    def as_dict(self) -> dict:
        return {"default": self.default, "per_class": dict(sorted(self.per_class.items()))}

    @staticmethod
    def parse(text: str | None) -> dict[str, float]:
        """Parse ``"fod=0.25,standing_water=0.4"`` (env var format)."""
        out: dict[str, float] = {}
        for part in (text or "").split(","):
            part = part.strip()
            if not part:
                continue
            if "=" not in part:
                raise ValueError(f"expected category=value, got {part!r}")
            k, v = part.split("=", 1)
            out[k.strip()] = float(v)
        return out
