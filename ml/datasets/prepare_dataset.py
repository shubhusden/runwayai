"""Dataset validation, class normalization, and train/val/test splitting for RunwayAI.

Usage:
    python ml/datasets/prepare_dataset.py --raw-dir ml/datasets/raw --out-dir ml/datasets/processed

Raw layouts (both may be used at once):

* flat:        raw/images/*.jpg + raw/labels/*.txt
* per source:  raw/<source>/images/*.jpg + raw/<source>/labels/*.txt
  (for example raw/rdd2022/..., raw/fod_a/..., raw/field_2026/...)

Output file names are made unique: per-source samples are prefixed with the
source name, and any remaining clash gets a short hash of the original path.
Images that share a stem inside one source (``a.jpg`` and ``a.png``) would share
the label ``a.txt``; only the first is kept and the rest are reported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import shutil
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml
from PIL import Image, UnidentifiedImageError

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # ml/ on path when run as a script

from runway_cv.taxonomy import TRAINING_CLASSES  # noqa: E402

# Class ids follow the shared taxonomy (Phase 4: 5 classes, Phase 3 ids unchanged).
CANONICAL_CLASSES: Dict[int, str] = dict(enumerate(TRAINING_CLASSES))


@dataclass
class ValidationIssue:
    file_path: str
    reason: str


@dataclass
class ValidatedSample:
    image_path: Path
    label_path: Path
    width: int
    height: int
    boxes: List[Tuple[int, float, float, float, float]] = field(default_factory=list)
    source: str = ""
    dest_stem: str = ""

    def __post_init__(self) -> None:
        if not self.dest_stem:
            self.dest_stem = self.image_path.stem


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_") or "source"


def discover_sources(raw_dir: Path) -> List[Tuple[str, Path]]:
    """Return (source_name, folder) pairs; '' is the flat raw/images layout."""
    sources: List[Tuple[str, Path]] = []
    if (raw_dir / "images").is_dir():
        sources.append(("", raw_dir))
    for sub in sorted(p for p in raw_dir.iterdir() if p.is_dir()) if raw_dir.is_dir() else []:
        if sub.name in {"images", "labels"}:
            continue
        if (sub / "images").is_dir():
            sources.append((_safe_name(sub.name), sub))
    return sources


def assign_unique_stems(samples: List["ValidatedSample"]) -> None:
    """Give every sample an output stem that no other sample uses."""
    used: set[str] = set()
    for s in samples:
        base = f"{s.source}__{s.image_path.stem}" if s.source else s.image_path.stem
        stem = base
        if stem.lower() in used:
            digest = hashlib.sha1(str(s.image_path).encode("utf-8")).hexdigest()[:8]
            stem = f"{base}_{digest}"
        used.add(stem.lower())
        s.dest_stem = stem


def validate_image_file(image_path: Path) -> Tuple[int, int]:
    """Verify an image file decodes cleanly and return (width, height)."""
    try:
        with Image.open(image_path) as img:
            img.verify()
        with Image.open(image_path) as img:
            width, height = img.size
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError(f"Unreadable or corrupt image: {exc}") from exc

    if width <= 0 or height <= 0:
        raise ValueError(f"Invalid image dimensions: {width}x{height}")
    return width, height


def parse_yolo_label_file(
    label_path: Path,
    class_map: Optional[Dict[str, int]] = None,
    valid_class_ids: Optional[set[int]] = None,
) -> Tuple[List[Tuple[int, float, float, float, float]], List[str]]:
    """Parse and validate YOLO normalized bounding boxes (`cls cx cy w h`)."""
    allowed = valid_class_ids if valid_class_ids is not None else set(CANONICAL_CLASSES.keys())
    boxes: List[Tuple[int, float, float, float, float]] = []
    warnings: List[str] = []

    raw_text = label_path.read_text(encoding="utf-8").strip()
    if not raw_text:
        # Empty label files are valid background/negative samples in YOLO.
        return boxes, warnings

    for line_no, raw_line in enumerate(raw_text.splitlines(), start=1):
        parts = raw_line.strip().split()
        if not parts:
            continue
        if len(parts) != 5:
            warnings.append(f"Line {line_no}: expected 5 fields, got {len(parts)}")
            continue

        raw_cls, cx_s, cy_s, w_s, h_s = parts
        if class_map and raw_cls in class_map:
            cls_id = int(class_map[raw_cls])
        else:
            try:
                cls_id = int(raw_cls)
            except ValueError:
                warnings.append(f"Line {line_no}: unmapped class '{raw_cls}'")
                continue

        if cls_id not in allowed:
            warnings.append(f"Line {line_no}: class id {cls_id} not in canonical taxonomy")
            continue

        try:
            cx, cy, w, h = float(cx_s), float(cy_s), float(w_s), float(h_s)
        except ValueError:
            warnings.append(f"Line {line_no}: non-numeric bbox coordinate")
            continue

        if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0):
            warnings.append(f"Line {line_no}: out-of-range normalized box ({cx}, {cy}, {w}, {h})")
            continue

        boxes.append((cls_id, cx, cy, w, h))

    return boxes, warnings


def _collect_source(
    source: str,
    folder: Path,
    class_map: Optional[Dict[str, int]],
    allow_empty_labels: bool,
    samples: List[ValidatedSample],
    issues: List[ValidationIssue],
) -> None:
    images_dir = folder / "images"
    labels_dir = folder / "labels"
    image_files = sorted(
        p for p in images_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    seen_stems: Dict[str, Path] = {}
    for img_path in image_files:
        key = img_path.stem.lower()
        if key in seen_stems:
            issues.append(ValidationIssue(
                str(img_path),
                f"Skipped: shares label {img_path.stem}.txt with {seen_stems[key].name} (rename one of them)",
            ))
            continue
        seen_stems[key] = img_path

        label_path = labels_dir / f"{img_path.stem}.txt"
        if not label_path.exists():
            issues.append(ValidationIssue(str(img_path), "Missing matching YOLO label file"))
            continue

        try:
            width, height = validate_image_file(img_path)
        except ValueError as exc:
            issues.append(ValidationIssue(str(img_path), str(exc)))
            continue

        boxes, warnings = parse_yolo_label_file(label_path, class_map=class_map)
        for warning in warnings:
            issues.append(ValidationIssue(str(label_path), warning))

        if not boxes and not allow_empty_labels:
            issues.append(ValidationIssue(str(label_path), "No valid bounding boxes found"))
            continue

        samples.append(
            ValidatedSample(
                image_path=img_path,
                label_path=label_path,
                width=width,
                height=height,
                boxes=boxes,
                source=source,
            )
        )


def collect_and_validate(
    raw_dir: Path,
    class_map: Optional[Dict[str, int]] = None,
    allow_empty_labels: bool = True,
) -> Tuple[List[ValidatedSample], List[ValidationIssue]]:
    """Scan raw_dir (flat and per-source layouts) and return valid samples + issues."""
    sources = discover_sources(raw_dir)
    if not sources:
        raise FileNotFoundError(
            f"No images found: expected {raw_dir / 'images'} or {raw_dir}/<source>/images"
        )

    samples: List[ValidatedSample] = []
    issues: List[ValidationIssue] = []
    for source, folder in sources:
        _collect_source(source, folder, class_map, allow_empty_labels, samples, issues)
    assign_unique_stems(samples)
    return samples, issues


def split_samples(
    samples: List[ValidatedSample],
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> Dict[str, List[ValidatedSample]]:
    """Deterministically split validated samples into train, val, and test sets."""
    total_ratio = train_ratio + val_ratio + test_ratio
    if abs(total_ratio - 1.0) > 1e-6:
        raise ValueError(f"Split ratios must sum to 1.0 (got {total_ratio:.4f})")

    shuffled = list(samples)
    rng = random.Random(seed)
    rng.shuffle(shuffled)

    n = len(shuffled)
    n_train = int(round(n * train_ratio))
    n_val = int(round(n * val_ratio))
    if n >= 3:
        n_train = max(1, min(n_train, n - 2))
        n_val = max(1, min(n_val, n - n_train - 1))

    return {
        "train": shuffled[:n_train],
        "val": shuffled[n_train : n_train + n_val],
        "test": shuffled[n_train + n_val :],
    }


def write_processed_dataset(
    splits: Dict[str, List[ValidatedSample]],
    out_dir: Path,
    issues: List[ValidationIssue],
    seed: int,
) -> Path:
    """Materialize split images/labels, processed data.yaml, and dataset_manifest.json."""
    out_dir.mkdir(parents=True, exist_ok=True)

    split_summary: Dict[str, dict] = {}
    overall_class_counts: Counter[str] = Counter()
    source_counts: Dict[str, Counter[str]] = {}

    for split_name, items in splits.items():
        img_out_dir = out_dir / "images" / split_name
        lbl_out_dir = out_dir / "labels" / split_name
        img_out_dir.mkdir(parents=True, exist_ok=True)
        lbl_out_dir.mkdir(parents=True, exist_ok=True)

        class_counts: Counter[str] = Counter()
        background_images = 0

        for sample in items:
            # Unique stem (see assign_unique_stems): same-named files from
            # different sources can no longer overwrite each other.
            dest_img = img_out_dir / f"{sample.dest_stem}{sample.image_path.suffix.lower()}"
            dest_lbl = lbl_out_dir / f"{sample.dest_stem}.txt"
            if dest_img.exists() or dest_lbl.exists():
                raise FileExistsError(
                    f"{dest_img.name} already exists in {out_dir}; use an empty --out-dir"
                )
            shutil.copy2(sample.image_path, dest_img)
            src_counts = source_counts.setdefault(sample.source or "(flat)", Counter())
            src_counts["images"] += 1

            lines = [
                f"{cls_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}"
                for cls_id, cx, cy, w, h in sample.boxes
            ]
            dest_lbl.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

            if not sample.boxes:
                background_images += 1
            for cls_id, *_ in sample.boxes:
                cls_name = CANONICAL_CLASSES[cls_id]
                class_counts[cls_name] += 1
                overall_class_counts[cls_name] += 1
                src_counts[cls_name] += 1

        split_summary[split_name] = {
            "images": len(items),
            "background_images": background_images,
            "annotations": sum(class_counts.values()),
            "class_counts": dict(class_counts),
        }

    yaml_payload = {
        "path": str(out_dir.resolve()),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "nc": len(CANONICAL_CLASSES),
        "names": CANONICAL_CLASSES,
    }
    (out_dir / "data.yaml").write_text(yaml.safe_dump(yaml_payload, sort_keys=False), encoding="utf-8")

    manifest_path = out_dir / "dataset_manifest.json"
    manifest = {
        "schema_version": "1.0",
        "seed": seed,
        "classes": CANONICAL_CLASSES,
        "total_images": sum(len(v) for v in splits.values()),
        "total_annotations": sum(overall_class_counts.values()),
        "overall_class_counts": dict(overall_class_counts),
        "classes_without_annotations": [n for n in CANONICAL_CLASSES.values() if not overall_class_counts[n]],
        "sources": {k: dict(v) for k, v in sorted(source_counts.items())},
        "splits": split_summary,
        "validation_issue_count": len(issues),
        "validation_issues": [{"file": i.file_path, "reason": i.reason} for i in issues[:100]],
    }
    manifest_text = json.dumps(manifest, indent=2)
    manifest["manifest_sha256"] = hashlib.sha256(manifest_text.encode("utf-8")).hexdigest()
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and split RunwayAI YOLO dataset.")
    parser.add_argument("--raw-dir", type=Path, default=Path("ml/datasets/raw"))
    parser.add_argument("--out-dir", type=Path, default=Path("ml/datasets/processed"))
    parser.add_argument("--class-map", type=Path, default=None)
    parser.add_argument("--train-ratio", type=float, default=0.70)
    parser.add_argument("--val-ratio", type=float, default=0.15)
    parser.add_argument("--test-ratio", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--disallow-empty-labels", action="store_true")
    args = parser.parse_args()

    class_map: Optional[Dict[str, int]] = None
    if args.class_map:
        raw_map = json.loads(args.class_map.read_text(encoding="utf-8"))
        class_map = {str(k): int(v) for k, v in raw_map.items()}

    samples, issues = collect_and_validate(
        raw_dir=args.raw_dir,
        class_map=class_map,
        allow_empty_labels=not args.disallow_empty_labels,
    )
    if not samples:
        raise SystemExit(
            f"No valid image/label pairs found in {args.raw_dir}. Issues recorded: {len(issues)}"
        )

    splits = split_samples(
        samples=samples,
        train_ratio=args.train_ratio,
        val_ratio=args.val_ratio,
        test_ratio=args.test_ratio,
        seed=args.seed,
    )
    if args.out_dir.exists() and any((args.out_dir / "images").glob("*/*")):
        raise SystemExit(f"{args.out_dir} already holds a prepared dataset; delete it or pick a new --out-dir")
    manifest_path = write_processed_dataset(splits, args.out_dir, issues, seed=args.seed)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    print(f"Prepared {len(samples)} samples -> {manifest_path} (issues: {len(issues)})")
    if manifest["classes_without_annotations"]:
        print("WARNING: no annotations for " + ", ".join(manifest["classes_without_annotations"])
              + ". The model cannot learn these classes until labelled images are added.")


if __name__ == "__main__":
    main()
