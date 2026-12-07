"""Select a detector from environment-style settings.

INFERENCE_MODE:
* ``auto`` (default): YOLO if weights load, otherwise the labelled demo detector.
* ``yolo``: YOLO or fail loudly. Use in production so a missing model can never
  silently turn into demo output.
* ``demo``: always the demo detector.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

from .base import BaseDefectDetector, DetectorUnavailableError
from .demo import DemoDefectDetector

log = logging.getLogger(__name__)


@dataclass
class DetectorSettings:
    mode: str = "auto"
    weights_path: str = "models/runway_defect_yolo.pt"
    confidence_threshold: float = 0.35
    iou_threshold: float = 0.5
    image_size: int = 640
    device: str = "cpu"
    load_warnings: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "DetectorSettings":
        env = os.environ.get
        return cls(
            mode=env("INFERENCE_MODE", env("AI_INFERENCE_MODE", "auto")).strip().lower(),
            weights_path=env("YOLO_MODEL_PATH", cls.weights_path),
            confidence_threshold=float(env("YOLO_CONFIDENCE_THRESHOLD", "0.35")),
            iou_threshold=float(env("YOLO_IOU_THRESHOLD", "0.5")),
            image_size=int(env("YOLO_IMAGE_SIZE", "640")),
            device=env("YOLO_DEVICE", "cpu"),
        )


def build_detector(settings: DetectorSettings) -> BaseDefectDetector:
    if settings.mode not in {"auto", "yolo", "demo"}:
        raise ValueError(f"INFERENCE_MODE must be auto, yolo or demo, got {settings.mode!r}")
    if settings.mode == "demo":
        return DemoDefectDetector()
    try:
        from .yolo import YoloDefectDetector  # noqa: PLC0415

        return YoloDefectDetector(
            settings.weights_path,
            confidence_threshold=settings.confidence_threshold,
            iou_threshold=settings.iou_threshold,
            image_size=settings.image_size,
            device=settings.device,
        )
    except DetectorUnavailableError as exc:
        if settings.mode == "yolo":
            raise
        msg = f"YOLO unavailable ({exc}); running in labelled DEMO mode"
        log.warning(msg)
        settings.load_warnings.append(msg)
        return DemoDefectDetector()
