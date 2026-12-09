"""Schemas for Phase 5 preliminary severity assessment.

The criteria are plain data so they can be shown to users as they are, stored
per airport, and validated before use. Detection confidence is not part of the
model on purpose: severity never depends on it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.detection import DefectCategory, Severity

SeverityLevel = Literal["critical", "high", "medium", "low"]
SizeMetric = Literal["area_ratio", "extent_ratio"]

CATEGORY_KEYS: List[str] = [
    "surface_crack", "pothole_deterioration", "fod", "standing_water", "marking_deterioration"
]


class SizeBand(BaseModel):
    """Points for a defect whose size metric is below ``below`` (None = no upper limit)."""

    below: Optional[float] = Field(default=None, gt=0.0, le=1.0)
    points: int = Field(ge=-50, le=100)


class ClusterBand(BaseModel):
    """Points when the image holds at least ``min_count`` defects of the same category."""

    min_count: int = Field(ge=2, le=1000)
    points: int = Field(ge=0, le=100)


class CategoryRule(BaseModel):
    base_points: int = Field(ge=0, le=100)
    base_reason: str = Field(min_length=3, max_length=300)
    size_metric: SizeMetric
    size_bands: List[SizeBand] = Field(min_length=1, max_length=10)
    cluster_bands: List[ClusterBand] = Field(default_factory=list, max_length=10)

    @field_validator("size_bands")
    @classmethod
    def _bands_ascending(cls, bands: List[SizeBand]) -> List[SizeBand]:
        limits = [b.below for b in bands]
        if limits[-1] is not None:
            raise ValueError("the last size band must be open-ended (below: null)")
        if any(v is None for v in limits[:-1]):
            raise ValueError("only the last size band may be open-ended")
        bounded = [v for v in limits[:-1] if v is not None]
        if any(b <= a for a, b in zip(bounded, bounded[1:])):
            raise ValueError("size band limits must increase")
        return bands

    @field_validator("cluster_bands")
    @classmethod
    def _cluster_ascending(cls, bands: List[ClusterBand]) -> List[ClusterBand]:
        counts = [b.min_count for b in bands]
        if any(b <= a for a, b in zip(counts, counts[1:])):
            raise ValueError("cluster band counts must increase")
        return bands


class ZoneRule(BaseModel):
    """Runway-section context, matched case-insensitively against the inspection's section text."""

    label: str = Field(min_length=2, max_length=80)
    keywords: List[str] = Field(min_length=1, max_length=20)
    points: int = Field(ge=-50, le=50)

    @field_validator("keywords")
    @classmethod
    def _clean_keywords(cls, words: List[str]) -> List[str]:
        cleaned = [w.strip().lower() for w in words if w and w.strip()]
        if not cleaned:
            raise ValueError("at least one non-empty keyword is required")
        return cleaned


class LevelCutoffs(BaseModel):
    """Minimum score for each level; anything below ``medium`` is low."""

    medium: int = Field(ge=1, le=100)
    high: int = Field(ge=1, le=100)
    critical: int = Field(ge=1, le=100)

    @model_validator(mode="after")
    def _ascending(self) -> "LevelCutoffs":
        if not (self.medium < self.high < self.critical):
            raise ValueError("level cutoffs must satisfy medium < high < critical")
        return self


class SeverityCriteria(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    levels: LevelCutoffs
    categories: Dict[DefectCategory, CategoryRule]
    zones: List[ZoneRule] = Field(default_factory=list, max_length=30)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("categories")
    @classmethod
    def _all_categories(cls, cats: Dict[str, CategoryRule]) -> Dict[str, CategoryRule]:
        missing = [c for c in CATEGORY_KEYS if c not in cats]
        if missing:
            raise ValueError(f"criteria must define every category; missing: {', '.join(missing)}")
        return cats


class SeverityFactor(BaseModel):
    key: str
    label: str
    value: Optional[str] = None
    points: int
    detail: str


class SeverityResult(BaseModel):
    severity: SeverityLevel
    score: int
    factors: List[SeverityFactor]
    criteria_version: str
    is_verified_criteria: bool
    rationale: str


class EffectiveCriteriaOut(BaseModel):
    airport_id: Optional[str] = None
    source: Literal["default", "airport"]
    version_label: str
    is_verified: bool
    criteria: SeverityCriteria
    version: Optional[int] = None
    approval_reference: Optional[str] = None
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    notice: str


class CriteriaUpsertIn(BaseModel):
    criteria: SeverityCriteria
    approval_reference: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=300,
        description=(
            "Reference to the operator's own standard these thresholds implement (e.g. the airport "
            "maintenance manual section). Setting it marks the criteria verified."
        ),
    )


class SeverityOverrideIn(BaseModel):
    """Inspector override of the rule level. ``severity: null`` returns the defect to the rules."""

    severity: Optional[SeverityLevel] = None
    note: Optional[str] = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _note_required(self) -> "SeverityOverrideIn":
        if self.severity is not None and not (self.note and self.note.strip()):
            raise ValueError("A note explaining the override is required")
        return self


class ReassessOut(BaseModel):
    inspection_id: str
    criteria_version: str
    is_verified_criteria: bool
    assessed: int
    updated: int
    skipped_overrides: int


class SeverityCounts(BaseModel):
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    unassessed: int = 0


class CategorySeverity(SeverityCounts):
    defect_category: DefectCategory


class InspectionSeverity(SeverityCounts):
    inspection_id: str
    inspection_date: Optional[str] = None
    label: str


class PriorityDefect(BaseModel):
    id: str
    inspection_id: str
    image_id: str
    defect_category: DefectCategory
    severity: Severity
    severity_score: Optional[int] = None
    severity_source: Optional[str] = None
    is_verified_criteria: bool
    is_demo: bool
    detection_source: str
    review_status: str
    severity_rationale: Optional[str] = None
    inspection_date: Optional[str] = None
    airport: Optional[str] = None
    runway: Optional[str] = None
    runway_section: Optional[str] = None


class SeveritySummaryOut(BaseModel):
    scope: Dict[str, Any]
    includes_demo: bool
    totals: SeverityCounts
    categories: List[CategorySeverity]
    inspections: List[InspectionSeverity]
    priority: List[PriorityDefect]
    verified: int
    preliminary: int
    inspector_overrides: int
    false_positives_excluded: int
    criteria_versions: List[str]
    note: str
