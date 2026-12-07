"""Draw detections onto an image (for the ``inspection-annotated`` bucket)."""

from __future__ import annotations

import cv2
import numpy as np

from .schemas import Detection

COLORS_BGR = {
    "surface_crack": (0, 200, 255),
    "pothole_deterioration": (0, 90, 255),
    "fod": (255, 80, 200),
    "standing_water": (255, 180, 0),
    "marking_deterioration": (200, 255, 255),
}


def draw_detections(image_bgr: np.ndarray, detections: list[Detection], scale: float = 1.0, demo: bool = False) -> np.ndarray:
    """``scale`` converts original-image pixels to ``image_bgr`` pixels."""
    out = image_bgr.copy()
    thick = max(2, round(max(out.shape[:2]) / 400))
    font_scale = max(0.5, max(out.shape[:2]) / 1600)
    for d in detections:
        color = COLORS_BGR.get(d.category, (255, 255, 255))
        p1 = (round(d.bbox.x1 * scale), round(d.bbox.y1 * scale))
        p2 = (round(d.bbox.x2 * scale), round(d.bbox.y2 * scale))
        cv2.rectangle(out, p1, p2, color, thick)
        label = f"DEMO {d.category}" if d.is_demo else f"{d.category} {d.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
        y = max(th + 4, p1[1])
        cv2.rectangle(out, (p1[0], y - th - 4), (p1[0] + tw + 4, y), color, -1)
        cv2.putText(out, label, (p1[0] + 2, y - 3), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (0, 0, 0), 1, cv2.LINE_AA)
    if demo:
        banner = "DEMO MODE - NOT AI DETECTIONS"
        cv2.rectangle(out, (0, 0), (out.shape[1], round(36 * font_scale + 8)), (0, 0, 180), -1)
        cv2.putText(out, banner, (8, round(28 * font_scale)), cv2.FONT_HERSHEY_SIMPLEX, font_scale * 1.1,
                    (255, 255, 255), 2, cv2.LINE_AA)
    return out


def encode_jpeg(image_bgr: np.ndarray, quality: int = 88) -> bytes:
    ok, buf = cv2.imencode(".jpg", image_bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buf.tobytes()
