"""Application settings loaded from environment variables (Vercel + Supabase)."""

from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for RunwayAI FastAPI API."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "RunwayAI"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_jwks_url: str = ""

    # Supabase Private Storage Buckets
    supabase_bucket_originals: str = "inspection-originals"
    supabase_bucket_annotated: str = "inspection-annotated"
    supabase_bucket_reports: str = "inspection-reports"
    signed_url_expires_seconds: int = 3600

    # Upload Restrictions
    max_upload_size_mb: int = Field(default=25, ge=1, le=100)
    allowed_image_extensions: str = "jpg,jpeg,png,webp"

    # AI / Computer Vision Pipeline
    ai_inference_mode: str = "demo"
    ai_inference_service_url: str = ""
    ai_inference_api_key: str = ""
    # Keep below Vercel's function maxDuration (30 s in vercel.json).
    ai_inference_timeout_seconds: float = Field(default=25.0, gt=0, le=300)
    ai_inference_signed_url_seconds: int = Field(default=300, ge=60, le=3600)
    yolo_confidence_threshold: float = Field(default=0.35, ge=0.0, le=1.0)

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {
            ext.strip().lower().lstrip(".")
            for ext in self.allowed_image_extensions.split(",")
            if ext.strip()
        }

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_jwks_url(self) -> str:
        if self.supabase_jwks_url.strip():
            return self.supabase_jwks_url.strip()
        if self.supabase_url.strip():
            return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return ""

    @property
    def is_inference_configured(self) -> bool:
        return bool(self.ai_inference_service_url.strip())

    @property
    def is_supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and (self.supabase_anon_key.strip() or self.supabase_service_role_key.strip()))


@lru_cache
def get_settings() -> Settings:
    return Settings()
