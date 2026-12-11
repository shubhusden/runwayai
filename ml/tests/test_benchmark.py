"""Phase 9 tests for benchmark runner, batched tiled inference, and warmup."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from evaluation.benchmark import main as benchmark_main, run_latency_benchmark
from runway_cv.detectors import DemoDefectDetector
from runway_cv.detectors.yolo import YoloDefectDetector
from runway_cv.preprocessing import preprocess_image
from tests.conftest import encode, synthetic_runway


def test_latency_benchmark_produces_metrics(tmp_path: Path) -> None:
    out_file = tmp_path / "bench.json"
    rc = benchmark_main(["--runs", "2", "--out", str(out_file)])
    assert rc == 0
    report = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(report["latency_benchmarks"]) == 3
    for row in report["latency_benchmarks"]:
        assert row["mean_total_ms"] > 0
        assert row["throughput_fps"] > 0
    assert report["accuracy_metrics"] is None


def test_batched_tiling_and_warmup() -> None:
    calls = []

    class BatchModel:
        names = {0: "surface_crack", 2: "fod"}

        def predict(self, img_or_batch, **_kwargs):
            calls.append(len(img_or_batch) if isinstance(img_or_batch, list) else 1)
            n = len(img_or_batch) if isinstance(img_or_batch, list) else 1
            res = SimpleNamespace(
                boxes=SimpleNamespace(
                    xyxy=np.array([[10.0, 10.0, 40.0, 40.0]], dtype=float),
                    conf=np.array([0.9], dtype=float),
                    cls=np.array([2], dtype=float),
                )
            )
            return [res for _ in range(n)]

    det = YoloDefectDetector("ignored.pt", model=BatchModel(), tile_size=400, device="cpu", half=True)
    assert det.half is False  # FP16 automatically disabled on CPU
    det.warmup()
    assert calls[0] == 1

    img = preprocess_image(encode(synthetic_runway(900, 700)))
    dets = det.detect(img)
    assert len(calls) == 2
    assert calls[1] > 1  # full frame + tiles batched in a single model.predict call
    assert dets and dets[0].category == "fod"


def test_demo_detector_benchmark_helper() -> None:
    rows = run_latency_benchmark(DemoDefectDetector(), resolutions=((640, 480),), runs=1)
    assert len(rows) == 1
    assert rows[0]["resolution"] == "640x480"
