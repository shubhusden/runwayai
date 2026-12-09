"""Phase 5: severity is stored with its reasons, follows reviews, and can be overridden or calibrated."""

from __future__ import annotations

from support import InMemorySupabaseGateway, make_supabase_jwt
from test_analysis import _setup
from test_review import _analyzed

from app.services.severity_engine import DEFAULT_CRITERIA

ADMIN = {"Authorization": f"Bearer {make_supabase_jwt('admin-1')}"}


def crack(x1, x2):
    return {"category": "surface_crack", "class_name": "surface_crack", "confidence": 0.5,
            "bbox": {"x1": 0, "y1": 0, "x2": 1, "y2": 1, "x1_norm": x1, "y1_norm": 0.5, "x2_norm": x2,
                     "y2_norm": 0.52},
            "area_px": 10, "area_ratio": (x2 - x1) * 0.02, "is_demo": False}


def test_analysis_stores_score_factors_and_version(client, fake_inference):
    _, _, _, body = _analyzed(client, fake_inference)
    d = body["defects"][0]
    assert d["severity"] == "medium" and d["severity_score"] == 35
    assert [f["key"] for f in d["severity_factors"]] == ["category", "size", "cluster", "zone"]
    assert d["severity_criteria_version"] == "default-prelim-v1" and d["severity_assessed_at"]
    assert d["is_verified_criteria"] is False and "Preliminary" in d["severity_rationale"]


def test_false_positive_clears_severity_and_reduces_cluster(client, fake_inference, fake_gateway):
    fake_inference.extra_detections = [crack(0.1, 0.12), crack(0.3, 0.32)]
    insp_id, _, headers, body = _analyzed(client, fake_inference)
    assert {d["severity_score"] for d in body["defects"]} == {45, 35}  # 3 cracks: +10 cluster each (+10 touchdown)
    target = next(d for d in body["defects"] if d["severity_score"] == 35)
    url = f"/api/v1/inspections/{insp_id}/defects/{target['id']}/review"
    d = client.patch(url, headers=headers, json={"review_status": "false_positive"}).json()
    assert d["severity"] == "unassessed" and d["severity_score"] is None and "false positive" in d["severity_rationale"]
    others = [x for x in fake_gateway.defects.values() if x["id"] != target["id"]]
    assert sorted(x["severity_score"] for x in others) == [25, 35]  # cluster bonus gone

    d = client.patch(url, headers=headers, json={"review_status": "pending"}).json()
    assert d["severity"] == "medium" and d["severity_score"] == 35  # undo restores rule result


def test_missed_box_is_scored_and_joins_the_cluster(client, fake_inference, fake_gateway):
    fake_inference.extra_detections = [crack(0.1, 0.12)]
    insp_id, img_id, headers, _ = _analyzed(client, fake_inference)
    r = client.post(f"/api/v1/inspections/{insp_id}/images/{img_id}/defects", headers=headers,
                    json={"defect_category": "surface_crack", "x1_norm": 0.6, "y1_norm": 0.6,
                          "x2_norm": 0.62, "y2_norm": 0.62})
    m = r.json()
    assert m["severity_source"] == "rules" and m["severity_score"] == 35  # 15 + cluster 10 + zone 10
    assert all(d["severity_score"] >= 35 for d in fake_gateway.defects.values())
    client.delete(f"/api/v1/inspections/{insp_id}/defects/{m['id']}", headers=headers)
    assert sorted(d["severity_score"] for d in fake_gateway.defects.values()) == [25, 35]


def test_override_needs_note_survives_reassess_and_reverts(client, fake_inference, fake_gateway):
    insp_id, _, headers, body = _analyzed(client, fake_inference)
    did = body["defects"][0]["id"]
    url = f"/api/v1/inspections/{insp_id}/defects/{did}/severity"
    assert client.patch(url, headers=headers, json={"severity": "critical"}).status_code == 422
    other = {"Authorization": f"Bearer {make_supabase_jwt('user-2')}"}
    assert client.patch(url, headers=other, json={"severity": "high", "note": "x"}).status_code == 403

    d = client.patch(url, headers=headers, json={"severity": "critical", "note": "Edge of crack is spalling"}).json()
    assert d["severity"] == "critical" and d["severity_source"] == "inspector"
    assert d["severity_override_by"] == "user-1" and "rules said Medium (score 35)" in d["severity_rationale"]
    assert d["severity_score"] == 35  # the rule score stays visible

    r = client.post(f"/api/v1/inspections/{insp_id}/severity/reassess", headers=headers).json()
    assert r["skipped_overrides"] == 1 and fake_gateway.defects[did]["severity"] == "critical"

    d = client.patch(url, headers=headers, json={"severity": None}).json()
    assert d["severity"] == "medium" and d["severity_source"] == "rules" and d["severity_override_note"] is None


