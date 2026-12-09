"""Phase 4 error-analysis CLI end to end on a tiny synthetic dataset."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from evaluation import error_analysis as ea
from runway_cv.detectors.yolo import YoloDefectDetector
from tests.conftest import synthetic_runway


def _dataset(tmp_path: Path) -> Path:
    root = tmp_path / "processed"
    for split in ("val", "test"):
        (root / "images" / split).mkdir(parents=True)
        (root / "labels" / split).mkdir(parents=True)
        for i in range(2):
            cv2.imwrite(str(root / "images" / split / f"r{i}.jpg"), synthetic_runway())
            # crack line (100,300)-(500,330) and blob at (650,150) r=40 in an 800x600 image
            (root / "labels" / split / f"r{i}.txt").write_text(
                "0 0.375 0.525 0.5 0.06\n1 0.8125 0.25 0.1 0.1333\n4 0.1 0.9 0.05 0.05\n", encoding="utf-8")
    (root / "data.yaml").write_text(
        f"path: {root.as_posix()}\ntrain: images/val\nval: images/val\ntest: images/test\nnc: 5\n"
        "names: {0: surface_crack, 1: pothole_deterioration, 2: fod, 3: standing_water, "
        "4: marking_deterioration}\n", encoding="utf-8")
    return root / "data.yaml"


def test_demo_mode_report(tmp_path):
    data = _dataset(tmp_path)
    out = tmp_path / "out"
    assert ea.main(["--mode", "demo", "--data", str(data), "--split", "val", "--out", str(out),
                    "--save-examples", "2"]) == 0
    report = json.loads((out / "report.json").read_text())
    assert report["inference_mode"] == "demo" and report["demo_notice"]
    assert report["threshold_sweep"] == {} and report["recommended_thresholds"] == {}
    pc = report["at_operating_thresholds"]["per_class"]
    assert pc["marking_deterioration"]["fn_types"]["missed"] == 2
    assert (out / "errors.csv").read_text().startswith("image,kind,category")
    assert len(list((out / "examples").iterdir())) == 2


def test_refuses_tuning_on_test_split(tmp_path):
    assert ea.main(["--mode", "yolo", "--data", str(_dataset(tmp_path)), "--split", "test",
                    "--tune-thresholds"]) == 2


class _Model:
    names = {0: "surface_crack", 1: "pothole_deterioration", 2: "fod"}
    runway_version = "fake"

    def predict(self, image, **kw):
        boxes = SimpleNamespace(
            xyxy=np.array([[100, 297, 500, 333], [610, 110, 690, 190], [10, 10, 40, 40]], float),
            conf=np.array([0.9, 0.4, 0.3]), cls=np.array([0, 1, 2]))
        return [SimpleNamespace(boxes=boxes)]


def test_yolo_sweep_and_sidecar(tmp_path):
    data = _dataset(tmp_path)
    det = YoloDefectDetector("unused.pt", model=_Model(), confidence_threshold=0.05)
    names = ea.load_data_yaml(data)["names"]
    images, labels = ea.split_dirs(data, "val")
    assert labels == images.parents[1] / "labels" / "val"
    matches, raw, skipped = ea.run_analysis(det, images, labels, names)
    assert not skipped and len(matches) == 2
    sweep = ea.sweep_thresholds(matches, list(names.values()))
    assert sweep["surface_crack"]["recommended"]["recall"] == 1.0
    assert sweep["fod"]["recommended"] is None  # no FOD ground truth
    weights = tmp_path / "m.pt"
    sidecar = ea.write_tuned_thresholds(weights, sweep, {"split": "val"})
    meta = json.loads(sidecar.read_text())
    assert set(meta["tuned_thresholds"]) == {"surface_crack", "pothole_deterioration"}
    assert meta["threshold_tuning"]["split"] == "val"
