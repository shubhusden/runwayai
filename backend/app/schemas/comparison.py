"""Schemas for Phase 8 historical inspection comparisons."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

AlignmentStatus = Literal["aligned", "uncertain", "unreliable", "unavailable"]
ProgressionStatus = Literal["worsened", "stable", "improved"]


class ComparisonCreateIn(BaseModel):
    previous_inspection_id: str
    current_inspection_id: str
    previous_image_id: Optional[str] = None
    current_image_id: Optional[str] = None
    method: Literal["auto", "orb", "akaze"] = "auto"

    @model_validator(mode="after")
    def _distinct(self) -> "ComparisonCreateIn":
        if self.previous_inspection_id == self.current_inspection_id:
            raise ValueError("Choose two different inspections to compare")
        return self


class AlignmentMetrics(BaseModel):
    method: str = "none"
    alignment_status: AlignmentStatus = "unavailable"
    keypoints_baseline: int = 0
    keypoints_current: int = 0
    good_matches: int = 0
    inlier_count: int = 0
    inlier_ratio: float = 0.0
    reprojection_error_px: Optional[float] = None
    luminance_delta: Optional[float] = None
    warnings: List[str] = Field(default_factory=list)
    uncertainty_notice: str = ""


class MatchedDefectPair(BaseModel):
    defect_category: str
    baseline_defect_id: str
    current_defect_id: str
    iou: float
    baseline_area_ratio: Optional[float] = None
    current_area_ratio: Optional[float] = None
    area_delta_ratio: Optional[float] = None
    area_delta_pct: Optional[float] = None
    baseline_severity: str
    current_severity: str
    progression: ProgressionStatus
    match_confidence: Literal["projected_alignment", "uncertain_alignment"]


class CategoryDelta(BaseModel):
    defect_category: str
    baseline_count: int
    current_count: int
    count_delta: int
    baseline_area_ratio_sum: float
    current_area_ratio_sum: float
    area_ratio_delta: float


class ComparisonOut(BaseModel):
    id: str
    previous_inspection_id: str
    current_inspection_id: str
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    previous_inspection_date: Optional[str] = None
    current_inspection_date: Optional[str] = None
    airport_name: Optional[str] = None
    airport_code: Optional[str] = None
    runway_identifier: Optional[str] = None
    previous_section: Optional[str] = None
    current_section: Optional[str] = None
    previous_image_id: Optional[str] = None
    current_image_id: Optional[str] = None
    previous_signed_url: Optional[str] = None
    current_signed_url: Optional[str] = None
    alignment: AlignmentMetrics
    matched_pairs: List[MatchedDefectPair] = Field(default_factory=list)
    unmatched_baseline_count: int = 0
    unmatched_current_count: int = 0
    category_deltas: List[CategoryDelta] = Field(default_factory=list)
    summary_notes: List[str] = Field(default_factory=list)
    comparison_results: Dict[str, Any] = Field(default_factory=dict)
