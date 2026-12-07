"""Health endpoint and Vercel Python entrypoint tests."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["deployment_platform"] == "vercel+supabase"
    assert body["supabase_configured"] is True
    assert body["ai_inference_mode"] == "demo"


def test_vercel_api_entrypoint_exports_fastapi_app() -> None:
    entrypoint_path = Path(__file__).resolve().parents[2] / "api" / "index.py"
    spec = importlib.util.spec_from_file_location("vercel_api_index", entrypoint_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "app")
    assert module.app.title == "RunwayAI"
