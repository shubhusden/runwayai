"""Shared pytest fixtures for RunwayAI FastAPI backend tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_inference_client, get_supabase_gateway
from app.core.config import Settings, get_settings
from app.main import create_app
from support import TEST_JWT_SECRET, FakeInferenceClient, InMemorySupabaseGateway


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        app_name="RunwayAI",
        app_env="test",
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        supabase_jwt_secret=TEST_JWT_SECRET,
        max_upload_size_mb=10,
        allowed_image_extensions="jpg,jpeg,png,webp",
        ai_inference_mode="demo",
    )


@pytest.fixture()
def fake_gateway() -> InMemorySupabaseGateway:
    gw = InMemorySupabaseGateway()
    gw.profiles["user-1"] = {
        "id": "user-1",
        "email": "inspector@runwayai.test",
        "full_name": "Test Inspector",
        "role": "inspector",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    gw.profiles["user-2"] = {
        "id": "user-2",
        "email": "other@runwayai.test",
        "full_name": "Other Inspector",
        "role": "inspector",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    gw.profiles["viewer-1"] = {
        "id": "viewer-1",
        "email": "viewer@runwayai.test",
        "full_name": "ReadOnly Viewer",
        "role": "viewer",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    gw.profiles["admin-1"] = {
        "id": "admin-1",
        "email": "admin@runwayai.test",
        "full_name": "Ops Admin",
        "role": "admin",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return gw


@pytest.fixture()
def fake_inference() -> FakeInferenceClient:
    return FakeInferenceClient()


@pytest.fixture()
def client(
    test_settings: Settings, fake_gateway: InMemorySupabaseGateway, fake_inference: FakeInferenceClient
) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_supabase_gateway] = lambda: fake_gateway
    app.dependency_overrides[get_inference_client] = lambda: fake_inference
    return TestClient(app)
