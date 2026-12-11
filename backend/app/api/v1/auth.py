"""Authenticated user profile endpoints backed by Supabase Auth + profiles table."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user, get_supabase_gateway
from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.core.security import AuthenticatedUser, require_admin
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.auth import ProfileOut, ProfileUpdate, UserRoleUpdate

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=ProfileOut)
async def get_my_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> ProfileOut:
    profile = await gateway.get_profile(user.user_id, user.raw_token)
    if profile:
        return ProfileOut(**profile)
    return ProfileOut(
        id=user.user_id,
        email=user.email,
        full_name=user.full_name,
        role=user.role if user.role in {"inspector", "admin", "researcher", "viewer"} else "inspector",
    )


@router.patch("/me", response_model=ProfileOut)
async def update_my_profile(
    payload: ProfileUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> ProfileOut:
    updated = await gateway.update_profile(user.user_id, payload.full_name.strip(), user.raw_token)
    return ProfileOut(**updated)


@router.get("/users", response_model=List[ProfileOut])
async def list_users(
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> List[ProfileOut]:
    """Admin only: list team operator profiles and roles."""
    require_admin(user, "Only administrators can view all operator profiles")
    rows = await gateway.list_profiles(user.raw_token)
    return [ProfileOut(**r) for r in rows]


@router.patch("/users/{user_id}/role", response_model=ProfileOut)
async def update_user_role(
    user_id: str,
    payload: UserRoleUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> ProfileOut:
    """Admin only: assign an operator role (inspector, researcher, viewer, admin)."""
    require_admin(user, "Only administrators can change operator roles")
    if user_id == user.user_id and payload.role != "admin":
        raise ValidationError("Administrators cannot demote their own active admin account")
    updated = await gateway.update_profile_role(user_id, payload.role, user.raw_token)
    if not updated:
        raise NotFoundError("User profile not found")
    return ProfileOut(**updated)
