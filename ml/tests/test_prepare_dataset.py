"""Unit tests for the RunwayAI YOLO dataset validation and split pipeline.

Uses temporary synthetic images strictly to verify pipeline mechanics.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from ml.datasets.prepare_dataset import (
    collect_and_validate,
    parse_yolo_label_file,
    split_samples,
    write_processed_dataset,
)


def _create_synthetic_sample(
    raw_dir: Path,
    stem: str,
    label_lines: list[str],
    size: tuple[int, int] = (320, 240),
) -> None:
    img_dir = raw_dir / "images"
    lbl_dir = raw_dir / "labels"
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=(45, 55, 72)).save(img_dir / f"{stem}.jpg")
    (lbl_dir / f"{stem}.txt").write_text("\n".join(label_lines), encoding="utf-8")


def test_parse_yolo_label_remaps_and_filters_invalid(tmp_path: Path) -> None:
    label_file = tmp_path / "sample.txt"
    label_file.write_text(
        "\n".join(
            [
                "D00 0.5 0.5 0.2 0.1",
                "2 0.25 0.25 0.1 0.1",
                "99 0.5 0.5 0.1 0.1",  # invalid class
                "0 1.4 0.5 0.1 0.1",   # out-of-range cx
                "bad line",            # malformed
            ]
        ),
        encoding="utf-8",
    )

    boxes, warnings = parse_yolo_label_file(label_file, class_map={"D00": 0})
    assert len(boxes) == 2
    assert boxes[0][0] == 0
    assert boxes[1][0] == 2
    assert len(warnings) == 3


def test_collect_split_and_write_manifest(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    out_dir = tmp_path / "processed"

    for i in range(10):
        cls_id = i % 3
        _create_synthetic_sample(raw_dir, f"runway_{i:02d}", [f"{cls_id} 0.5 0.5 0.25 0.15"])

    # Corrupt image should be flagged and skipped without crashing
    (raw_dir / "images" / "corrupt.jpg").write_bytes(b"not-a-jpeg")
    (raw_dir / "labels" / "corrupt.txt").write_text("0 0.5 0.5 0.1 0.1", encoding="utf-8")

    samples, issues = collect_and_validate(raw_dir)
    assert len(samples) == 10
    assert any("corrupt.jpg" in issue.file_path for issue in issues)

    splits = split_samples(samples, train_ratio=0.7, val_ratio=0.15, test_ratio=0.15, seed=7)
    assert len(splits["train"]) == 7
    assert len(splits["val"]) >= 1
    assert len(splits["test"]) >= 1
    assert sum(len(v) for v in splits.values()) == 10

    manifest_path = write_processed_dataset(splits, out_dir, issues, seed=7)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["total_images"] == 10
    assert manifest["total_annotations"] == 10
    assert (out_dir / "data.yaml").exists()
