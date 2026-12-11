"""Persistent PostgreSQL defect history endpoints (Phase 6)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user, get_defect_service
from app.core.security import AuthenticatedUser
from app.schemas.detection import (
    DefectCategory,
    DefectHistoryItem,
    DefectHistoryOut,
    DetectionSource,
    ReviewStatus,
    Severity,
)
from app.services.defect_service import DefectHistoryService

router = APIRouter(prefix="/defects", tags=["defects"])


@router.get("", response_model=DefectHistoryOut)
async def list_defects(
    inspection_id: Optional[str] = Query(default=None),
    airport_id: Optional[str] = Query(default=None),
    runway_id: Optional[str] = Query(default=None),
    defect_category: Optional[DefectCategory] = Query(default=None),
    severity: Optional[Severity] = Query(default=None),
    review_status: Optional[ReviewStatus] = Query(default=None),
    detection_source: Optional[DetectionSource] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    include_demo: bool = Query(default=False, description="Include demo-mode detections"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user),
    service: DefectHistoryService = Depends(get_defect_service),
) -> DefectHistoryOut:
    """Query persistent defect history across inspections under Supabase RLS."""
    return await service.list_defects(
        user,
        inspection_id=inspection_id,
        airport_id=airport_id,
        runway_id=runway_id,
        defect_category=defect_category,
        severity=severity,
        review_status=review_status,
        detection_source=detection_source,
        date_from=date_from,
        date_to=date_to,
        include_demo=include_demo,
        limit=limit,
        offset=offset,
    )


@router.get("/{defect_id}", response_model=DefectHistoryItem)
async def get_defect(
    defect_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: DefectHistoryService = Depends(get_defect_service),
) -> DefectHistoryItem:
    """Fetch a single defect record with its inspection/airport/runway context."""
    return await service.get_defect(defect_id, user)
