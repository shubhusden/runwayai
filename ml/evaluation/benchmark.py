"""Phase 9 benchmark runner: latency, throughput, and Precision/Recall/F1/mAP summary.

Usage:
    # Latency & pipeline benchmark (works with demo or YOLO weights):
    python ml/evaluation/benchmark.py --runs 5

    # Include held-out test-split Precision/Recall/F1/mAP when weights + dataset exist:
    python ml/evaluation/benchmark.py --weights ml/models/runway_defect_yolo.pt --data ml/datasets/processed/data.yaml
"""

from __future__ import annotations

import argparse
import io
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runway_cv.detectors import DetectorSettings, build_detector  # noqa: E402
from runway_cv.pipeline import run_detection  # noqa: E402
from runway_cv.preprocessing import PreprocessConfig  # noqa: E402


def _make_sample_jpeg(width: int, height: int) -> bytes:
    rng = np.random.default_rng(123)
    img = rng.integers(120, 165, (height, width, 3), dtype=np.uint8)
    cv2.line(img, (width // 8, height // 2), (width * 7 // 8, height // 2 + 20), (35, 35, 35), 4)
    cv2.circle(img, (width * 3 // 4, height // 4), max(12, min(width, height) // 20), (30, 30, 30), -1)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def run_latency_benchmark(
    detector,
    *,
    resolutions: tuple[tuple[int, int], ...] = ((640, 480), (1280, 720), (1920, 1080)),
    runs: int = 5,
    max_side_px: int = 4096,
) -> List[Dict[str, Any]]:
    cfg = PreprocessConfig(max_side_px=max_side_px)
    detector.warmup()
    rows: List[Dict[str, Any]] = []
    for w, h in resolutions:
        payload = _make_sample_jpeg(w, h)
        totals: List[float] = []
        pre_ms: List[float] = []
        inf_ms: List[float] = []
        for _ in range(max(1, runs)):
            t0 = time.perf_counter()
            res = run_detection(payload, detector, cfg, return_annotated=False)
            totals.append((time.perf_counter() - t0) * 1000.0)
            pre_ms.append(float(res.timing_ms.get("preprocess", 0.0)))
            inf_ms.append(float(res.timing_ms.get("inference", 0.0)))
        mean_ms = statistics.mean(totals)
        p95_idx = min(len(totals) - 1, round(0.95 * (len(totals) - 1)))
        rows.append(
            {
                "resolution": f"{w}x{h}",
                "runs": max(1, runs),
                "mean_total_ms": round(mean_ms, 2),
                "p95_total_ms": round(sorted(totals)[p95_idx], 2),
                "mean_preprocess_ms": round(statistics.mean(pre_ms), 2),
                "mean_inference_ms": round(statistics.mean(inf_ms), 2),
                "throughput_fps": round(1000.0 / mean_ms, 2) if mean_ms > 0 else 0.0,
            }
        )
    return rows


def run_accuracy_eval(weights: Path, data: Path, *, split: str = "test", imgsz: int = 640, device: str = "cpu") -> Optional[Dict[str, Any]]:
    if not weights.is_file() or not data.is_file():
        return None
    from evaluation.evaluate import main as eval_main  # noqa: PLC0415

    report_path = weights.with_name(f"{weights.stem}_{split}_report.json")
    eval_main(["--weights", str(weights), "--data", str(data), "--split", split, "--imgsz", str(imgsz), "--device", device, "--out", str(report_path)])
    if report_path.is_file():
        return json.loads(report_path.read_text(encoding="utf-8"))
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--weights", type=Path, default=Path("ml/models/runway_defect_yolo.pt"))
    ap.add_argument("--data", type=Path, default=Path("ml/datasets/processed/data.yaml"))
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--out", type=Path, default=Path("ml/evaluation/benchmark_report.json"))
    args = ap.parse_args(argv)

    settings = DetectorSettings.from_env()
    if args.weights.is_file():
        settings.weights_path = str(args.weights)
    settings.device = args.device
    detector = build_detector(settings)

    latency = run_latency_benchmark(detector, runs=args.runs)
    accuracy = run_accuracy_eval(args.weights, args.data, device=args.device)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "detector": detector.describe(),
        "latency_benchmarks": latency,
        "accuracy_metrics": accuracy,
        "note": (
            "Dataset metrics require trained weights and ml/datasets/processed/data.yaml; "
            "without them, accuracy_metrics is null and latency reflects the active mode."
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
