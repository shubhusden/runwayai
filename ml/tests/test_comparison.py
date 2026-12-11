"""Unit tests for Phase 8 OpenCV alignment & uncertainty evaluation."""

from __future__ import annotations

import cv2
import numpy as np

from runway_cv.comparison import compare_images
from tests.conftest import encode


def _textured_pavement(seed: int = 42, width: int = 640, height: int = 480) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = rng.integers(90, 175, (height, width, 3), dtype=np.uint8)
    # Add distinctive painted runway markings & high-contrast patches for reliable keypoints.
    cv2.rectangle(img, (120, 80), (220, 140), (235, 235, 235), -1)
    cv2.rectangle(img, (380, 250), (500, 310), (235, 235, 235), -1)
    cv2.line(img, (80, 360), (560, 390), (30, 30, 30), 6)
    cv2.circle(img, (310, 160), 28, (25, 25, 25), -1)
    return img


def test_aligned_images_and_box_projection() -> None:
    base = _textured_pavement(seed=7)
    # Apply a slight translation + rotation to simulate a follow-up capture.
    M = cv2.getRotationMatrix2D((320, 240), 4.0, 1.0)
    M[0, 2] += 18.0
    M[1, 2] -= 10.0
    curr = cv2.warpAffine(base, M, (640, 480), borderMode=cv2.BORDER_REFLECT)

    res = compare_images(
        encode(base),
        encode(curr),
        baseline_boxes=[
            {"defect_id": "d1", "x1_norm": 0.45, "y1_norm": 0.28, "x2_norm": 0.54, "y2_norm": 0.39}
        ],
    )
    assert res["alignment_status"] == "aligned"
    assert res["inlier_count"] >= 12
    assert res["inlier_ratio"] >= 0.35
    assert len(res["projected_boxes"]) == 1
    proj = res["projected_boxes"][0]
    assert proj["defect_id"] == "d1"
    assert 0.0 <= proj["x1_norm"] < proj["x2_norm"] <= 1.0


def test_unrelated_images_report_unreliable_uncertainty() -> None:
    rng1 = np.random.default_rng(1)
    rng2 = np.random.default_rng(2)
    img1 = rng1.integers(100, 120, (320, 320, 3), dtype=np.uint8)
    img2 = rng2.integers(200, 220, (320, 320, 3), dtype=np.uint8)

    res = compare_images(
        encode(img1),
        encode(img2),
        baseline_boxes=[
            {"defect_id": "d1", "x1_norm": 0.2, "y1_norm": 0.2, "x2_norm": 0.4, "y2_norm": 0.4}
        ],
    )
    assert res["alignment_status"] == "unreliable"
    assert res["projected_boxes"] == []
    assert res["warnings"]
    assert "uncertainty" in res["uncertainty_notice"].lower()
