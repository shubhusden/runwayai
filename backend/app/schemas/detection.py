"""Schemas for AI detections stored in public.defects (Phase 3) and their review (Phase 4)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

DefectCategory = Literal[
    "surface_crack", "pothole_deterioration", "fod", "standing_water", "marking_deterioration"
]
Severity = Literal["critical", "high", "medium", "low", "unassessed"]
DetectionSource = Literal["model", "demo", "manual"]
ReviewStatus = Literal["pending", "confirmed", "false_positive"]

SeveritySource = Literal["rules", "inspector"]

SEVERITY_NOT_ASSESSED = (
    "Not assessed yet. Severity comes from explicit rules (category, relative size, clustering, "
    "runway section); detection confidence is not a severity."
)


class DefectOut(BaseModel):
    id: str
    image_id: str
    defect_category: DefectCategory
    class_name: Optional[str] = None
    confidence_score: Optional[float] = Field(
        default=None, description="Model confidence; null for demo output. Never a severity."
    )
    bounding_box: Dict[str, Any]
    severity: Severity = "unassessed"
    measured_dimensions: Optional[Dict[str, Any]] = None
    is_verified_criteria: bool = False
    severity_rationale: Optional[str] = None
    is_demo: bool = False
    model_version: Optional[str] = None
    detection_source: DetectionSource = "model"
    review_status: ReviewStatus = "pending"
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    review_note: Optional[str] = None
    created_at: Optional[datetime] = None
    # Phase 5: rule-based preliminary severity
    severity_score: Optional[int] = None
    severity_factors: Optional[List[Dict[str, Any]]] = None
    severity_criteria_version: Optional[str] = None
    severity_source: Optional[SeveritySource] = None
    severity_assessed_at: Optional[datetime] = None
    severity_override_by: Optional[str] = None
    severity_override_note: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _default_source(cls, data: Any) -> Any:
        # Rows written before migration 0004 have no detection_source.
        if isinstance(data, dict) and not data.get("detection_source"):
            data = {**data, "detection_source": "demo" if data.get("is_demo") else "model"}
        return data


class DefectReviewIn(BaseModel):
    """Inspector verdict on one detection (Phase 4 field FP analysis)."""

    review_status: ReviewStatus
    review_note: Optional[str] = Field(default=None, max_length=1000)


class ManualDefectIn(BaseModel):
    """A defect the detector missed (a false negative), drawn by the inspector.

    Coordinates are normalized to [0, 1] of the oriented original image.
    """

    defect_category: DefectCategory
    x1_norm: float = Field(ge=0.0, le=1.0)
    y1_norm: float = Field(ge=0.0, le=1.0)
    x2_norm: float = Field(ge=0.0, le=1.0)
    y2_norm: float = Field(ge=0.0, le=1.0)
    review_note: Optional[str] = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _ordered(self) -> "ManualDefectIn":
        x1, x2 = sorted((self.x1_norm, self.x2_norm))
        y1, y2 = sorted((self.y1_norm, self.y2_norm))
        if x2 - x1 < 0.002 or y2 - y1 < 0.002:
            raise ValueError("Box is too small; drag a larger rectangle around the defect")
        self.x1_norm, self.x2_norm, self.y1_norm, self.y2_norm = x1, x2, y1, y2
        return self


class QualityCounts(BaseModel):
    detections: int = Field(description="Model (or demo) detections")
    confirmed: int = Field(description="Reviewed as real defects (true positives)")
    false_positives: int
    pending: int = Field(description="Not reviewed yet")
    missed: int = Field(description="Manual boxes: defects the detector missed (false negatives)")
    precision_estimate: Optional[float] = Field(
        default=None, description="confirmed / (confirmed + false_positives); None until reviewed"
    )
    recall_estimate: Optional[float] = Field(
        default=None, description="confirmed / (confirmed + missed); None until reviewed"
    )


class CategoryQuality(QualityCounts):
    defect_category: DefectCategory


class QualitySummaryOut(BaseModel):
    scope: Dict[str, Any]
    includes_demo: bool
    model_versions: List[str]
    totals: QualityCounts
    categories: List[CategoryQuality]
    reviewed_fraction: Optional[float] = None
    note: str


class ImageAnalysisOut(BaseModel):
    inspection_id: str
    image_id: str
    inference_mode: Literal["demo", "yolo"]
    model_version: Optional[str] = None
    demo_notice: Optional[str] = None
    analyzed_at: datetime
    annotated_signed_url: Optional[str] = None
    defect_count: int
    defects: List[DefectOut]
    warnings: List[str] = Field(default_factory=list)
    timing_ms: Dict[str, float] = Field(default_factory=dict)
    analysis_params: Dict[str, Any] = Field(default_factory=dict)


class DefectHistoryItem(DefectOut):
    """Defect row enriched with inspection/airport/runway context for persistent history queries."""

    inspection_id: str
    inspection_date: Optional[str] = None
    airport_id: Optional[str] = None
    airport_name: Optional[str] = None
    airport_code: Optional[str] = None
    runway_id: Optional[str] = None
    runway_identifier: Optional[str] = None
    runway_section: Optional[str] = None


class DefectHistoryOut(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[DefectHistoryItem]
