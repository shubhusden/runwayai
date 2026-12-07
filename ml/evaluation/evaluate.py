"""Evaluate trained weights on the held-out TEST split and write a JSON report.

    python ml/evaluation/evaluate.py --weights ml/models/runway_defect_yolo.pt --device 0

Reports per-class precision, recall, F1, mAP@0.5 and mAP@0.5:0.95 plus mean
inference latency. Phase 9 extends this into the full benchmark.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # ml/ on path

from training.common import DEFAULT_DATA, DEFAULT_MODELS_DIR, f1, load_data_yaml  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", type=Path, default=DEFAULT_MODELS_DIR / "runway_defect_yolo.pt")
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--split", default="test", choices=["val", "test"])
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--conf", type=float, default=0.001, help="low conf for mAP; the service uses YOLO_CONFIDENCE_THRESHOLD")
    ap.add_argument("--device", default="0")
    ap.add_argument("--out", type=Path, help="report path (default: next to the weights)")
    args = ap.parse_args(argv)

    from ultralytics import YOLO

    names = load_data_yaml(args.data)["names"]
    m = YOLO(str(args.weights)).val(data=str(args.data), split=args.split, imgsz=args.imgsz, conf=args.conf,
                                   device=args.device, plots=True)
    box = m.box
    per_class = {}
    for idx, cls in enumerate(box.ap_class_index):
        p, r, ap50, ap = (float(v) for v in box.class_result(idx))
        per_class[names[int(cls)]] = {"precision": p, "recall": r, "f1": f1(p, r), "map50": ap50, "map50_95": ap}

    overall_p, overall_r = float(box.mp), float(box.mr)
    report = {
        "weights": str(args.weights),
        "split": args.split,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "overall": {"precision": overall_p, "recall": overall_r, "f1": f1(overall_p, overall_r),
                    "map50": float(box.map50), "map50_95": float(box.map)},
        "per_class": per_class,
        "speed_ms_per_image": {k: float(v) for k, v in (m.speed or {}).items()},
        "note": "Metrics on the dataset's test split only; not a certification of field performance.",
    }
    out = args.out or args.weights.with_name(f"{args.weights.stem}_{args.split}_report.json")
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["overall"], indent=2))
    print(f"Report written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
