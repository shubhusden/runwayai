from __future__ import annotations

import numpy as np
import pytest

from runway_cv.preprocessing import (
    ImageValidationError,
    PreprocessConfig,
    letterbox,
    preprocess_image,
    sniff_format,
)
from tests.conftest import encode, synthetic_runway


def test_sniff_formats():
    img = synthetic_runway(100, 80)
    assert sniff_format(encode(img, "JPEG")) == "jpeg"
    assert sniff_format(encode(img, "PNG")) == "png"
    assert sniff_format(encode(img, "WEBP")) == "webp"
    assert sniff_format(b"GIF89a....") is None


def test_rejects_non_images_and_corrupt_data():
    with pytest.raises(ImageValidationError):
        preprocess_image(b"")
    with pytest.raises(ImageValidationError, match="Unsupported"):
        preprocess_image(b"%PDF-1.7 not an image")
    with pytest.raises(ImageValidationError, match="decoded"):
        preprocess_image(b"\xff\xd8\xff" + b"\x00" * 200)


def test_rejects_tiny_images():
    with pytest.raises(ImageValidationError, match="too small"):
        preprocess_image(encode(synthetic_runway(40, 40), "PNG"))


def test_exif_orientation_is_applied():
    data = encode(synthetic_runway(800, 600), exif_orientation=6)  # rotate 90 CW
    pre = preprocess_image(data)
    assert pre.exif_orientation_applied
    assert (pre.width, pre.height) == (600, 800)
    assert (pre.original_width, pre.original_height) == (600, 800)


def test_downscale_keeps_aspect_and_records_scale():
    pre = preprocess_image(encode(synthetic_runway(2000, 1000), "PNG"), PreprocessConfig(max_side_px=1000))
    assert (pre.width, pre.height) == (1000, 500)
    assert pre.scale == pytest.approx(0.5)
    assert (pre.original_width, pre.original_height) == (2000, 1000)


def test_clahe_changes_pixels_but_not_shape(runway_jpeg):
    raw = preprocess_image(runway_jpeg)
    eq = preprocess_image(runway_jpeg, PreprocessConfig(apply_clahe=True))
    assert raw.image_bgr.shape == eq.image_bgr.shape
    assert "clahe_luminance" in eq.steps
    assert not np.array_equal(raw.image_bgr, eq.image_bgr)


def test_letterbox_geometry():
    img = synthetic_runway(800, 400)
    out, ratio, (px, py) = letterbox(img, 640)
    assert out.shape == (640, 640, 3)
    assert ratio == pytest.approx(0.8)
    assert (px, py) == (0, 160)
