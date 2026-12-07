"""Inference service settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _list(value: str | None, default: str) -> list[str]:
    return [v.strip().lower() for v in (value if value is not None else default).split(",") if v.strip()]


@dataclass
class ServiceSettings:
    api_key: str | None = None
    allow_unauthenticated: bool = False
    allowed_image_hosts: list[str] = field(default_factory=lambda: ["*.supabase.co"])
    allow_http_urls: bool = False
    max_image_bytes: int = 25 * 1024 * 1024
    fetch_timeout_s: float = 20.0
    max_side_px: int = 4096
    apply_clahe: bool = False
    cors_origins: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "ServiceSettings":
        env = os.environ.get
        key = env("INFERENCE_API_KEY") or env("AI_INFERENCE_API_KEY")
        if key in {"", "CHANGE_ME_INFERENCE_API_KEY"}:
            key = None
        return cls(
            api_key=key,
            allow_unauthenticated=_bool(env("INFERENCE_ALLOW_UNAUTHENTICATED")),
            allowed_image_hosts=_list(env("INFERENCE_ALLOWED_IMAGE_HOSTS"), "*.supabase.co"),
            allow_http_urls=_bool(env("INFERENCE_ALLOW_HTTP_URLS")),
            max_image_bytes=int(float(env("MAX_UPLOAD_SIZE_MB", "25")) * 1024 * 1024),
            fetch_timeout_s=float(env("INFERENCE_FETCH_TIMEOUT_S", "20")),
            max_side_px=int(env("INFERENCE_MAX_SIDE_PX", "4096")),
            apply_clahe=_bool(env("INFERENCE_APPLY_CLAHE")),
            cors_origins=_list(env("INFERENCE_CORS_ORIGINS"), ""),
        )
