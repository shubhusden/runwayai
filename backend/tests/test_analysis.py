"""Phase 3: analyze endpoint stores detections honestly (demo labelled; severity from rules, Phase 5)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import UpstreamError
from app.integrations.inference_client import InferenceClient
from support import FakeInferenceClient, InMemorySupabaseGateway, make_supabase_jwt


def _setup(client: TestClient, user: str = "user-1") -> tuple[str, str, dict]:
    headers = {"Authorization": f"Bearer {make_supabase_jwt(user)}"}
    insp = client.post("/api/v1/inspections", headers=headers, json={
        "airport_name": "Metro Aviation Field", "runway_identifier": "09L",
        "inspection_date": "2026-12-07", "runway_section": "Touchdown Zone A",
    }).json()
    img = client.post(f"/api/v1/inspections/{insp['id']}/images", headers=headers, json={
        "storage_path": f"{user}/{insp['id']}/a.jpg", "original_filename": "a.jpg",
        "content_type": "image/jpeg", "file_size_bytes": 1000,
    }).json()
    return insp["id"], img["id"], headers


def test_demo_analysis_is_stored_as_demo(client, fake_gateway: InMemorySupabaseGateway, fake_inference):
    insp_id, img_id, headers = _setup(client)
    r = client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["inference_mode"] == "demo" and body["demo_notice"]
    assert body["defect_count"] == 1  # unknown category dropped
    d = body["defects"][0]
    assert d["is_demo"] is True and d["confidence_score"] is None
    # Phase 5: rules score it (crack 15 + extent 18.5% +10 + touchdown zone +10 = 35 -> medium),
    # unverified because no airport criteria were approved.
    assert d["severity"] == "medium" and d["severity_score"] == 35 and d["severity_source"] == "rules"
    assert d["is_verified_criteria"] is False
    assert d["measured_dimensions"]["units"] == "pixels"
    assert fake_inference.calls[0].startswith("https://example.supabase.co/storage/v1/object/sign/inspection-originals/")
    assert ("inspection-annotated", f"user-1/{insp_id}/{img_id}_annotated.jpg") in fake_gateway.uploaded_objects

    detail = client.get(f"/api/v1/inspections/{insp_id}", headers=headers).json()
    assert detail["status"] == "analyzed"
    image = detail["images"][0]
    assert image["inference_mode"] == "demo" and image["analyzed_at"]
    assert image["width_px"] == 1920 and len(image["defects"]) == 1
    assert image["annotated_signed_url"]


def test_reanalysis_replaces_previous_defects(client, fake_gateway):
    insp_id, img_id, headers = _setup(client)
    client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=headers)
    client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=headers)
    assert len(fake_gateway.defects) == 1


def test_yolo_result_keeps_confidence(client, fake_inference):
    fake_inference.mode = "yolo"
    insp_id, img_id, headers = _setup(client)
    d = client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=headers).json()["defects"][0]
    assert d["is_demo"] is False and d["confidence_score"] == pytest.approx(0.81)
    assert d["severity"] == "medium"  # same box as demo: confidence does not change severity


def test_backend_in_yolo_mode_refuses_demo_output(client, test_settings: Settings, fake_gateway):
    test_settings.ai_inference_mode = "yolo"
    insp_id, img_id, headers = _setup(client)
    r = client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=headers)
    assert r.status_code == 503
    assert not fake_gateway.defects
    assert fake_gateway.inspections[insp_id]["status"] == "failed"


def test_only_owner_or_admin_can_analyze(client):
    insp_id, img_id, _ = _setup(client, "user-1")
    other = {"Authorization": f"Bearer {make_supabase_jwt('user-2')}"}
    assert client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=other).status_code == 403
    admin = {"Authorization": f"Bearer {make_supabase_jwt('admin-1', role='inspector')}"}
    assert client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=admin).status_code == 200


def test_metadata_role_is_not_trusted_without_profile(client):
    insp_id, img_id, _ = _setup(client, "user-1")
    spoof = {"Authorization": f"Bearer {make_supabase_jwt('no-profile', role='admin')}"}
    assert client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=spoof).status_code == 403


def test_unknown_image_is_404(client):
    insp_id, _, headers = _setup(client)
    assert client.post(f"/api/v1/inspections/{insp_id}/images/nope/analyze", headers=headers).status_code == 404


def test_inference_errors_mark_inspection_failed(client, fake_inference: FakeInferenceClient, fake_gateway):
    fake_inference.error = UpstreamError("AI inference service timed out", status_code=504)
    insp_id, img_id, headers = _setup(client)
    r = client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=headers)
    assert r.status_code == 504
    assert fake_gateway.inspections[insp_id]["status"] == "failed"


@pytest.mark.anyio
async def test_inference_client_sends_key_and_maps_errors(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers.get("x-api-key")
        if b"bad" in request.content:
            return httpx.Response(422, json={"detail": "Unsupported image type"})
        return httpx.Response(200, json={"inference_mode": "demo", "detections": []})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    c = InferenceClient(Settings(ai_inference_service_url="http://svc:8001", ai_inference_api_key="k"))
    assert (await c.detect("https://x.supabase.co/ok"))["inference_mode"] == "demo"
    assert seen["key"] == "k"
    with pytest.raises(UpstreamError) as e:
        await c.detect("https://x.supabase.co/bad")
    assert e.value.status_code == 422
    with pytest.raises(UpstreamError) as e:
        await InferenceClient(Settings(ai_inference_service_url="")).detect("u")
    assert e.value.status_code == 503
