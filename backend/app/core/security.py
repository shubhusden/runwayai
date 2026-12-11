"""Supabase JWT verification supporting JWKS (ES256/RS256) and HS256 secrets."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict

import jwt
from jwt import InvalidTokenError, PyJWKClient

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError

VALID_ROLES = frozenset({"admin", "inspector", "researcher", "viewer"})
WRITER_ROLES = frozenset({"admin", "inspector", "researcher"})


def require_writer(user: "AuthenticatedUser", detail: str = "Viewer accounts have read-only access") -> None:
    """Enforce that the caller holds a non-viewer writer role."""
    if user.role not in WRITER_ROLES:
        raise AuthorizationError(detail)


def require_admin(user: "AuthenticatedUser", detail: str = "Admin privileges required") -> None:
    """Enforce that the caller holds the admin role."""
    if user.role != "admin":
        raise AuthorizationError(detail)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified Supabase JWT user identity."""

    user_id: str
    email: str
    role: str
    full_name: str
    raw_token: str


@lru_cache(maxsize=4)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True, lifespan=300)


def verify_supabase_jwt(token: str, settings: Settings) -> AuthenticatedUser:
    """Decode and cryptographically verify a Supabase access JWT."""
    if not token or not token.strip():
        raise AuthenticationError("Missing bearer token")

    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise AuthenticationError(f"Malformed JWT header: {exc}") from exc

    alg = str(header.get("alg", "")).upper()
    payload: Dict[str, Any]

    try:
        if alg.startswith("HS"):
            if not settings.supabase_jwt_secret:
                raise AuthenticationError("Server JWT secret is not configured for HS256 verification")
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=[alg],
                audience="authenticated",
                options={"verify_aud": True},
            )
        elif alg in {"ES256", "RS256", "EDDSA"}:
            jwks_url = settings.effective_jwks_url
            if not jwks_url:
                raise AuthenticationError("Supabase JWKS URL is not configured")
            signing_key = _get_jwks_client(jwks_url).get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience="authenticated",
                options={"verify_aud": True},
            )
        else:
            raise AuthenticationError(f"Unsupported JWT algorithm: {alg or 'unknown'}")
    except AuthenticationError:
        raise
    except InvalidTokenError as exc:
        raise AuthenticationError(f"Invalid or expired token: {exc}") from exc
    except Exception as exc:
        raise AuthenticationError(f"Token verification failed: {exc}") from exc

    sub = payload.get("sub")
    if not sub:
        raise AuthenticationError("Token missing subject claim")

    user_meta = payload.get("user_metadata") or {}
    return AuthenticatedUser(
        user_id=str(sub),
        email=str(payload.get("email") or ""),
        role=str(user_meta.get("role") or "inspector"),
        full_name=str(user_meta.get("full_name") or ""),
        raw_token=token,
    )
