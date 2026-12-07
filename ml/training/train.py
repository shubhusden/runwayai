"""Train the RunwayAI YOLO defect detector (Ultralytics), no Docker needed.

Typical run on an RTX 3050 6 GB (Windows, PowerShell, from the repo root):

    python ml/training/train.py --model yolo11n.pt --epochs 100 --imgsz 640 --device 0

Outputs:
* Ultralytics run folder under ml/runs/<name>/ (curves, confusion matrix, weights)
* ml/models/runway_defect_yolo.pt  (copy of best.pt, what the service loads)
* ml/models/runway_defect_yolo.pt.json  (model_version, classes, dataset hash, val metrics)
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # ml/ on path

from training.common import (  # noqa: E402
    DEFAULT_DATA,
    DEFAULT_MODELS_DIR,
    DEFAULT_RUNS_DIR,
    check_dataset_ready,
    default_batch,
    load_data_yaml,
    load_manifest,
    make_model_version,
    write_model_metadata,
)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA, help="processed data.yaml")
    ap.add_argument("--model", default="yolo11n.pt", help="base weights: yolo11n.pt, yolo11s.pt, yolov8n.pt ...")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--imgsz", type=int, default=640, help="640 default; 1280 helps small FOD but needs batch 4")
    ap.add_argument("--batch", type=int, help="default picks a size that fits 6 GB VRAM")
    ap.add_argument("--device", default="0", help="'0' first GPU, 'cpu' for CPU")
    ap.add_argument("--workers", type=int, default=2, help="keep low on Windows")
    ap.add_argument("--patience", type=int, default=25, help="early stopping patience")
    ap.add_argument("--name", help="run name (default: model version)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--output", type=Path, default=DEFAULT_MODELS_DIR / "runway_defect_yolo.pt")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    problems = check_dataset_ready(args.data)
    if problems:
        print("Dataset not ready:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2

    from ultralytics import YOLO  # heavy import only when actually training

    data = load_data_yaml(args.data)
    batch = args.batch or default_batch(args.imgsz, args.device)
    version = make_model_version(args.model, args.imgsz)
    name = args.name or version
    print(f"Training {version}: classes={list(data['names'].values())} batch={batch} device={args.device}")

    model = YOLO(args.model)
    model.train(
        data=str(args.data),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=batch,
        device=args.device,
        workers=args.workers,
        patience=args.patience,
        project=str(DEFAULT_RUNS_DIR),
        name=name,
        seed=args.seed,
        deterministic=True,
        amp=args.device != "cpu",
        plots=True,
    )
    run_dir = Path(model.trainer.save_dir)
    best = run_dir / "weights" / "best.pt"

    # Validate best weights on the val split to record metrics with the model.
    metrics = YOLO(str(best)).val(data=str(args.data), split="val", imgsz=args.imgsz, device=args.device,
                                  batch=batch, plots=False)
    box = metrics.box
    val = {"precision": float(box.mp), "recall": float(box.mr), "map50": float(box.map50),
           "map50_95": float(box.map)}

    args.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, args.output)
    manifest = load_manifest(args.data) or {}
    sidecar = write_model_metadata(args.output, {
        "model_version": version,
        "base_model": args.model,
        "classes": data["names"],
        "imgsz": args.imgsz,
        "epochs": args.epochs,
        "batch": batch,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "run_dir": str(run_dir),
        "dataset_manifest_sha256": manifest.get("manifest_sha256"),
        "dataset_counts": manifest.get("overall_class_counts"),
        "val_metrics": val,
    })
    print(f"Saved {args.output} and {sidecar}\nVal metrics: {val}")
    print("Restart the inference service to load the new model (INFERENCE_MODE=yolo).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
