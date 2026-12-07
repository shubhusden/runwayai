"""Fetch an image from a (signed) URL with host allow-listing and a size cap.

The backend passes short-lived Supabase signed URLs. Only hosts matching
``INFERENCE_ALLOWED_IMAGE_HOSTS`` are fetched, redirects are not followed,
and the body is streamed with a hard byte limit (SSRF and memory guards).
"""

from __future__ import annotations

import fnmatch
from urllib.parse import urlsplit

import httpx


class ImageFetchError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def host_allowed(host: str, patterns: list[str]) -> bool:
    host = host.lower().rstrip(".")
    return any(p == "*" or fnmatch.fnmatchcase(host, p) or host == p.removeprefix("*.") for p in patterns)


def validate_url(url: str, patterns: list[str], allow_http: bool) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ({"https", "http"} if allow_http else {"https"}):
        raise ImageFetchError("image_url must use https")
    if not parts.hostname or parts.username or parts.password:
        raise ImageFetchError("image_url has no valid host")
    if not host_allowed(parts.hostname, patterns):
        raise ImageFetchError(f"image_url host {parts.hostname!r} is not allowed", 403)


def fetch_image(
    url: str, *, patterns: list[str], allow_http: bool, max_bytes: int, timeout_s: float,
    client: httpx.Client | None = None,
) -> bytes:
    validate_url(url, patterns, allow_http)
    own = client is None
    client = client or httpx.Client(timeout=timeout_s, follow_redirects=False)
    try:
        with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                raise ImageFetchError(f"image_url returned HTTP {resp.status_code}", 422)
            declared = resp.headers.get("content-length")
            if declared and declared.isdigit() and int(declared) > max_bytes:
                raise ImageFetchError("image exceeds size limit", 413)
            buf = bytearray()
            for chunk in resp.iter_bytes():
                buf.extend(chunk)
                if len(buf) > max_bytes:
                    raise ImageFetchError("image exceeds size limit", 413)
            return bytes(buf)
    except httpx.HTTPError as exc:
        raise ImageFetchError(f"could not fetch image_url: {exc.__class__.__name__}", 502) from exc
    finally:
        if own:
            client.close()
