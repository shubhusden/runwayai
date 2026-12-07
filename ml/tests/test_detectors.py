from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from runway_cv.detectors import DemoDefectDetector, DetectorSettings, DetectorUnavailableError, build_detector
from runway_cv.detectors.yolo import YoloDefectDetector
from runway_cv.pipeline import run_detection
from runway_cv.preprocessing import PreprocessConfig, preprocess_image
from runway_cv.schemas import DEMO_NOTICE
from runway_cv.taxonomy import CATEGORIES, TRAINING_CLASSES, resolve_category
from tests.conftest import encode, synthetic_runway


def test_taxonomy_matches_dataset_yaml():
    import yaml
    from pathlib import Path

    data = yaml.safe_load((Path(__file__).parents[1] / "datasets" / "data.yaml").read_text())
    assert [data["names"][i] for i in range(data["nc"])] == list(TRAINING_CLASSES)
    assert set(TRAINING_CLASSES) <= set(CATEGORIES)


@pytest.mark.parametrize(
    "name,expected",
    [("surface_crack", "surface_crack"), ("Pothole", "pothole_deterioration"), ("D00", "surface_crack"),
     ("FOD", "fod"), ("Surface Crack", "surface_crack"), ("car", None)],
)
def test_resolve_category(name, expected):
    assert resolve_category(name) == expected


def test_demo_detector_is_labelled_and_deterministic(runway_jpeg):
    det = DemoDefectDetector()
    a = run_detection(runway_jpeg, det)
    b = run_detection(runway_jpeg, det)
    assert a.inference_mode == "demo"
    assert a.demo_notice == DEMO_NOTICE
    assert a.detections, "demo heuristic should find the drawn crack/blob"
    assert all(d.is_demo and d.confidence is None and d.class_name.startswith("demo_") for d in a.detections)
    assert [d.bbox for d in a.detections] == [d.bbox for d in b.detections]


def test_demo_finds_drawn_crack_region(runway_jpeg):
    res = run_detection(runway_jpeg, DemoDefectDetector())
    cracks = [d for d in res.detections if d.category == "surface_crack"]
    assert cracks
    c = cracks[0].bbox
    assert c.x1 <= 110 and c.x2 >= 490 and c.y1 <= 305 and c.y2 >= 325


def test_boxes_map_back_to_original_resolution():
    data = encode(synthetic_runway(2000, 1500), "PNG")
    res = run_detection(data, DemoDefectDetector(), PreprocessConfig(max_side_px=500))
    assert res.image.width_px == 2000 and res.image.height_px == 1500
    for d in res.detections:
        assert 0 <= d.bbox.x1 < d.bbox.x2 <= 2000
        assert d.bbox.x2_norm == pytest.approx(d.bbox.x2 / 2000, abs=1e-4)


def test_annotated_image_is_returned(runway_jpeg):
    res = run_detection(runway_jpeg, DemoDefectDetector(), return_annotated=True)
    assert res.annotated_image_jpeg_base64 and len(res.annotated_image_jpeg_base64) > 100


class FakeYolo:
    """Stands in for ultralytics.YOLO: same .names and .predict() shape."""

    names = {0: "surface_crack", 1: "pothole_deterioration", 2: "fod", 3: "car"}
    runway_version = "fake-v1"

    def __init__(self):
        self.calls = []

    def predict(self, image, **kwargs):
        self.calls.append(kwargs)
        boxes = SimpleNamespace(
            xyxy=np.array([[10, 20, 110, 220], [300, 300, 320, 310], [0, 0, 5, 5]], dtype=float),
            conf=np.array([0.42, 0.91, 0.99]),
            cls=np.array([0, 2, 3]),
        )
        return [SimpleNamespace(boxes=boxes)]


def test_yolo_detector_maps_classes_and_scales_boxes():
    model = FakeYolo()
    det = YoloDefectDetector("unused.pt", confidence_threshold=0.3, device="0", model=model)
    assert det.unmapped_classes == ["car"]
    pre = preprocess_image(encode(synthetic_runway(1600, 1200), "PNG"), PreprocessConfig(max_side_px=800))
    out = det.detect(pre)
    assert [d.category for d in out] == ["fod", "surface_crack"]  # sorted by confidence, car dropped
    assert out[0].confidence == pytest.approx(0.91) and not out[0].is_demo
    crack = out[1].bbox  # processed (x0.5) box 10..110 -> original 20..220
    assert (crack.x1, crack.x2, crack.y1, crack.y2) == (20, 220, 40, 440)
    assert model.calls[0]["conf"] == 0.3 and model.calls[0]["device"] == "0"
    assert det.model_version == "fake-v1"


def test_factory_auto_falls_back_to_labelled_demo(tmp_path):
    s = DetectorSettings(mode="auto", weights_path=str(tmp_path / "missing.pt"))
    det = build_detector(s)
    assert det.mode == "demo"
    assert s.load_warnings and "DEMO" in s.load_warnings[0]


def test_factory_yolo_mode_fails_loudly(tmp_path):
    with pytest.raises(DetectorUnavailableError):
        build_detector(DetectorSettings(mode="yolo", weights_path=str(tmp_path / "missing.pt")))


def test_factory_rejects_unknown_mode():
    with pytest.raises(ValueError):
        build_detector(DetectorSettings(mode="magic"))
