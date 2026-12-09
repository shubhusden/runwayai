"""Phase 4: inspector review of detections and field FP/FN statistics."""

from __future__ import annotations

from fastapi.testclient import TestClient

from support import InMemorySupabaseGateway, make_supabase_jwt
from test_analysis import _setup

BOX = {"x1_norm": 0.5, "y1_norm": 0.5, "x2_norm": 0.6, "y2_norm": 0.7}


def _analyzed(client: TestClient, fake_inference, mode="yolo"):
    fake_inference.mode = mode
    insp_id, img_id, headers = _setup(client)
    r = client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=headers)
    assert r.status_code == 200, r.text
    return insp_id, img_id, headers, r.json()


def test_new_detections_are_pending_and_sourced(client, fake_inference):
    _, _, _, body = _analyzed(client, fake_inference)
    d = body["defects"][0]
    assert d["review_status"] == "pending" and d["detection_source"] == "model"
    assert body["analysis_params"]["tile_size"] == 0
    insp_id, _, headers, body = _analyzed(client, fake_inference, "demo")
    assert body["defects"][0]["detection_source"] == "demo"
    image = client.get(f"/api/v1/inspections/{insp_id}", headers=headers).json()["images"][0]
    assert image["analysis_params"]["inference_mode"] == "demo"


def test_review_confirm_and_false_positive(client, fake_inference, fake_gateway: InMemorySupabaseGateway):
    insp_id, _, headers, body = _analyzed(client, fake_inference)
    did = body["defects"][0]["id"]
    url = f"/api/v1/inspections/{insp_id}/defects/{did}/review"
    r = client.patch(url, headers=headers, json={"review_status": "false_positive", "review_note": "tyre mark"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["review_status"] == "false_positive" and d["reviewed_by"] == "user-1" and d["reviewed_at"]
    assert d["review_note"] == "tyre mark"
    d = client.patch(url, headers=headers, json={"review_status": "pending"}).json()
    assert d["reviewed_by"] is None and d["reviewed_at"] is None
    assert client.patch(url, headers=headers, json={"review_status": "maybe"}).status_code == 422


def test_only_owner_or_admin_can_review(client, fake_inference):
    insp_id, img_id, _, body = _analyzed(client, fake_inference)
    did = body["defects"][0]["id"]
    for user in ("user-2", "viewer-1"):
        h = {"Authorization": f"Bearer {make_supabase_jwt(user)}"}
        assert client.patch(f"/api/v1/inspections/{insp_id}/defects/{did}/review", headers=h,
                            json={"review_status": "confirmed"}).status_code == 403
        assert client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/defects", headers=h,
                           json={"defect_category": "fod", **BOX}).status_code == 403
    admin = {"Authorization": f"Bearer {make_supabase_jwt('admin-1')}"}
    assert client.patch(f"/api/v1/inspections/{insp_id}/defects/{did}/review", headers=admin,
                        json={"review_status": "confirmed"}).status_code == 200


def test_missed_defect_roundtrip_survives_reanalysis(client, fake_inference, fake_gateway):
    insp_id, img_id, headers, _ = _analyzed(client, fake_inference)
    r = client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/defects", headers=headers,
                    json={"defect_category": "standing_water", "x1_norm": 0.6, "y1_norm": 0.7,
                          "x2_norm": 0.5, "y2_norm": 0.5, "review_note": "puddle near edge light"})
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["detection_source"] == "manual" and m["review_status"] == "confirmed"
    assert m["confidence_score"] is None and m["is_demo"] is False and m["model_version"] is None
    b = m["bounding_box"]
    assert (b["x1_norm"], b["x2_norm"]) == (0.5, 0.6)  # re-ordered
    assert b["x1"] == 960 and b["y2"] == 756  # 1920 x 1080 image from the analysis

    # re-analysis replaces detector rows but keeps the manual box
    body = client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/analyze", headers=headers).json()
    assert {d["detection_source"] for d in body["defects"]} == {"model", "manual"}
    assert len(fake_gateway.defects) == 2

    # manual boxes cannot be "reviewed", detector boxes cannot be deleted
    assert client.patch(f"/api/v1/inspections/{insp_id}/defects/{m['id']}/review", headers=headers,
                        json={"review_status": "false_positive"}).status_code == 422
    model_id = next(d["id"] for d in body["defects"] if d["detection_source"] == "model")
    assert client.delete(f"/api/v1/inspections/{insp_id}/defects/{model_id}", headers=headers).status_code == 422
    assert client.delete(f"/api/v1/inspections/{insp_id}/defects/{m['id']}", headers=headers).status_code == 204
    assert len(fake_gateway.defects) == 1


def test_missed_defect_validation(client, fake_inference):
    insp_id, img_id, headers = _setup(client)
    url = f"/api/v1/inspections/{insp_id}/images/{img_id}/defects"
    assert client.post(url, headers=headers, json={"defect_category": "fod", **BOX}).status_code == 422  # not analyzed
    insp_id, img_id, headers, _ = _analyzed(client, fake_inference)
    url = f"/api/v1/inspections/{insp_id}/images/{img_id}/defects"
    tiny = {"x1_norm": 0.5, "y1_norm": 0.5, "x2_norm": 0.5005, "y2_norm": 0.6}
    assert client.post(url, headers=headers, json={"defect_category": "fod", **tiny}).status_code == 422
    assert client.post(url, headers=headers, json={"defect_category": "car", **BOX}).status_code == 422


def test_quality_summary(client, fake_inference):
    insp_id, img_id, headers, body = _analyzed(client, fake_inference)
    did = body["defects"][0]["id"]
    q = client.get("/api/v1/analysis/quality", headers=headers).json()
    crack = next(c for c in q["categories"] if c["defect_category"] == "surface_crack")
    assert crack["detections"] == 1 and crack["pending"] == 1 and crack["precision_estimate"] is None
    assert q["reviewed_fraction"] == 0.0 and q["model_versions"] == ["runway-yolo11n-640-20261207-1830"]

    client.patch(f"/api/v1/inspections/{insp_id}/defects/{did}/review", headers=headers,
                 json={"review_status": "confirmed"})
    client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/defects", headers=headers,
                json={"defect_category": "surface_crack", **BOX})
    q = client.get(f"/api/v1/analysis/quality?inspection_id={insp_id}", headers=headers).json()
    crack = next(c for c in q["categories"] if c["defect_category"] == "surface_crack")
    assert (crack["confirmed"], crack["missed"]) == (1, 1)
    assert crack["precision_estimate"] == 1.0 and crack["recall_estimate"] == 0.5
    assert q["totals"]["detections"] == 1 and q["reviewed_fraction"] == 1.0

    # the manual box is attributed to the model that missed it
    q = client.get("/api/v1/analysis/quality?model_version=runway-yolo11n-640-20261207-1830",
                   headers=headers).json()
    assert q["totals"]["missed"] == 1
    q = client.get("/api/v1/analysis/quality?model_version=other", headers=headers).json()
    assert q["totals"]["detections"] == 0 and q["totals"]["missed"] == 0


def test_quality_excludes_demo_by_default(client, fake_inference):
    _analyzed(client, fake_inference, "demo")
    viewer = {"Authorization": f"Bearer {make_supabase_jwt('viewer-1')}"}
    assert client.get("/api/v1/analysis/quality", headers=viewer).json()["totals"]["detections"] == 0
    q = client.get("/api/v1/analysis/quality?include_demo=true", headers=viewer).json()
    assert q["totals"]["detections"] == 1 and q["includes_demo"] is True
