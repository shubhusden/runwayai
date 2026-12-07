"""Service health and configuration diagnostics endpoint."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.inspection import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthOut:
    return HealthOut(
        status="ok",
        app_name=settings.app_name,
        environment=settings.app_env,
        deployment_platform="vercel+supabase",
        supabase_configured=settings.is_supabase_configured,
        ai_inference_mode=settings.ai_inference_mode,
        ai_inference_configured=settings.is_inference_configured,
        timestamp=datetime.now(timezone.utc),
    )
