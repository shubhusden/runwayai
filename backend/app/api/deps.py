"""FastAPI dependency injection helpers for Supabase Auth and gateways."""

from __future__ import annotations

from dataclasses import replace

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import AuthenticatedUser, verify_supabase_jwt
from app.integrations.inference_client import InferenceClient
from app.integrations.supabase_client import SupabaseGateway
from app.services.analysis_service import AnalysisService
from app.services.comparison_service import ComparisonService
from app.services.defect_service import DefectHistoryService
from app.services.inspection_service import InspectionService
from app.services.report_service import ReportService
from app.services.review_service import ReviewService
from app.services.severity_service import SeverityService

bearer_scheme = HTTPBearer(auto_error=False)


def get_supabase_gateway(settings: Settings = Depends(get_settings)) -> SupabaseGateway:
    return SupabaseGateway(settings)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing bearer token")

    user = verify_supabase_jwt(credentials.credentials, settings)

    # Hydrate authoritative role and full_name from profiles table when available.
    if settings.is_supabase_configured:
        try:
            profile = await gateway.get_profile(user.user_id, user.raw_token)
            if profile:
                user = replace(
                    user,
                    role=profile.get("role") or user.role,
                    full_name=profile.get("full_name") or user.full_name,
                    email=profile.get("email") or user.email,
                )
            else:
                # No profile row: never trust user-editable user_metadata for the role.
                user = replace(user, role="viewer")
        except Exception:
            # Profile lookup failed: fall back to least privilege, because
            # user_metadata.role in the JWT can be edited by the user.
            user = replace(user, role="viewer")

    return user


def get_inspection_service(
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
    settings: Settings = Depends(get_settings),
) -> InspectionService:
    return InspectionService(gateway=gateway, settings=settings)


def get_inference_client(settings: Settings = Depends(get_settings)) -> InferenceClient:
    return InferenceClient(settings)


def get_analysis_service(
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
    inference: InferenceClient = Depends(get_inference_client),
    settings: Settings = Depends(get_settings),
) -> AnalysisService:
    return AnalysisService(gateway=gateway, inference=inference, settings=settings)


def get_review_service(gateway: SupabaseGateway = Depends(get_supabase_gateway)) -> ReviewService:
    return ReviewService(gateway=gateway)


def get_severity_service(gateway: SupabaseGateway = Depends(get_supabase_gateway)) -> SeverityService:
    return SeverityService(gateway=gateway)


def get_defect_service(gateway: SupabaseGateway = Depends(get_supabase_gateway)) -> DefectHistoryService:
    return DefectHistoryService(gateway=gateway)


def get_comparison_service(
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
    inference: InferenceClient = Depends(get_inference_client),
    settings: Settings = Depends(get_settings),
) -> ComparisonService:
    return ComparisonService(gateway=gateway, inference=inference, settings=settings)


def get_report_service(
    gateway: SupabaseGateway = Depends(get_supabase_gateway),
    settings: Settings = Depends(get_settings),
) -> ReportService:
    return ReportService(gateway=gateway, settings=settings)
