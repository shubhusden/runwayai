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

from ..postprocess import ClassThresholds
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
    class_thresholds: dict[str, float] = field(default_factory=dict)
    tile_size: int = 0
    tile_overlap: float = 0.2
    augment: bool = False
    min_box_area_ratio: float = 0.0
    max_detections: int = 100
    half: bool = False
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
            class_thresholds=ClassThresholds.parse(env("YOLO_CLASS_THRESHOLDS")),
            tile_size=int(env("YOLO_TILE_SIZE", "0")),
            tile_overlap=float(env("YOLO_TILE_OVERLAP", "0.2")),
            augment=env("YOLO_AUGMENT", "false").strip().lower() in {"1", "true", "yes", "on"},
            min_box_area_ratio=float(env("YOLO_MIN_BOX_AREA_RATIO", "0")),
            max_detections=int(env("YOLO_MAX_DETECTIONS", "100")),
            half=env("YOLO_HALF", "false").strip().lower() in {"1", "true", "yes", "on"},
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
            class_thresholds=settings.class_thresholds or None,
            tile_size=settings.tile_size,
            tile_overlap=settings.tile_overlap,
            augment=settings.augment,
            min_box_area_ratio=settings.min_box_area_ratio,
            max_detections=settings.max_detections,
            half=settings.half,
        )
    except DetectorUnavailableError as exc:
        if settings.mode == "yolo":
            raise
        msg = f"YOLO unavailable ({exc}); running in labelled DEMO mode"
        log.warning(msg)
        settings.load_warnings.append(msg)
        return DemoDefectDetector()
