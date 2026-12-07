"""Supabase JWT authentication and profile management tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from support import make_supabase_jwt


def test_me_requires_authentication(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_me_rejects_tampered_jwt(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert resp.status_code == 401


def test_me_returns_profile_and_allows_name_update(client: TestClient) -> None:
    token = make_supabase_jwt("user-1", role="inspector", full_name="Test Inspector")
    headers = {"Authorization": f"Bearer {token}"}

    me_resp = client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "inspector@runwayai.test"
    assert me_resp.json()["role"] == "inspector"

    patch_resp = client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"full_name": "Captain Runway"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["full_name"] == "Captain Runway"
