"""Ultralytics YOLO detector for trained ``.pt`` (or exported ``.onnx``) weights.

Drop trained weights at ``YOLO_MODEL_PATH`` and restart the service: no code
changes are needed. Class names in the weights are mapped to RunwayAI
categories with ``taxonomy.resolve_category``; unknown classes are dropped and
reported once in the service warnings.

``ultralytics`` (and therefore PyTorch) is imported lazily so the rest of the
package, the demo mode and the tests run without it.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from ..preprocessing import PreprocessedImage
from ..schemas import Detection
from ..taxonomy import resolve_category
from .base import BaseDefectDetector, DetectorUnavailableError

log = logging.getLogger(__name__)


def read_model_version(weights: Path) -> str:
    """Version from the sidecar ``<weights>.json`` written by training, else file hash."""
    sidecar = weights.with_suffix(weights.suffix + ".json")
    if sidecar.is_file():
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
            if meta.get("model_version"):
                return str(meta["model_version"])
        except (OSError, ValueError):
            log.warning("Ignoring unreadable model metadata %s", sidecar)
    h = hashlib.sha256()
    with weights.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return f"{weights.stem}-{h.hexdigest()[:12]}"


class YoloDefectDetector(BaseDefectDetector):
    mode = "yolo"

    def __init__(
        self,
        weights_path: str | Path,
        confidence_threshold: float = 0.35,
        iou_threshold: float = 0.5,
        image_size: int = 640,
        device: str = "cpu",
        model=None,  # injectable for tests
    ):
        self.weights_path = Path(weights_path)
        if model is None:
            if not self.weights_path.is_file():
                raise DetectorUnavailableError(f"YOLO weights not found at {self.weights_path}")
            try:
                from ultralytics import YOLO  # noqa: PLC0415 (lazy, heavy import)
            except ImportError as exc:
                raise DetectorUnavailableError(
                    "ultralytics is not installed; pip install -r ml/requirements-yolo.txt"
                ) from exc
            model = YOLO(str(self.weights_path))
            self._version = read_model_version(self.weights_path)
        else:
            self._version = getattr(model, "runway_version", "injected-model")
        self.model = model
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.image_size = image_size
        self.device = device
        names = model.names if isinstance(model.names, dict) else dict(enumerate(model.names))
        self.class_map: dict[int, tuple[str, str | None]] = {
            int(i): (str(n), resolve_category(str(n))) for i, n in names.items()
        }
        self.unmapped_classes = sorted(n for n, cat in self.class_map.values() if cat is None)
        if self.unmapped_classes:
            log.warning("Model classes with no RunwayAI category are ignored: %s", self.unmapped_classes)

    @property
    def model_version(self) -> str | None:
        return self._version

    def describe(self) -> dict:
        return {
            **super().describe(),
            "classes": {i: n for i, (n, _) in self.class_map.items()},
            "unmapped_classes": self.unmapped_classes,
            "confidence_threshold": self.confidence_threshold,
            "image_size": self.image_size,
            "device": self.device,
        }

    def detect(self, image: PreprocessedImage) -> list[Detection]:
        results = self.model.predict(
            image.image_bgr,
            conf=self.confidence_threshold,
            iou=self.iou_threshold,
            imgsz=self.image_size,
            device=self.device,
            verbose=False,
        )
        out: list[Detection] = []
        for res in results:
            boxes = res.boxes
            if boxes is None:
                continue
            xyxy = _to_list(boxes.xyxy)
            confs = _to_list(boxes.conf)
            classes = _to_list(boxes.cls)
            for box, conf, cls in zip(xyxy, confs, classes):
                name, category = self.class_map.get(int(cls), (str(int(cls)), None))
                if category is None:
                    continue
                out.append(self.make_detection(image, tuple(box), category, name, float(conf), is_demo=False))
        out.sort(key=lambda d: -(d.confidence or 0.0))
        return out


def _to_list(t):
    if hasattr(t, "cpu"):
        t = t.cpu()
    if hasattr(t, "tolist"):
        return t.tolist()
    return list(t)
