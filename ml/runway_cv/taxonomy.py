"""Defect taxonomy shared by training, inference and the database.

The category keys MUST match the ``defects.defect_category`` CHECK constraint in
``supabase/migrations/0001_initial_schema.sql``.

YOLO class ids are assigned by the order of ``TRAINING_CLASSES``. The dataset
YAML written by ``ml/datasets/prepare_dataset.py`` uses this order, so a model
trained with it maps back to categories without any extra configuration.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class DefectCategory:
    key: str
    display_name: str
    phase: int  # PRD phase in which the category becomes a training target


CATEGORIES: dict[str, DefectCategory] = {
    c.key: c
    for c in (
        DefectCategory("surface_crack", "Surface Cracks", 3),
        DefectCategory("pothole_deterioration", "Potholes & Surface Deterioration", 3),
        DefectCategory("fod", "Foreign Object Debris (FOD)", 3),
        DefectCategory("standing_water", "Standing Water", 4),
        DefectCategory("marking_deterioration", "Runway Marking Deterioration", 4),
    )
}

# Training targets, in YOLO class-id order. Phase 4 appended standing_water (3)
# and marking_deterioration (4) at the END so Phase 3 class ids never shift: a
# 3-class Phase 3 model still loads and maps correctly.
TRAINING_CLASSES: tuple[str, ...] = (
    "surface_crack",
    "pothole_deterioration",
    "fod",
    "standing_water",
    "marking_deterioration",
)

# Common label names found in public datasets (RDD2022, crack/pothole sets,
# FOD-A, Roboflow exports) mapped to our keys. Matching is case-insensitive and
# ignores spaces, dashes and underscores.
_ALIASES: dict[str, str] = {
    # cracks
    "crack": "surface_crack",
    "cracks": "surface_crack",
    "surfacecrack": "surface_crack",
    "longitudinalcrack": "surface_crack",
    "transversecrack": "surface_crack",
    "alligatorcrack": "surface_crack",
    "d00": "surface_crack",
    "d10": "surface_crack",
    "d20": "surface_crack",
    # potholes / deterioration
    "pothole": "pothole_deterioration",
    "potholes": "pothole_deterioration",
    "potholedeterioration": "pothole_deterioration",
    "spalling": "pothole_deterioration",
    "ravelling": "pothole_deterioration",
    "raveling": "pothole_deterioration",
    "d40": "pothole_deterioration",
    # FOD
    "fod": "fod",
    "debris": "fod",
    "foreignobjectdebris": "fod",
    # standing water (Phase 4)
    "standingwater": "standing_water",
    "puddle": "standing_water",
    "puddles": "standing_water",
    "water": "standing_water",
    "ponding": "standing_water",
    "waterponding": "standing_water",
    "wetpatch": "standing_water",
    # marking deterioration (Phase 4)
    "markingdeterioration": "marking_deterioration",
    "fadedmarking": "marking_deterioration",
    "fadedmarkings": "marking_deterioration",
    "wornmarking": "marking_deterioration",
    "peeledmarking": "marking_deterioration",
    "rubberdeposit": "marking_deterioration",
    "rubbercontamination": "marking_deterioration",
    "d43": "marking_deterioration",  # RDD: white line blur
    "d44": "marking_deterioration",  # RDD: cross walk blur
}


def _norm(name: str) -> str:
    return re.sub(r"[\s_\-]+", "", name.strip().lower())


def resolve_category(class_name: str) -> str | None:
    """Map a model/dataset class name to a RunwayAI category key, or None."""
    n = _norm(class_name)
    for key in CATEGORIES:
        if _norm(key) == n:
            return key
    return _ALIASES.get(n)
