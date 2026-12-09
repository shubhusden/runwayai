"""Phase 5 severity endpoints: criteria transparency, admin criteria, dashboard summary."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_current_user, get_severity_service
from app.core.security import AuthenticatedUser
from app.schemas.severity import CriteriaUpsertIn, EffectiveCriteriaOut, SeveritySummaryOut
from app.services.severity_service import SeverityService

router = APIRouter(prefix="/severity", tags=["severity"])


@router.get("/criteria", response_model=EffectiveCriteriaOut)
async def get_criteria(
    airport_id: Optional[str] = Query(default=None, description="Omit for the built-in default criteria"),
    user: AuthenticatedUser = Depends(get_current_user),
    service: SeverityService = Depends(get_severity_service),
) -> EffectiveCriteriaOut:
    """The exact rules and thresholds in force (for the airport, or the defaults)."""
    return await service.effective_criteria(airport_id, user)


@router.put("/criteria/{airport_id}", response_model=EffectiveCriteriaOut)
async def put_criteria(
    airport_id: str,
    payload: CriteriaUpsertIn,
    user: AuthenticatedUser = Depends(get_current_user),
    service: SeverityService = Depends(get_severity_service),
) -> EffectiveCriteriaOut:
    """Admin only. Saving with an approval_reference marks the airport's results verified."""
    return await service.upsert_criteria(airport_id, payload, user)


@router.delete("/criteria/{airport_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_criteria(
    airport_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: SeverityService = Depends(get_severity_service),
) -> None:
    """Admin only. The airport falls back to the default (unverified) criteria."""
    await service.delete_criteria(airport_id, user)


@router.get("/summary", response_model=SeveritySummaryOut)
async def severity_summary(
    inspection_id: Optional[str] = Query(default=None),
    airport_id: Optional[str] = Query(default=None),
    runway_id: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    include_demo: bool = Query(default=False, description="Count labelled demo output (pipeline testing only)"),
    user: AuthenticatedUser = Depends(get_current_user),
    service: SeverityService = Depends(get_severity_service),
) -> SeveritySummaryOut:
    """Severity counts by level, category and inspection, plus the highest-priority defects."""
    return await service.summary(
        user, inspection_id=inspection_id, airport_id=airport_id, runway_id=runway_id,
        date_from=date_from, date_to=date_to, include_demo=include_demo,
    )
