"""Airport and runway reference data endpoints."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, status

from app.api.deps import get_current_user, get_supabase_gateway
from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.inspection import AirportCreate, AirportOut, RunwayCreate, RunwayOut

router = APIRouter(prefix="/airports", tags=["airports"])


@router.get("", response_model=List[AirportOut])
async def list_airports(
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> List[AirportOut]:
    rows = await gateway.list_airports(user.raw_token)
    return [AirportOut(**r) for r in rows]


@router.post("", response_model=AirportOut, status_code=status.HTTP_201_CREATED)
async def create_airport(
    payload: AirportCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> AirportOut:
    if user.role == "viewer":
        raise AuthorizationError("Viewer accounts cannot create airports")
    row = await gateway.create_airport(
        {
            "airport_name": payload.airport_name.strip(),
            "airport_code": payload.airport_code.strip().upper() if payload.airport_code else None,
            "location": payload.location.strip() if payload.location else None,
            "created_by": user.user_id,
        },
        user.raw_token,
    )
    return AirportOut(**row)


@router.get("/{airport_id}/runways", response_model=List[RunwayOut])
async def list_runways(
    airport_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> List[RunwayOut]:
    rows = await gateway.list_runways(airport_id, user.raw_token)
    return [RunwayOut(**r) for r in rows]


@router.post("/{airport_id}/runways", response_model=RunwayOut, status_code=status.HTTP_201_CREATED)
async def create_runway(
    airport_id: str,
    payload: RunwayCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> RunwayOut:
    if user.role == "viewer":
        raise AuthorizationError("Viewer accounts cannot create runways")
    row = await gateway.create_runway(
        {
            "airport_id": airport_id,
            "runway_identifier": payload.runway_identifier.strip().upper(),
            "runway_length": payload.runway_length,
            "runway_width": payload.runway_width,
        },
        user.raw_token,
    )
    return RunwayOut(**row)
