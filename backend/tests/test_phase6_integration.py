"""Phase 6 tests: complete REST CRUD, persistent defect history, signed URL lifecycle, and RBAC."""

from __future__ import annotations

from fastapi.testclient import TestClient

from support import FakeInferenceClient, InMemorySupabaseGateway, make_supabase_jwt


def test_airports_and_runways_crud_with_rbac(
    client: TestClient, fake_gateway: InMemorySupabaseGateway
) -> None:
    inspector_headers = {"Authorization": f"Bearer {make_supabase_jwt('user-1', role='inspector')}"}
    other_headers = {"Authorization": f"Bearer {make_supabase_jwt('user-2', role='inspector')}"}
    admin_headers = {"Authorization": f"Bearer {make_supabase_jwt('admin-1', role='admin')}"}
    viewer_headers = {"Authorization": f"Bearer {make_supabase_jwt('viewer-1', role='viewer')}"}

    # Viewer cannot create airport
    assert (
        client.post(
            "/api/v1/airports",
            headers=viewer_headers,
            json={"airport_name": "Viewer Field", "airport_code": "KVWR"},
        ).status_code
        == 403
    )

    # Inspector creates airport + runway
    created_apt = client.post(
        "/api/v1/airports",
        headers=inspector_headers,
        json={"airport_name": "North Airfield", "airport_code": "KNTH", "location": "North"},
    )
    assert created_apt.status_code == 201
    apt_id = created_apt.json()["id"]

    created_rwy = client.post(
        f"/api/v1/airports/{apt_id}/runways",
        headers=inspector_headers,
        json={"runway_identifier": "09L/27R", "runway_length": 3200, "runway_width": 45},
    )
    assert created_rwy.status_code == 201
    rwy_id = created_rwy.json()["id"]

    # Detail returns airport + runways
    detail = client.get(f"/api/v1/airports/{apt_id}", headers=viewer_headers)
    assert detail.status_code == 200
    assert len(detail.json()["runways"]) == 1
    assert detail.json()["runways"][0]["runway_identifier"] == "09L/27R"

    # Non-creator inspector cannot update airport; creator can
    assert (
        client.patch(
            f"/api/v1/airports/{apt_id}",
            headers=other_headers,
            json={"location": "Hijacked"},
        ).status_code
        == 403
    )
    upd_apt = client.patch(
        f"/api/v1/airports/{apt_id}",
        headers=inspector_headers,
        json={"location": "North Sector"},
    )
    assert upd_apt.status_code == 200
    assert upd_apt.json()["location"] == "North Sector"

    # Only admin can update/delete runways or delete airports
    assert (
        client.patch(
            f"/api/v1/airports/{apt_id}/runways/{rwy_id}",
            headers=inspector_headers,
            json={"runway_length": 3500},
        ).status_code
        == 403
    )
    upd_rwy = client.patch(
        f"/api/v1/airports/{apt_id}/runways/{rwy_id}",
        headers=admin_headers,
        json={"runway_length": 3500},
    )
    assert upd_rwy.status_code == 200
    assert upd_rwy.json()["runway_length"] == 3500

    assert client.delete(f"/api/v1/airports/{apt_id}/runways/{rwy_id}", headers=inspector_headers).status_code == 403
    assert client.delete(f"/api/v1/airports/{apt_id}/runways/{rwy_id}", headers=admin_headers).status_code == 204
    assert client.delete(f"/api/v1/airports/{apt_id}", headers=inspector_headers).status_code == 403
    assert client.delete(f"/api/v1/airports/{apt_id}", headers=admin_headers).status_code == 204
    assert apt_id not in fake_gateway.airports


def test_admin_user_role_management_and_rbac(
    client: TestClient, fake_gateway: InMemorySupabaseGateway
) -> None:
    fake_gateway.profiles["admin-1"] = {
        "id": "admin-1",
        "email": "admin@runwayai.test",
        "full_name": "Chief Admin",
        "role": "admin",
    }
    fake_gateway.profiles["op-1"] = {
        "id": "op-1",
        "email": "op@runwayai.test",
        "full_name": "Field Operator",
        "role": "inspector",
    }

    admin_headers = {"Authorization": f"Bearer {make_supabase_jwt('admin-1', role='admin')}"}
    op_headers = {"Authorization": f"Bearer {make_supabase_jwt('op-1', role='inspector')}"}

    # Non-admin cannot list users or change roles
    assert client.get("/api/v1/auth/users", headers=op_headers).status_code == 403
    assert (
        client.patch(
            "/api/v1/auth/users/op-1/role",
            headers=op_headers,
            json={"role": "admin"},
        ).status_code
        == 403
    )

    users_resp = client.get("/api/v1/auth/users", headers=admin_headers)
    assert users_resp.status_code == 200
    assert any(u["id"] == "op-1" for u in users_resp.json())

    # Admin promotes/changes op-1 to researcher
    role_resp = client.patch(
        "/api/v1/auth/users/op-1/role",
        headers=admin_headers,
        json={"role": "researcher"},
    )
    assert role_resp.status_code == 200
    assert role_resp.json()["role"] == "researcher"

    # Self-demotion is blocked
    assert (
        client.patch(
            "/api/v1/auth/users/admin-1/role",
            headers=admin_headers,
            json={"role": "viewer"},
        ).status_code
        == 422
    )

    # Unknown profile returns 404
    assert (
        client.patch(
            "/api/v1/auth/users/missing-user/role",
            headers=admin_headers,
            json={"role": "viewer"},
        ).status_code
        == 404
    )


