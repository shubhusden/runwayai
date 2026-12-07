# YOLO Training & Evaluation (Phase 3)

Requires a prepared dataset from `ml/datasets/prepare_dataset.py` (Phase 2):
`ml/datasets/processed/data.yaml` with `train`, `val` and `test` splits.
Classes, in id order: `surface_crack`, `pothole_deterioration`, `fod`.

## Setup on Windows with an RTX 3050 (6 GB)

```powershell
python -m venv ml\.venv
ml\.venv\Scripts\Activate.ps1
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install -r ml\requirements.txt
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

## Train

```powershell
python ml\training\train.py --model yolo11n.pt --epochs 100 --imgsz 640 --device 0
```

* Batch size defaults to what fits in 6 GB with mixed precision: 16 at 640,
  8 at 960, 4 at 1280. Lower it with `--batch` if you hit CUDA out-of-memory.
* `--imgsz 1280` helps small FOD but trains about 4x slower.
* `--workers 2` is the default because Windows data loaders are slow to spawn.
* Early stopping after 25 epochs without improvement (`--patience`).
* Try `yolo11s.pt` once `n` works; `m` is usually too large for 6 GB at 1280.

Outputs:

* `ml/runs/<model_version>/` – Ultralytics curves, confusion matrix, weights
* `ml/models/runway_defect_yolo.pt` – best weights, loaded by the service
* `ml/models/runway_defect_yolo.pt.json` – model_version, classes, dataset
  manifest hash and counts, validation P/R/mAP

Weights, runs and datasets are git-ignored. Share weights through Supabase
Storage or a release asset, not git.

## Evaluate on the held-out test split

```powershell
python ml\evaluation\evaluate.py --weights ml\models\runway_defect_yolo.pt --device 0
```

Writes `runway_defect_yolo_test_report.json` with overall and per-class
precision, recall, F1, mAP@0.5, mAP@0.5:0.95 and per-image latency. These are
dataset metrics, not proof of field performance on real runways.

## Optional: ONNX export for CPU-only hosting

```powershell
python ml\training\export_onnx.py --weights ml\models\runway_defect_yolo.pt
```

Point `YOLO_MODEL_PATH` at the `.onnx` file (needs `pip install onnxruntime`).
