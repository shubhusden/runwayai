"""Airport and runway reference data endpoints."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, status

from app.api.deps import get_current_user, get_supabase_gateway
from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.core.security import AuthenticatedUser, require_admin, require_writer
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.inspection import (
    AirportCreate,
    AirportDetailOut,
    AirportOut,
    AirportUpdate,
    RunwayCreate,
    RunwayOut,
    RunwayUpdate,
)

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
    require_writer(user, "Viewer accounts cannot create airports")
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


@router.get("/{airport_id}", response_model=AirportDetailOut)
async def get_airport(
    airport_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> AirportDetailOut:
    row = await gateway.get_airport(airport_id, user.raw_token)
    if not row:
        raise NotFoundError("Airport not found")
    runways = await gateway.list_runways(airport_id, user.raw_token)
    return AirportDetailOut(**row, runways=[RunwayOut(**r) for r in runways])


@router.patch("/{airport_id}", response_model=AirportOut)
async def update_airport(
    airport_id: str,
    payload: AirportUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> AirportOut:
    require_writer(user, "Viewer accounts cannot update airports")
    existing = await gateway.get_airport(airport_id, user.raw_token)
    if not existing:
        raise NotFoundError("Airport not found")
    if existing.get("created_by") != user.user_id and user.role != "admin":
        raise AuthorizationError("Only the airport creator or an admin can update this airport")

    patch: Dict[str, Any] = {}
    if payload.airport_name is not None:
        patch["airport_name"] = payload.airport_name.strip()
    if payload.airport_code is not None:
        code = payload.airport_code.strip().upper()
        if code and not (3 <= len(code) <= 10):
            raise ValidationError("Airport code must be 3 to 10 characters when provided")
        patch["airport_code"] = code or None
    if payload.location is not None:
        patch["location"] = payload.location.strip() or None

    if not patch:
        return AirportOut(**existing)
    updated = await gateway.update_airport(airport_id, patch, user.raw_token)
    return AirportOut(**(updated or existing))


@router.delete("/{airport_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_airport(
    airport_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> None:
    require_admin(user, "Only administrators can delete airports")
    existing = await gateway.get_airport(airport_id, user.raw_token)
    if not existing:
        raise NotFoundError("Airport not found")
    await gateway.delete_airport(airport_id, user.raw_token)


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
    require_writer(user, "Viewer accounts cannot create runways")
    airport = await gateway.get_airport(airport_id, user.raw_token)
    if not airport:
        raise NotFoundError("Airport not found")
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


@router.patch("/{airport_id}/runways/{runway_id}", response_model=RunwayOut)
async def update_runway(
    airport_id: str,
    runway_id: str,
    payload: RunwayUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> RunwayOut:
    require_admin(user, "Only administrators can update runways")
    existing = await gateway.get_runway(airport_id, runway_id, user.raw_token)
    if not existing:
        raise NotFoundError("Runway not found")
    patch: Dict[str, Any] = {}
    if payload.runway_identifier is not None:
        patch["runway_identifier"] = payload.runway_identifier.strip().upper()
    if payload.runway_length is not None:
        patch["runway_length"] = payload.runway_length
    if payload.runway_width is not None:
        patch["runway_width"] = payload.runway_width
    if not patch:
        return RunwayOut(**existing)
    updated = await gateway.update_runway(airport_id, runway_id, patch, user.raw_token)
    return RunwayOut(**(updated or existing))


@router.delete("/{airport_id}/runways/{runway_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_runway(
    airport_id: str,
    runway_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> None:
    require_admin(user, "Only administrators can delete runways")
    existing = await gateway.get_runway(airport_id, runway_id, user.raw_token)
    if not existing:
        raise NotFoundError("Runway not found")
    await gateway.delete_runway(airport_id, runway_id, user.raw_token)
