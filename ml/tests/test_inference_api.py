from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from inference.app import create_app
from inference.fetch import ImageFetchError, fetch_image, host_allowed
from inference.settings import ServiceSettings
from runway_cv.detectors import DemoDefectDetector

KEY = "test-key"


def make_client(**overrides) -> TestClient:
    svc = ServiceSettings(api_key=KEY, **overrides)
    return TestClient(create_app(service_settings=svc, detector=DemoDefectDetector()))


def test_health_is_public_and_reports_demo():
    with make_client() as c:
        body = c.get("/health").json()
    assert body["inference_mode"] == "demo" and body["demo"] is True


def test_detect_requires_api_key(runway_jpeg):
    with make_client() as c:
        r = c.post("/v1/detect/upload", files={"file": ("a.jpg", runway_jpeg, "image/jpeg")})
        assert r.status_code == 401
        r = c.post("/v1/detect/upload", files={"file": ("a.jpg", runway_jpeg, "image/jpeg")},
                   headers={"X-API-Key": "wrong"})
        assert r.status_code == 401


def test_no_key_configured_refuses_unless_dev_flag(runway_jpeg):
    files = {"file": ("a.jpg", runway_jpeg, "image/jpeg")}
    app = create_app(service_settings=ServiceSettings(api_key=None), detector=DemoDefectDetector())
    with TestClient(app) as c:
        assert c.post("/v1/detect/upload", files=files).status_code == 503
    app = create_app(service_settings=ServiceSettings(api_key=None, allow_unauthenticated=True),
                     detector=DemoDefectDetector())
    with TestClient(app) as c:
        assert c.post("/v1/detect/upload", files=files).status_code == 200


def test_upload_detect_returns_labelled_demo_result(runway_jpeg):
    with make_client() as c:
        r = c.post("/v1/detect/upload", files={"file": ("a.jpg", runway_jpeg, "image/jpeg")},
                   data={"return_annotated": "true"}, headers={"Authorization": f"Bearer {KEY}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["inference_mode"] == "demo" and body["demo_notice"]
    assert body["image"]["width_px"] == 800
    assert body["annotated_image_jpeg_base64"]
    assert all(d["is_demo"] and d["confidence"] is None for d in body["detections"])


def test_upload_rejects_non_image_and_oversize():
    with make_client(max_image_bytes=1000) as c:
        h = {"X-API-Key": KEY}
        assert c.post("/v1/detect/upload", files={"file": ("a.txt", b"hello", "text/plain")}, headers=h).status_code == 422
        assert c.post("/v1/detect/upload", files={"file": ("a.jpg", b"\xff\xd8\xff" + b"0" * 2000, "image/jpeg")},
                      headers=h).status_code == 413


def test_url_detect_blocks_disallowed_hosts():
    with make_client() as c:
        h = {"X-API-Key": KEY}
        r = c.post("/v1/detect", json={"image_url": "https://169.254.169.254/latest/meta-data"}, headers=h)
        assert r.status_code == 403
        r = c.post("/v1/detect", json={"image_url": "http://abc.supabase.co/x.jpg"}, headers=h)
        assert r.status_code == 400


def test_host_allow_list():
    pats = ["*.supabase.co"]
    assert host_allowed("abc.supabase.co", pats)
    assert host_allowed("supabase.co", pats)
    assert not host_allowed("supabase.co.evil.com", pats)
    assert not host_allowed("evilsupabase.co", pats)


def test_fetch_image_streams_with_limit(runway_jpeg):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/big":
            return httpx.Response(200, content=b"x" * 5000)
        if request.url.path == "/redirect":
            return httpx.Response(302, headers={"location": "https://169.254.169.254/"})
        return httpx.Response(200, content=runway_jpeg)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    kw = dict(patterns=["*.supabase.co"], allow_http=False, max_bytes=len(runway_jpeg), timeout_s=5, client=client)
    assert fetch_image("https://p.supabase.co/ok.jpg", **kw) == runway_jpeg
    with pytest.raises(ImageFetchError) as e:
        fetch_image("https://p.supabase.co/big", **{**kw, "max_bytes": 1000})
    assert e.value.status_code == 413
    with pytest.raises(ImageFetchError) as e:
        fetch_image("https://p.supabase.co/redirect", **kw)
    assert e.value.status_code == 422
