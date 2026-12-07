from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
import yaml

from training.common import (
    check_dataset_ready,
    default_batch,
    f1,
    load_data_yaml,
    make_model_version,
    write_model_metadata,
)
from runway_cv.detectors.yolo import read_model_version


def test_model_version_format():
    v = make_model_version("yolo11n.pt", 640, datetime(2026, 12, 7, 18, 30, tzinfo=timezone.utc))
    assert v == "runway-yolo11n-640-20261207-1830"


def test_sidecar_round_trip_with_service(tmp_path):
    w = tmp_path / "m.pt"
    w.write_bytes(b"weights")
    write_model_metadata(w, {"model_version": "runway-x-640"})
    assert read_model_version(w) == "runway-x-640"
    (tmp_path / "m.pt.json").unlink()
    assert read_model_version(w).startswith("m-")


def test_batch_presets():
    assert default_batch(640, "0") == 16
    assert default_batch(1280, "0") == 4
    assert default_batch(640, "cpu") == 4


def test_f1():
    assert f1(0, 0) == 0
    assert f1(0.5, 0.5) == pytest.approx(0.5)


def test_dataset_ready_checks(tmp_path):
    assert check_dataset_ready(tmp_path / "nope.yaml")
    (tmp_path / "images" / "train").mkdir(parents=True)
    (tmp_path / "images" / "val").mkdir(parents=True)
    y = tmp_path / "data.yaml"
    y.write_text(yaml.safe_dump({"path": str(tmp_path), "train": "images/train", "val": "images/val",
                                 "names": ["surface_crack", "pothole_deterioration", "fod"]}))
    assert len(check_dataset_ready(y)) == 2
    (tmp_path / "images" / "train" / "a.jpg").write_bytes(b"x")
    (tmp_path / "images" / "val" / "b.png").write_bytes(b"x")
    assert check_dataset_ready(y) == []
    assert load_data_yaml(y)["names"][2] == "fod"
