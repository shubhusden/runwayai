"""Tests for inspection CRUD, RBAC enforcement, and Supabase image registration."""

from __future__ import annotations

from fastapi.testclient import TestClient

from support import InMemorySupabaseGateway, make_supabase_jwt


def test_create_update_and_delete_inspection_lifecycle(
    client: TestClient, fake_gateway: InMemorySupabaseGateway
) -> None:
    token = make_supabase_jwt("user-1", role="inspector")
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = client.post(
        "/api/v1/inspections",
        headers=headers,
        json={
            "airport_name": "Metro Aviation Field",
            "airport_code": "KMAF",
            "runway_identifier": "09L/27R",
            "inspection_date": "2026-12-07",
            "runway_section": "Touchdown Zone A",
            "notes": "Morning sweep prior to commercial departures",
        },
    )
    assert create_resp.status_code == 201
    insp = create_resp.json()
    insp_id = insp["id"]
    assert insp["airport_name"] == "Metro Aviation Field"
    assert insp["runway_identifier"] == "09L/27R"
    assert insp["status"] == "draft"

    # Register uploaded image from direct browser-to-Supabase Storage upload
    img_resp = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        headers=headers,
        json={
            "storage_path": f"user-1/{insp_id}/surface_01.jpg",
            "original_filename": "surface_01.jpg",
            "content_type": "image/jpeg",
            "file_size_bytes": 1024000,
            "width_px": 1920,
            "height_px": 1080,
        },
    )
    assert img_resp.status_code == 201
    img_data = img_resp.json()
    assert img_data["original_signed_url"].startswith("https://example.supabase.co/storage/v1/object/sign/")

    # Inspection status transitions from draft -> uploaded
    detail_resp = client.get(f"/api/v1/inspections/{insp_id}", headers=headers)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["status"] == "uploaded"
    assert len(detail_resp.json()["images"]) == 1

    # Update metadata
    patch_resp = client.patch(
        f"/api/v1/inspections/{insp_id}",
        headers=headers,
        json={"runway_section": "Midfield", "notes": "Updated section"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["runway_section"] == "Midfield"

    # Non-owner inspector cannot modify or delete
    other_headers = {"Authorization": f"Bearer {make_supabase_jwt('user-2', role='inspector')}"}
    assert client.patch(
        f"/api/v1/inspections/{insp_id}",
        headers=other_headers,
        json={"runway_section": "Unauthorized"},
    ).status_code == 403
    assert client.delete(f"/api/v1/inspections/{insp_id}", headers=other_headers).status_code == 403

    # Owner can delete and storage object cleanup is invoked
    del_resp = client.delete(f"/api/v1/inspections/{insp_id}", headers=headers)
    assert del_resp.status_code == 204
    assert ("inspection-originals", f"user-1/{insp_id}/surface_01.jpg") in fake_gateway.deleted_objects


def test_viewer_cannot_create_inspection(client: TestClient) -> None:
    viewer_headers = {"Authorization": f"Bearer {make_supabase_jwt('viewer-1', role='viewer')}"}
    resp = client.post(
        "/api/v1/inspections",
        headers=viewer_headers,
        json={
            "airport_name": "Metro Aviation Field",
            "runway_identifier": "09L/27R",
            "inspection_date": "2026-12-07",
            "runway_section": "Threshold",
        },
    )
    assert resp.status_code == 403


def test_image_registration_rejects_bad_type_oversize_and_cross_user_path(client: TestClient) -> None:
    token = make_supabase_jwt("user-1", role="inspector")
    headers = {"Authorization": f"Bearer {token}"}
    insp_id = client.post(
        "/api/v1/inspections",
        headers=headers,
        json={
            "airport_name": "Validation Airfield",
            "runway_identifier": "18/36",
            "inspection_date": "2026-12-07",
            "runway_section": "Centerline",
        },
    ).json()["id"]

    # Unsupported extension
    bad_ext = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        headers=headers,
        json={
            "storage_path": f"user-1/{insp_id}/script.exe",
            "original_filename": "script.exe",
            "content_type": "application/octet-stream",
            "file_size_bytes": 1000,
        },
    )
    assert bad_ext.status_code == 422

    # Oversize (>10MB in test_settings)
    oversize = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        headers=headers,
        json={
            "storage_path": f"user-1/{insp_id}/huge.png",
            "original_filename": "huge.png",
            "content_type": "image/png",
            "file_size_bytes": 20 * 1024 * 1024,
        },
    )
    assert oversize.status_code == 422

    # Cross-user path prefix hijacking
    bad_path = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        headers=headers,
        json={
            "storage_path": f"user-2/{insp_id}/stolen.jpg",
            "original_filename": "stolen.jpg",
            "content_type": "image/jpeg",
            "file_size_bytes": 5000,
        },
    )
    assert bad_path.status_code == 403
