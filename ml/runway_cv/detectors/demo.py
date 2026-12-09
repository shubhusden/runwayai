"""Explicitly labelled demo detector (no trained model).

It finds a few dark, high-contrast regions (crack / pothole / FOD stand-ins)
and, since Phase 4, bright regions (standing-water / marking stand-ins) with
plain OpenCV so the UI, the storage pipeline and the database can be exercised
end to end before a model exists. Output is always ``inference_mode="demo"``, ``is_demo=True`` and
``confidence=None``; class names start with ``demo_`` so they cannot be
mistaken for model classes. It is deterministic for a given image.
"""

from __future__ import annotations

import cv2
import numpy as np

from ..preprocessing import PreprocessedImage
from ..schemas import Detection
from .base import BaseDefectDetector


class DemoDefectDetector(BaseDefectDetector):
    mode = "demo"

    def __init__(
        self,
        max_detections: int = 5,
        min_area_ratio: float = 0.0005,
        max_area_ratio: float = 0.2,
        max_bright_detections: int = 3,
    ):
        self.max_detections = max_detections
        self.max_bright_detections = max_bright_detections
        self.min_area_ratio = min_area_ratio
        self.max_area_ratio = max_area_ratio

    @property
    def model_version(self) -> str | None:
        return "demo-heuristic-v2"

    def detect(self, image: PreprocessedImage) -> list[Detection]:
        img = image.image_bgr
        # Work on a bounded size for speed; map back afterwards.
        work_scale = min(1.0, 1024.0 / max(img.shape[:2]))
        small = cv2.resize(img, None, fx=work_scale, fy=work_scale, interpolation=cv2.INTER_AREA) if work_scale < 1 else img
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        # Dark regions relative to local surroundings (cracks, holes, debris shadows).
        mask = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 51, 15)
        # Also require absolute darkness, so the pavement around a bright marking
        # or puddle is not reported as a "dark" region.
        mask[gray > np.median(gray) - 25] = 0
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        total = float(small.shape[0] * small.shape[1])
        candidates = []
        for c in contours:
            x, y, w, h = cv2.boundingRect(c)
            ratio = (w * h) / total
            if not (self.min_area_ratio <= ratio <= self.max_area_ratio):
                continue
            candidates.append((cv2.contourArea(c), x, y, w, h))
        candidates.sort(key=lambda t: (-t[0], t[1], t[2]))

        out: list[Detection] = []
        for _, x, y, w, h in candidates[: self.max_detections]:
            elong = max(w, h) / max(1, min(w, h))
            if elong >= 4:
                category, name = "surface_crack", "demo_elongated_dark_region"
            elif (w * h) / total < 0.003:
                category, name = "fod", "demo_small_dark_blob"
            else:
                category, name = "pothole_deterioration", "demo_dark_blob"
            box = tuple(v / work_scale for v in (x, y, x + w, y + h))
            out.append(self.make_detection(image, box, category, name, None, is_demo=True))
        out.extend(self._bright_regions(image, small, work_scale))
        return out

    def _bright_regions(self, image: PreprocessedImage, small: np.ndarray, work_scale: float) -> list[Detection]:
        """Bright, low-saturation regions relative to the pavement.

        * smooth and compact      -> ``standing_water`` stand-in (specular ponding)
        * elongated, broken fill  -> ``marking_deterioration`` stand-in (worn paint)
        Intact, solid markings (high fill ratio) are not reported.
        """
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        sat, val = hsv[:, :, 1], hsv[:, :, 2]
        pavement = float(np.median(val))
        bright = ((val.astype(np.int16) > pavement + 45) & (sat < 60)).astype(np.uint8) * 255
        bright = cv2.morphologyEx(bright, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        # Join the fragments of a worn marking into one region before measuring it.
        joined = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
        contours, _ = cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
        total = float(small.shape[0] * small.shape[1])
        found = []
        for c in contours:
            x, y, w, h = cv2.boundingRect(c)
            ratio = (w * h) / total
            if not (max(self.min_area_ratio, 0.002) <= ratio <= self.max_area_ratio):
                continue
            box_mask = bright[y:y + h, x:x + w]
            fill = float(np.count_nonzero(box_mask)) / float(w * h)
            elong = max(w, h) / max(1, min(w, h))
            texture = float(gray[y:y + h, x:x + w][box_mask > 0].std()) if fill > 0 else 99.0
            if elong >= 3 and fill < 0.6:
                found.append((w * h, x, y, w, h, "marking_deterioration", "demo_fragmented_bright_marking"))
            elif elong < 3 and fill >= 0.5 and texture < 12:
                found.append((w * h, x, y, w, h, "standing_water", "demo_bright_smooth_region"))
        found.sort(key=lambda t: (-t[0], t[1], t[2]))
        return [
            self.make_detection(
                image, tuple(v / work_scale for v in (x, y, x + w, y + h)), cat, name, None, is_demo=True
            )
            for _, x, y, w, h, cat, name in found[: self.max_bright_detections]
        ]
