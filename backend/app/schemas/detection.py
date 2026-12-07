"""Schemas for AI detections stored in public.defects (Phase 3)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

DefectCategory = Literal[
    "surface_crack", "pothole_deterioration", "fod", "standing_water", "marking_deterioration"
]
Severity = Literal["critical", "high", "medium", "low", "unassessed"]

SEVERITY_NOT_ASSESSED = (
    "Not assessed. Severity scoring arrives in Phase 5 and will use explicit criteria; "
    "detection confidence is not a severity."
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
    created_at: Optional[datetime] = None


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
