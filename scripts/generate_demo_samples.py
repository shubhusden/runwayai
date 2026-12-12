"""Generate deterministic synthetic runway inspection images for live demos.

Creates three 1280x720 JPEGs under ``demo_samples/`` so presenters can
demonstrate upload, detection, severity assessment, historical alignment/comparison
(baseline vs. slightly shifted/progressed follow-up), and PDF report export
without needing external imagery.

NOTE: These are synthetic test fixtures, not real airfield photography.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np


def _pavement_base(rng: np.random.Generator, width: int = 1280, height: int = 720) -> np.ndarray:
    base = np.full((height, width, 3), (84, 86, 90), dtype=np.int16)
    noise = rng.integers(-16, 17, size=(height, width, 1), dtype=np.int16)
    img = np.clip(base + noise, 0, 255).astype(np.uint8)
    # Subtle runway centerline & edge stripe markings
    cv2.rectangle(img, (608, 40), (672, 260), (218, 218, 210), -1)
    cv2.rectangle(img, (608, 360), (672, 620), (218, 218, 210), -1)
    # Aggregate texture speckles for rich ORB/AKAZE keypoints
    for _ in range(900):
        x = int(rng.integers(0, width))
        y = int(rng.integers(0, height))
        r = int(rng.integers(1, 3))
        shade = int(rng.integers(45, 135))
        cv2.circle(img, (x, y), r, (shade, shade, shade), -1)
    return img


def _draw_defects(img: np.ndarray, *, progressed: bool = False) -> np.ndarray:
    out = img.copy()

    # 1. Surface crack (longer & thicker in follow-up)
    crack_pts = np.array(
        [[210, 190], [290, 225], [375, 215], [460, 265], [530, 310]]
        + ([[595, 345]] if progressed else []),
        dtype=np.int32,
    )
    cv2.polylines(out, [crack_pts], False, (24, 24, 26), 5 if progressed else 3)

    # 2. Pothole / spalling (larger in follow-up)
    axes = (44, 30) if progressed else (30, 20)
    cv2.ellipse(out, (890, 420), axes, 14, 0, 360, (34, 32, 30), -1)
    cv2.ellipse(out, (890, 420), (axes[0] + 6, axes[1] + 5), 14, 0, 360, (55, 53, 50), 2)

    # 3. FOD (metallic bolt + rubber fragment)
    cv2.rectangle(out, (440, 520), (470, 536), (195, 205, 215), -1)
    cv2.circle(out, (444, 528), 8, (170, 180, 190), -1)

    # 4. Standing water sheen
    overlay = out.copy()
    cv2.ellipse(overlay, (980, 205), (95, 48), -8, 0, 360, (118, 128, 140), -1)
    out = cv2.addWeighted(overlay, 0.45, out, 0.55, 0)

    # 5. Marking deterioration (scuffed patches over centerline)
    cv2.rectangle(out, (612, 410), (668, 495), (78, 80, 84), -1)
    return out


def generate_samples(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20260410)
    base = _pavement_base(rng)

    baseline = _draw_defects(base, progressed=False)
    baseline_path = out_dir / "runway_09L_tdz_baseline.jpg"
    cv2.imwrite(str(baseline_path), baseline, [cv2.IMWRITE_JPEG_QUALITY, 94])

    # Follow-up image: progressed defects + mild camera shift/rotation + illumination shift
    followup_raw = _draw_defects(base, progressed=True)
    h, w = followup_raw.shape[:2]
    mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 1.6, 1.02)
    mat[0, 2] += 18.0
    mat[1, 2] -= 10.0
    followup = cv2.warpAffine(followup_raw, mat, (w, h), borderMode=cv2.BORDER_REFLECT_101)
    followup = np.clip(followup.astype(np.int16) + 10, 0, 255).astype(np.uint8)
    followup_path = out_dir / "runway_09L_tdz_followup.jpg"
    cv2.imwrite(str(followup_path), followup, [cv2.IMWRITE_JPEG_QUALITY, 94])

    # Apron FOD sample
    rng2 = np.random.default_rng(9911)
    apron = np.clip(_pavement_base(rng2).astype(np.int16) + 32, 0, 255).astype(np.uint8)
    cv2.rectangle(apron, (500, 310), (542, 330), (225, 165, 55), -1)
    cv2.circle(apron, (740, 480), 22, (35, 35, 38), -1)
    apron_path = out_dir / "runway_27R_apron_fod.jpg"
    cv2.imwrite(str(apron_path), apron, [cv2.IMWRITE_JPEG_QUALITY, 94])

    return [baseline_path, followup_path, apron_path]


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic RunwayAI demo images.")
    parser.add_argument("--out", default="demo_samples", help="Output directory (default: demo_samples)")
    args = parser.parse_args()
    paths = generate_samples(Path(args.out))
    for p in paths:
        print(f"Generated {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
