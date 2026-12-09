"""Detection quality endpoints (Phase 4 field FP/FN analysis)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user, get_review_service
from app.core.security import AuthenticatedUser
from app.schemas.detection import QualitySummaryOut
from app.services.review_service import ReviewService

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/quality", response_model=QualitySummaryOut)
async def detection_quality(
    inspection_id: Optional[str] = Query(default=None),
    model_version: Optional[str] = Query(default=None),
    include_demo: bool = Query(default=False, description="Count labelled demo output (pipeline testing only)"),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ReviewService = Depends(get_review_service),
) -> QualitySummaryOut:
    """Per-category confirmed / false-positive / pending / missed counts from inspector reviews."""
    return await service.quality_summary(
        user, inspection_id=inspection_id, model_version=model_version, include_demo=include_demo
    )
