"""Export trained weights to ONNX (optional, for CPU-only hosts).

    python ml/training/export_onnx.py --weights ml/models/runway_defect_yolo.pt

The inference service loads ``.onnx`` through the same YoloDefectDetector
(Ultralytics runs it with onnxruntime): point YOLO_MODEL_PATH at the .onnx file.
The metadata sidecar is copied so model_version stays the same.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", type=Path, default=Path("ml/models/runway_defect_yolo.pt"))
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--opset", type=int, default=17)
    args = ap.parse_args(argv)

    from ultralytics import YOLO

    out = Path(YOLO(str(args.weights)).export(format="onnx", imgsz=args.imgsz, opset=args.opset, simplify=True))
    sidecar = args.weights.with_suffix(args.weights.suffix + ".json")
    if sidecar.is_file():
        shutil.copy2(sidecar, out.with_suffix(".onnx.json"))
    print(f"Exported {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
