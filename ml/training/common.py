"""Helpers shared by train / evaluate / export (pure Python, unit-tested)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

ML_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ML_DIR / "datasets" / "processed" / "data.yaml"
DEFAULT_MODELS_DIR = ML_DIR / "models"
DEFAULT_RUNS_DIR = ML_DIR / "runs"

# Augmentation presets passed straight to Ultralytics ``model.train``.
# "runway": photos are taken from a vehicle or by hand, so the horizon is always
# roughly horizontal: no vertical flips, small rotations, mild shear; strong
# brightness jitter for sun angle / overcast / wet pavement; mosaic for small
# FOD context and closed for the last epochs to learn real image statistics.
# Colour hue is kept tight: marking paint and water reflections are identified
# partly by colour.
AUGMENT_PRESETS: dict[str, dict] = {
    "ultralytics": {},
    "runway": {
        "fliplr": 0.5,
        "flipud": 0.0,
        "degrees": 5.0,
        "shear": 2.0,
        "perspective": 0.0005,
        "scale": 0.5,
        "translate": 0.1,
        "hsv_h": 0.01,
        "hsv_s": 0.5,
        "hsv_v": 0.5,
        "mosaic": 1.0,
        "close_mosaic": 10,
        "mixup": 0.0,
    },
}

# RTX 3050 6 GB presets (batch size that fits with AMP at each image size).
GPU_6GB_BATCH = {640: 16, 960: 8, 1280: 4}


def load_data_yaml(path: Path) -> dict:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    names = data.get("names")
    if isinstance(names, list):
        names = dict(enumerate(names))
    if not names:
        raise ValueError(f"{path} has no class names")
    data["names"] = {int(k): str(v) for k, v in names.items()}
    return data


def load_manifest(data_yaml: Path) -> dict | None:
    p = Path(data_yaml).parent / "dataset_manifest.json"
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def check_dataset_ready(data_yaml: Path) -> list[str]:
    """Return problems that would make training meaningless (empty list = ok)."""
    problems: list[str] = []
    if not Path(data_yaml).is_file():
        return [f"{data_yaml} not found. Run ml/datasets/prepare_dataset.py first."]
    data = load_data_yaml(data_yaml)
    root = Path(data.get("path") or Path(data_yaml).parent)
    if not root.is_absolute():
        root = (Path(data_yaml).parent / root).resolve()
    for split in ("train", "val"):
        d = root / data.get(split, f"images/{split}")
        n = sum(1 for f in d.glob("*") if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}) if d.is_dir() else 0
        if n == 0:
            problems.append(f"No {split} images in {d}")
    return problems


def default_batch(imgsz: int, device: str) -> int:
    if device == "cpu":
        return 4
    return GPU_6GB_BATCH.get(imgsz, 8 if imgsz <= 960 else 2)


def make_model_version(base_model: str, imgsz: int, when: datetime | None = None) -> str:
    when = when or datetime.now(timezone.utc)
    stem = re.sub(r"[^a-z0-9]+", "", Path(base_model).stem.lower())
    return f"runway-{stem}-{imgsz}-{when:%Y%m%d-%H%M}"


def write_model_metadata(weights: Path, meta: dict) -> Path:
    """Sidecar read by the inference service (``<weights>.json``)."""
    sidecar = weights.with_suffix(weights.suffix + ".json")
    sidecar.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    return sidecar


def f1(p: float, r: float) -> float:
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)
