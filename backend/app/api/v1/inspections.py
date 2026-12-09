"""Inspection management and image upload registration endpoints."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_analysis_service, get_current_user, get_inspection_service, get_review_service
from app.core.security import AuthenticatedUser
from app.schemas.detection import DefectOut, DefectReviewIn, ImageAnalysisOut, ManualDefectIn
from app.schemas.inspection import (
    InspectionCreate,
    InspectionDetailOut,
    InspectionImageOut,
    InspectionImageRegister,
    InspectionOut,
    InspectionUpdate,
)
from app.services.analysis_service import AnalysisService
from app.services.inspection_service import InspectionService
from app.services.review_service import ReviewService

router = APIRouter(prefix="/inspections", tags=["inspections"])


@router.get("", response_model=List[InspectionOut])
async def list_inspections(
    search: Optional[str] = Query(default=None),
    airport_id: Optional[str] = Query(default=None),
    runway_id: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
    service: InspectionService = Depends(get_inspection_service),
) -> List[InspectionOut]:
    return await service.list_inspections(
        user,
        search=search,
        airport_id=airport_id,
        runway_id=runway_id,
        status=status_filter,
        date_from=date_from,
        date_to=date_to,
    )


@router.post("", response_model=InspectionDetailOut, status_code=status.HTTP_201_CREATED)
async def create_inspection(
    payload: InspectionCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    service: InspectionService = Depends(get_inspection_service),
) -> InspectionDetailOut:
    return await service.create_inspection(payload, user)


@router.get("/{inspection_id}", response_model=InspectionDetailOut)
async def get_inspection(
    inspection_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: InspectionService = Depends(get_inspection_service),
) -> InspectionDetailOut:
    return await service.get_inspection_detail(inspection_id, user)


@router.patch("/{inspection_id}", response_model=InspectionDetailOut)
async def update_inspection(
    inspection_id: str,
    payload: InspectionUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    service: InspectionService = Depends(get_inspection_service),
) -> InspectionDetailOut:
    return await service.update_inspection(inspection_id, payload, user)


@router.delete("/{inspection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_inspection(
    inspection_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: InspectionService = Depends(get_inspection_service),
) -> None:
    await service.delete_inspection(inspection_id, user)


@router.post(
    "/{inspection_id}/images",
    response_model=InspectionImageOut,
    status_code=status.HTTP_201_CREATED,
)
async def register_inspection_image(
    inspection_id: str,
    payload: InspectionImageRegister,
    user: AuthenticatedUser = Depends(get_current_user),
    service: InspectionService = Depends(get_inspection_service),
) -> InspectionImageOut:
    return await service.register_image(inspection_id, payload, user)


@router.delete("/{inspection_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_inspection_image(
    inspection_id: str,
    image_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: InspectionService = Depends(get_inspection_service),
) -> None:
    await service.delete_image(inspection_id, image_id, user)


@router.post("/{inspection_id}/images/{image_id}/analyze", response_model=ImageAnalysisOut)
async def analyze_inspection_image(
    inspection_id: str,
    image_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> ImageAnalysisOut:
    """Run AI defect detection on one image (one image per call fits Vercel's time limit)."""
    return await service.analyze_image(inspection_id, image_id, user)


# ---------------------------------------------------------------------------
# Phase 4: human review of detections (field false-positive / false-negative)
# ---------------------------------------------------------------------------
@router.patch("/{inspection_id}/defects/{defect_id}/review", response_model=DefectOut)
async def review_defect(
    inspection_id: str,
    defect_id: str,
    payload: DefectReviewIn,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ReviewService = Depends(get_review_service),
) -> DefectOut:
    """Confirm a detection (true positive), mark it a false positive, or reset it to pending."""
    return await service.review_defect(inspection_id, defect_id, payload, user)


@router.post(
    "/{inspection_id}/images/{image_id}/defects",
    response_model=DefectOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_missed_defect(
    inspection_id: str,
    image_id: str,
    payload: ManualDefectIn,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ReviewService = Depends(get_review_service),
) -> DefectOut:
    """Record a defect the detector missed (a false negative) as a manual box."""
    return await service.add_missed_defect(inspection_id, image_id, payload, user)


@router.delete("/{inspection_id}/defects/{defect_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_missed_defect(
    inspection_id: str,
    defect_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ReviewService = Depends(get_review_service),
) -> None:
    """Delete a manual missed-defect box (detector output is reviewed, not deleted)."""
    await service.delete_missed_defect(inspection_id, defect_id, user)
