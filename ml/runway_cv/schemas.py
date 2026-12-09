"""Detection contract returned by every detector and by the inference API.

Design rules (PRD v2, docs/architecture.md section 5):

* ``inference_mode`` is always present. ``demo`` output is never a model
  prediction and carries ``demo_notice``.
* ``confidence`` is the model's visual certainty. It is ``None`` for demo
  output and is NEVER a severity. Severity is computed by the backend
  (Phase 5, ``backend/app/services/severity_engine.py``) from explicit criteria
  and is deliberately absent here.
* Geometry is in pixels of the (EXIF-corrected) original image plus normalized
  [0, 1] coordinates. No physical units: there is no GSD calibration.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

InferenceMode = Literal["demo", "yolo"]

DEMO_NOTICE = (
    "DEMO MODE: no trained model is loaded. These boxes come from a simple OpenCV "
    "heuristic for UI and pipeline testing only. They are NOT AI detections and "
    "must not be used for any inspection decision."
)


class BoundingBox(BaseModel):
    """Axis-aligned box. Pixel coordinates refer to the oriented original image."""

    x1: float
    y1: float
    x2: float
    y2: float
    x1_norm: float = Field(ge=0.0, le=1.0)
    y1_norm: float = Field(ge=0.0, le=1.0)
    x2_norm: float = Field(ge=0.0, le=1.0)
    y2_norm: float = Field(ge=0.0, le=1.0)

    @classmethod
    def from_pixels(cls, x1: float, y1: float, x2: float, y2: float, width: int, height: int) -> "BoundingBox":
        x1, x2 = sorted((max(0.0, min(float(x1), width)), max(0.0, min(float(x2), width))))
        y1, y2 = sorted((max(0.0, min(float(y1), height)), max(0.0, min(float(y2), height))))
        return cls(
            x1=round(x1, 2), y1=round(y1, 2), x2=round(x2, 2), y2=round(y2, 2),
            x1_norm=round(x1 / width, 6), y1_norm=round(y1 / height, 6),
            x2_norm=round(x2 / width, 6), y2_norm=round(y2 / height, 6),
        )

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1


class Detection(BaseModel):
    category: str = Field(description="RunwayAI defect category key (see taxonomy.py)")
    class_name: str = Field(description="Raw class name from the model or demo heuristic")
    confidence: float | None = Field(
        default=None, ge=0.0, le=1.0,
        description="Model confidence. None in demo mode. Never a severity.",
    )
    bbox: BoundingBox
    area_px: float = Field(ge=0.0, description="Box area in pixels (not physical units)")
    area_ratio: float = Field(ge=0.0, le=1.0, description="Box area / image area")
    is_demo: bool = False


class ImageInfo(BaseModel):
    width_px: int
    height_px: int
    original_format: str
    exif_orientation_applied: bool
    sha256: str


class DetectionResult(BaseModel):
    inference_mode: InferenceMode
    model_version: str | None
    demo_notice: str | None = None
    image: ImageInfo
    detections: list[Detection]
    preprocessing: dict = Field(default_factory=dict)
    detector_params: dict = Field(
        default_factory=dict, description="Thresholds / tiling / TTA used for this result (Phase 4)"
    )
    warnings: list[str] = Field(default_factory=list)
    timing_ms: dict[str, float] = Field(default_factory=dict)
    annotated_image_jpeg_base64: str | None = None
