"""Service health and configuration diagnostics endpoint."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.core.config import Settings, get_settings
from app.integrations.inference_client import InferenceClient
from app.schemas.inspection import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health_check(
    deep: bool = Query(default=False, description="Probe external inference service /health"),
    settings: Settings = Depends(get_settings),
) -> HealthOut:
    inference_reachable: Optional[bool] = None
    inference_service_mode: Optional[str] = None
    inference_model_version: Optional[str] = None

    if deep:
        if not settings.is_inference_configured:
            inference_reachable = False
        else:
            probe = await InferenceClient(settings).health()
            if probe is not None:
                inference_reachable = True
                inference_service_mode = probe.get("inference_mode")
                inference_model_version = probe.get("model_version")
            else:
                inference_reachable = False

    return HealthOut(
        status="ok",
        app_name=settings.app_name,
        environment=settings.app_env,
        deployment_platform="vercel+supabase",
        supabase_configured=settings.is_supabase_configured,
        ai_inference_mode=settings.ai_inference_mode,
        ai_inference_configured=settings.is_inference_configured,
        inference_reachable=inference_reachable,
        inference_service_mode=inference_service_mode,
        inference_model_version=inference_model_version,
        timestamp=datetime.now(timezone.utc),
    )