def test_demo_rows_cannot_be_overridden(client, fake_inference):
    insp_id, _, headers, body = _analyzed(client, fake_inference, "demo")
    did = body["defects"][0]["id"]
    r = client.patch(f"/api/v1/inspections/{insp_id}/defects/{did}/severity", headers=headers,
                     json={"severity": "low", "note": "n/a"})
    assert r.status_code == 422


def test_section_change_rescores(client, fake_inference, fake_gateway):
    insp_id, _, headers, _ = _analyzed(client, fake_inference)
    r = client.patch(f"/api/v1/inspections/{insp_id}", headers=headers, json={"runway_section": "East shoulder"})
    assert r.status_code == 200, r.text
    d = r.json()["images"][0]["defects"][0]
    assert d["severity_score"] == 15 and d["severity"] == "low"


def test_airport_criteria_admin_only_and_verification(client, fake_inference, fake_gateway: InMemorySupabaseGateway):
    insp_id, _, headers, _ = _analyzed(client, fake_inference)
    airport_id = fake_gateway.inspections[insp_id]["airport_id"]
    data = DEFAULT_CRITERIA.model_dump(mode="json")
    data["categories"]["surface_crack"]["base_points"] = 50

    r = client.get(f"/api/v1/severity/criteria?airport_id={airport_id}", headers=headers).json()
    assert r["source"] == "default" and r["is_verified"] is False
    assert client.put(f"/api/v1/severity/criteria/{airport_id}", headers=headers,
                      json={"criteria": data}).status_code == 403

    r = client.put(f"/api/v1/severity/criteria/{airport_id}", headers=ADMIN, json={"criteria": data})
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "airport" and r.json()["is_verified"] is False and r.json()["version"] == 1

    r = client.put(f"/api/v1/severity/criteria/{airport_id}", headers=ADMIN,
                   json={"criteria": data, "approval_reference": "AMM ch. 4.2 pavement defects, rev 3"}).json()
    assert r["is_verified"] is True and r["version"] == 2 and r["version_label"].endswith("-v2")

    out = client.post(f"/api/v1/inspections/{insp_id}/severity/reassess", headers=headers).json()
    assert out["is_verified_criteria"] is True and out["updated"] == 1
    d = next(iter(fake_gateway.defects.values()))
    assert d["severity_score"] == 70 and d["severity"] == "high" and d["is_verified_criteria"] is True

    bad = {**data, "levels": {"medium": 60, "high": 50, "critical": 90}}
    assert client.put(f"/api/v1/severity/criteria/{airport_id}", headers=ADMIN,
                      json={"criteria": bad}).status_code == 422
    assert client.delete(f"/api/v1/severity/criteria/{airport_id}", headers=ADMIN).status_code == 204
    assert client.get(f"/api/v1/severity/criteria?airport_id={airport_id}", headers=headers).json()["source"] == "default"


def test_summary_counts_priority_and_demo_exclusion(client, fake_inference):
    fake_inference.extra_detections = [
        {"category": "fod", "class_name": "fod", "confidence": 0.3,
         "bbox": {"x1": 0, "y1": 0, "x2": 1, "y2": 1, "x1_norm": 0.4, "y1_norm": 0.4, "x2_norm": 0.6, "y2_norm": 0.6},
         "area_px": 10, "area_ratio": 0.04, "is_demo": False},
    ]
    insp_id, _, headers, body = _analyzed(client, fake_inference)
    fod = next(d for d in body["defects"] if d["defect_category"] == "fod")
    assert fod["severity"] == "critical"  # 55 + 30 (>= 4% of frame) + 10 touchdown
    _analyzed(client, fake_inference, "demo")

    s = client.get("/api/v1/severity/summary", headers=headers).json()
    assert s["totals"]["critical"] == 1 and s["totals"]["medium"] == 1 and s["includes_demo"] is False
    assert s["priority"][0]["id"] == fod["id"] and s["priority"][0]["runway"] == "09L"
    assert s["preliminary"] == 2 and s["verified"] == 0
    assert len(s["inspections"]) == 1 and s["criteria_versions"] == ["default-prelim-v1"]

    s = client.get("/api/v1/severity/summary?include_demo=true", headers=headers).json()
    assert s["totals"]["critical"] == 2 and len(s["inspections"]) == 2

    client.patch(f"/api/v1/inspections/{insp_id}/defects/{fod['id']}/review", headers=headers,
                 json={"review_status": "false_positive"})
    s = client.get(f"/api/v1/severity/summary?inspection_id={insp_id}", headers=headers).json()
    assert s["totals"]["critical"] == 0 and s["false_positives_excluded"] == 1