def test_signed_url_lifecycle_and_persistent_defect_history(
    client: TestClient, fake_gateway: InMemorySupabaseGateway, fake_inference: FakeInferenceClient
) -> None:
    fake_inference.mode = "yolo"
    fake_inference.extra_detections = [
        {
            "category": "fod",
            "class_name": "fod",
            "confidence": 0.91,
            "bbox": {
                "x1": 100,
                "y1": 100,
                "x2": 320,
                "y2": 320,
                "x1_norm": 0.05,
                "y1_norm": 0.09,
                "x2_norm": 0.16,
                "y2_norm": 0.29,
            },
            "area_px": 48400,
            "area_ratio": 0.0233,
            "is_demo": False,
        }
    ]

    insp_headers = {"Authorization": f"Bearer {make_supabase_jwt('user-1', role='inspector')}"}
    other_headers = {"Authorization": f"Bearer {make_supabase_jwt('user-2', role='inspector')}"}
    viewer_headers = {"Authorization": f"Bearer {make_supabase_jwt('viewer-1', role='viewer')}"}

    # Create two inspections by different users
    i1 = client.post(
        "/api/v1/inspections",
        headers=insp_headers,
        json={
            "airport_name": "Metro Field",
            "airport_code": "KMTR",
            "runway_identifier": "09/27",
            "inspection_date": "2026-12-10",
            "runway_section": "Touchdown Zone 09",
        },
    ).json()
    i2 = client.post(
        "/api/v1/inspections",
        headers=other_headers,
        json={
            "airport_id": i1["airport_id"],
            "runway_identifier": "18/36",
            "inspection_date": "2026-12-11",
            "runway_section": "Midfield",
        },
    ).json()

    img = client.post(
        f"/api/v1/inspections/{i1['id']}/images",
        headers=insp_headers,
        json={
            "storage_path": f"user-1/{i1['id']}/frame1.jpg",
            "original_filename": "frame1.jpg",
            "content_type": "image/jpeg",
            "file_size_bytes": 512000,
            "width_px": 1920,
            "height_px": 1080,
        },
    )
    assert img.status_code == 201
    assert img.json()["signed_url_expires_at"] is not None
    img_id = img.json()["id"]

    # Run YOLO analysis (persists surface_crack + fod defects with Phase 5 severity)
    analyzed = client.post(
        f"/api/v1/inspections/{i1['id']}/images/{img_id}/analyze",
        headers=insp_headers,
    )
    assert analyzed.status_code == 200
    assert analyzed.json()["defect_count"] == 2

    # Signed URL refresh works for viewer on visible inspection
    refreshed = client.post(
        f"/api/v1/inspections/{i1['id']}/images/{img_id}/signed-urls",
        headers=viewer_headers,
    )
    assert refreshed.status_code == 200
    refreshed_body = refreshed.json()
    assert refreshed_body["original_signed_url"].startswith("https://example.supabase.co/storage/v1/object/sign/")
    assert refreshed_body["annotated_signed_url"].startswith("https://example.supabase.co/storage/v1/object/sign/")
    assert refreshed_body["expires_in"] == 3600

    # List inspections supports mine_only, limit/offset, and exposes defect_count / critical_high_count
    mine_list = client.get("/api/v1/inspections?mine_only=true", headers=insp_headers)
    assert mine_list.status_code == 200
    assert len(mine_list.json()) == 1
    assert mine_list.json()[0]["id"] == i1["id"]
    assert mine_list.json()[0]["defect_count"] == 2
    assert mine_list.json()[0]["critical_high_count"] == 1

    paged = client.get("/api/v1/inspections?limit=1&offset=1", headers=viewer_headers)
    assert paged.status_code == 200
    assert len(paged.json()) == 1
    assert paged.json()[0]["id"] == i1["id"]

    # Persistent defect history endpoint supports filtering and pagination
    all_defects = client.get("/api/v1/defects", headers=viewer_headers)
    assert all_defects.status_code == 200
    assert all_defects.json()["total"] == 2
    assert all_defects.json()["items"][0]["airport_code"] == "KMTR"

    fod_only = client.get("/api/v1/defects?defect_category=fod", headers=viewer_headers)
    assert fod_only.status_code == 200
    assert fod_only.json()["total"] == 1
    fod_id = fod_only.json()["items"][0]["id"]
    assert fod_only.json()["items"][0]["severity"] == "critical"

    single = client.get(f"/api/v1/defects/{fod_id}", headers=viewer_headers)
    assert single.status_code == 200
    assert single.json()["runway_identifier"] == "09/27"

    assert i2["runway_identifier"] == "18/36"
