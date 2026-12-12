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
    assert body["inference_reachable"] is None


def test_health_deep_probe_handles_reachable_and_unreachable(
    client: TestClient, test_settings, monkeypatch
) -> None:
    from app.integrations.inference_client import InferenceClient

    monkeypatch.setattr(test_settings, "ai_inference_service_url", "https://inference.test")

    async def fake_ok(self, *, timeout_seconds: float = 4.0):
        return {
            "status": "ok",
            "inference_mode": "yolo",
            "model_version": "runway-yolo11n-v1",
        }

    monkeypatch.setattr(InferenceClient, "health", fake_ok)
    resp = client.get("/api/v1/health?deep=true")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_inference_configured"] is True
    assert body["inference_reachable"] is True
    assert body["inference_service_mode"] == "yolo"
    assert body["inference_model_version"] == "runway-yolo11n-v1"

    async def fake_down(self, *, timeout_seconds: float = 4.0):
        return None

    monkeypatch.setattr(InferenceClient, "health", fake_down)
    resp_down = client.get("/api/v1/health?deep=true")
    assert resp_down.status_code == 200
    assert resp_down.json()["inference_reachable"] is False


def test_vercel_api_entrypoint_exports_fastapi_app() -> None:
    entrypoint_path = Path(__file__).resolve().parents[2] / "api" / "index.py"
    spec = importlib.util.spec_from_file_location("vercel_api_index", entrypoint_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "app")
    assert module.app.title == "RunwayAI"
