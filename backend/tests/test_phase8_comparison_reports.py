"""Phase 8 tests: historical comparisons (alignment, deltas, uncertainty) and ReportLab PDF reports."""

from __future__ import annotations

from fastapi.testclient import TestClient

from support import FakeInferenceClient, InMemorySupabaseGateway, make_supabase_jwt


def _create_analyzed_inspection(
    client: TestClient,
    headers: dict,
    *,
    airport_name: str,
    runway_identifier: str,
    inspection_date: str,
    runway_section: str = "Touchdown Zone 09L",
) -> tuple[str, str]:
    insp = client.post(
        "/api/v1/inspections",
        headers=headers,
        json={
            "airport_name": airport_name,
            "airport_code": "KRUN",
            "runway_identifier": runway_identifier,
            "inspection_date": inspection_date,
            "runway_section": runway_section,
            "notes": "Scheduled runway sweep",
        },
    ).json()
    insp_id = insp["id"]
    uid = insp["user_id"]
    img = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        headers=headers,
        json={
            "storage_path": f"{uid}/{insp_id}/frame.jpg",
            "original_filename": "frame.jpg",
            "content_type": "image/jpeg",
            "file_size_bytes": 512000,
            "width_px": 1920,
            "height_px": 1080,
        },
    ).json()
    client.post(f"/api/v1/inspections/{insp_id}/images/{img['id']}/analyze", headers=headers)
    return insp_id, img["id"]


def test_historical_comparison_aligned_matching_and_uncertainty(
    client: TestClient, fake_inference: FakeInferenceClient
) -> None:
    fake_inference.mode = "yolo"
    headers = {"Authorization": f"Bearer {make_supabase_jwt('user-1', role='inspector')}"}
    viewer_headers = {"Authorization": f"Bearer {make_supabase_jwt('viewer-1', role='viewer')}"}

    prev_id, _ = _create_analyzed_inspection(
        client, headers, airport_name="Runway Test", runway_identifier="09L/27R", inspection_date="2026-11-01"
    )
    # Increase defect box size in the follow-up capture so progression reports 'worsened'.
    fake_inference.extra_detections = [
        {
            "category": "fod",
            "class_name": "fod",
            "confidence": 0.88,
            "bbox": {
                "x1": 300,
                "y1": 300,
                "x2": 500,
                "y2": 500,
                "x1_norm": 0.2,
                "y1_norm": 0.2,
                "x2_norm": 0.35,
                "y2_norm": 0.35,
            },
            "area_px": 40000,
            "area_ratio": 0.019,
            "is_demo": False,
        }
    ]
    curr_id, _ = _create_analyzed_inspection(
        client, headers, airport_name="Runway Test", runway_identifier="09L/27R", inspection_date="2026-12-01"
    )

    # Viewer cannot create comparisons
    assert (
        client.post(
            "/api/v1/comparisons",
            headers=viewer_headers,
            json={"previous_inspection_id": prev_id, "current_inspection_id": curr_id},
        ).status_code
        == 403
    )

    created = client.post(
        "/api/v1/comparisons",
        headers=headers,
        json={"previous_inspection_id": prev_id, "current_inspection_id": curr_id},
    )
    assert created.status_code == 201
    comp = created.json()
    assert comp["alignment"]["alignment_status"] == "aligned"
    assert len(comp["matched_pairs"]) == 1
    assert comp["matched_pairs"][0]["defect_category"] == "surface_crack"
    assert comp["unmatched_current_count"] == 1  # the newly added FOD

    # Unreliable alignment must suppress 1:1 matched pairs and flag uncertainty
    fake_inference.compare_response = {
        "method": "orb",
        "alignment_status": "unreliable",
        "keypoints_baseline": 40,
        "keypoints_current": 35,
        "good_matches": 5,
        "inlier_count": 2,
        "inlier_ratio": 0.4,
        "projected_boxes": [],
        "warnings": ["Alignment inlier ratio is below threshold."],
        "uncertainty_notice": "1:1 physical defect matching cannot be confirmed.",
    }
    recomputed = client.post(
        "/api/v1/comparisons",
        headers=headers,
        json={"previous_inspection_id": prev_id, "current_inspection_id": curr_id},
    )
    assert recomputed.status_code == 201
    assert recomputed.json()["alignment"]["alignment_status"] == "unreliable"
    assert recomputed.json()["matched_pairs"] == []
    assert recomputed.json()["alignment"]["warnings"]

    # Viewer can read saved comparisons, cannot delete; creator can delete
    assert len(client.get("/api/v1/comparisons", headers=viewer_headers).json()) == 1
    assert client.delete(f"/api/v1/comparisons/{comp['id']}", headers=viewer_headers).status_code == 403
    assert client.delete(f"/api/v1/comparisons/{comp['id']}", headers=headers).status_code == 204


def test_reportlab_pdf_generation_storage_and_rbac(
    client: TestClient, fake_gateway: InMemorySupabaseGateway, fake_inference: FakeInferenceClient
) -> None:
    fake_inference.mode = "demo"
    headers = {"Authorization": f"Bearer {make_supabase_jwt('user-1', role='inspector')}"}
    other_headers = {"Authorization": f"Bearer {make_supabase_jwt('user-2', role='inspector')}"}
    viewer_headers = {"Authorization": f"Bearer {make_supabase_jwt('viewer-1', role='viewer')}"}

    insp_id, _ = _create_analyzed_inspection(
        client, headers, airport_name="PDF Airfield", runway_identifier="18/36", inspection_date="2026-12-11"
    )

    # Only owner or admin can generate a PDF report
    assert (
        client.post("/api/v1/reports", headers=other_headers, json={"inspection_id": insp_id}).status_code
        == 403
    )

    created = client.post("/api/v1/reports", headers=headers, json={"inspection_id": insp_id})
    assert created.status_code == 201
    report = created.json()
    assert report["includes_demo"] is True
    assert report["report_storage_path"].endswith(".pdf")
    assert report["download_signed_url"].startswith("https://example.supabase.co/storage/v1/object/sign/")

    pdf_bytes = fake_gateway.uploaded_objects[("inspection-reports", report["report_storage_path"])]
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000

    # Authenticated viewer can list and refresh download URL, cannot delete
    listed = client.get("/api/v1/reports", headers=viewer_headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert (
        client.get(f"/api/v1/reports/{report['id']}/download", headers=viewer_headers).status_code == 200
    )
    assert client.delete(f"/api/v1/reports/{report['id']}", headers=viewer_headers).status_code == 403

    # Owner deletes report + storage cleanup
    assert client.delete(f"/api/v1/reports/{report['id']}", headers=headers).status_code == 204
    assert ("inspection-reports", report["report_storage_path"]) in fake_gateway.deleted_objects
