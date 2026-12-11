"""Detector interface. Any trained model plugs in by subclassing this."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..preprocessing import PreprocessedImage
from ..schemas import BoundingBox, Detection, InferenceMode


class DetectorUnavailableError(RuntimeError):
    """Raised when a detector cannot be loaded (missing weights, missing package)."""


class BaseDefectDetector(ABC):
    mode: InferenceMode

    @property
    @abstractmethod
    def model_version(self) -> str | None: ...

    @abstractmethod
    def detect(self, image: PreprocessedImage) -> list[Detection]:
        """Return detections in ORIGINAL (oriented, pre-downscale) pixel coordinates."""

    def describe(self) -> dict:
        return {"inference_mode": self.mode, "model_version": self.model_version}

    def analysis_params(self) -> dict:
        """Settings that shape the output (stored with each analysis)."""
        return self.describe()

    def warmup(self) -> None:
        """Optional warm-up pass before serving live traffic."""
        return None

    @staticmethod
    def make_detection(
        image: PreprocessedImage,
        box_processed: tuple[float, float, float, float],
        category: str,
        class_name: str,
        confidence: float | None,
        is_demo: bool,
    ) -> Detection:
        """Build a Detection from a box in processed-image pixels."""
        inv = 1.0 / image.scale
        x1, y1, x2, y2 = (v * inv for v in box_processed)
        w, h = image.original_width, image.original_height
        bbox = BoundingBox.from_pixels(x1, y1, x2, y2, w, h)
        area = bbox.width * bbox.height
        return Detection(
            category=category,
            class_name=class_name,
            confidence=None if confidence is None else round(float(confidence), 4),
            bbox=bbox,
            area_px=round(area, 2),
            area_ratio=round(min(1.0, area / float(w * h)), 6),
            is_demo=is_demo,
        )
