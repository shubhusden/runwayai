"""Dataset validation, class normalization, and train/val/test splitting for RunwayAI.

Usage:
    python ml/datasets/prepare_dataset.py --raw-dir ml/datasets/raw --out-dir ml/datasets/processed
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml
from PIL import Image, UnidentifiedImageError

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

CANONICAL_CLASSES: Dict[int, str] = {
    0: "surface_crack",
    1: "pothole_deterioration",
    2: "fod",
}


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


def collect_and_validate(
    raw_dir: Path,
    class_map: Optional[Dict[str, int]] = None,
    allow_empty_labels: bool = True,
) -> Tuple[List[ValidatedSample], List[ValidationIssue]]:
    """Scan raw_dir/images and raw_dir/labels and return valid samples + issues."""
    images_dir = raw_dir / "images"
    labels_dir = raw_dir / "labels"
    if not images_dir.exists():
        raise FileNotFoundError(f"Raw images directory not found: {images_dir}")

    samples: List[ValidatedSample] = []
    issues: List[ValidationIssue] = []

    image_files = sorted(
        p for p in images_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    for img_path in image_files:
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
            )
        )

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

    for split_name, items in splits.items():
        img_out_dir = out_dir / "images" / split_name
        lbl_out_dir = out_dir / "labels" / split_name
        img_out_dir.mkdir(parents=True, exist_ok=True)
        lbl_out_dir.mkdir(parents=True, exist_ok=True)

        class_counts: Counter[str] = Counter()
        background_images = 0

        for sample in items:
            dest_img = img_out_dir / sample.image_path.name
            dest_lbl = lbl_out_dir / f"{sample.image_path.stem}.txt"
            shutil.copy2(sample.image_path, dest_img)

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
    manifest_path = write_processed_dataset(splits, args.out_dir, issues, seed=args.seed)
    print(f"Prepared {len(samples)} samples -> {manifest_path} (issues: {len(issues)})")


if __name__ == "__main__":
    main()
