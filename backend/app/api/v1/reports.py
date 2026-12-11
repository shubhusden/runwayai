"""ReportLab PDF inspection report endpoints (Phase 8)."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_current_user, get_report_service
from app.core.security import AuthenticatedUser
from app.schemas.report import ReportCreateIn, ReportOut
from app.services.report_service import ReportService

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("", response_model=List[ReportOut])
async def list_reports(
    inspection_id: Optional[str] = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ReportService = Depends(get_report_service),
) -> List[ReportOut]:
    return await service.list_reports(user, inspection_id=inspection_id)


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
async def generate_report(
    payload: ReportCreateIn,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ReportService = Depends(get_report_service),
) -> ReportOut:
    return await service.generate_report(payload.inspection_id, user)


@router.get("/{report_id}/download", response_model=ReportOut)
async def refresh_report_download(
    report_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ReportService = Depends(get_report_service),
) -> ReportOut:
    return await service.get_report_download(report_id, user)


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(
    report_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ReportService = Depends(get_report_service),
) -> None:
    await service.delete_report(report_id, user)
