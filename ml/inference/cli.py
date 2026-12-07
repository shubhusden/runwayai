"""Run detection on local images without the HTTP service.

    python -m inference.cli path/to/image.jpg [more.jpg] --out annotated/

Prints the JSON result per image and writes annotated JPEGs if --out is set.
"""

from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path

from runway_cv.detectors import DetectorSettings, build_detector
from runway_cv.pipeline import run_detection
from runway_cv.preprocessing import PreprocessConfig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--mode", choices=["auto", "yolo", "demo"], help="overrides INFERENCE_MODE")
    ap.add_argument("--weights", help="overrides YOLO_MODEL_PATH")
    ap.add_argument("--device", help="cpu, 0 (first GPU), ... overrides YOLO_DEVICE")
    ap.add_argument("--clahe", action="store_true", help="apply CLAHE illumination normalization")
    ap.add_argument("--out", type=Path, help="folder for annotated JPEGs")
    args = ap.parse_args(argv)

    settings = DetectorSettings.from_env()
    if args.mode:
        settings.mode = args.mode
    if args.weights:
        settings.weights_path = args.weights
    if args.device:
        settings.device = args.device
    detector = build_detector(settings)
    for w in settings.load_warnings:
        print(f"WARNING: {w}", file=sys.stderr)

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    for path in args.images:
        result = run_detection(path.read_bytes(), detector, PreprocessConfig(apply_clahe=args.clahe),
                               return_annotated=bool(args.out), warnings=settings.load_warnings)
        if args.out and result.annotated_image_jpeg_base64:
            (args.out / f"{path.stem}_annotated.jpg").write_bytes(base64.b64decode(result.annotated_image_jpeg_base64))
            result.annotated_image_jpeg_base64 = None
        print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
