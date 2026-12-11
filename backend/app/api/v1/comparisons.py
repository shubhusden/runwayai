"""Historical inspection comparison endpoints (Phase 8)."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_comparison_service, get_current_user
from app.core.security import AuthenticatedUser
from app.schemas.comparison import ComparisonCreateIn, ComparisonOut
from app.services.comparison_service import ComparisonService

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


@router.get("", response_model=List[ComparisonOut])
async def list_comparisons(
    inspection_id: Optional[str] = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> List[ComparisonOut]:
    return await service.list_comparisons(user, inspection_id=inspection_id)


@router.post("", response_model=ComparisonOut, status_code=status.HTTP_201_CREATED)
async def create_comparison(
    payload: ComparisonCreateIn,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> ComparisonOut:
    return await service.create_comparison(payload, user)


@router.get("/{comparison_id}", response_model=ComparisonOut)
async def get_comparison(
    comparison_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> ComparisonOut:
    return await service.get_comparison(comparison_id, user)


@router.delete("/{comparison_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comparison(
    comparison_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> None:
    await service.delete_comparison(comparison_id, user)
