"""Shared fixtures for ml tests. Images are synthetic and only test mechanics."""

from __future__ import annotations

import io

import cv2
import numpy as np
import pytest
from PIL import Image


def synthetic_runway(width: int = 800, height: int = 600) -> np.ndarray:
    """Grey 'pavement' with one long dark crack and one dark blob (BGR)."""
    rng = np.random.default_rng(0)
    img = np.full((height, width, 3), 150, np.uint8)
    img = cv2.add(img, rng.integers(0, 12, img.shape, dtype=np.uint8))
    cv2.line(img, (100, 300), (500, 330), (40, 40, 40), 4)
    cv2.circle(img, (650, 150), 40, (30, 30, 30), -1)
    return img


def encode(img_bgr: np.ndarray, fmt: str = "JPEG", exif_orientation: int | None = None) -> bytes:
    pil = Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))
    buf = io.BytesIO()
    kwargs = {}
    if exif_orientation is not None:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation
        kwargs["exif"] = exif
    pil.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


@pytest.fixture()
def runway_jpeg() -> bytes:
    return encode(synthetic_runway())
