"""Modal ASGI deployment for the RunwayAI independent inference service.

Deploys ``ml/inference/app.py`` without Docker or Docker Compose.

Usage (from the ``ml/`` directory):
    1. Create secret once:
       modal secret create runwayai-inference-secrets INFERENCE_API_KEY=<long-random-key>
    2. (Optional, for real YOLO weights) Upload weights to the volume:
       modal volume create runwayai-models
       modal volume put runwayai-models models/runway_defect_yolo.pt /runway_defect_yolo.pt
       modal volume put runwayai-models models/runway_defect_yolo.pt.json /runway_defect_yolo.pt.json
    3. Deploy:
       modal deploy deploy/modal_app.py
"""

from __future__ import annotations

import os
from pathlib import Path

import modal

ML_DIR = Path(__file__).resolve().parent.parent

app = modal.App("runwayai-inference")

models_volume = modal.Volume.from_name("runwayai-models", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install_from_requirements(str(ML_DIR / "requirements.txt"))
    .add_local_dir(str(ML_DIR / "runway_cv"), remote_path="/root/ml/runway_cv")
    .add_local_dir(str(ML_DIR / "inference"), remote_path="/root/ml/inference")
)

# Set MODAL_GPU=T4 (or similar) at deploy time if running GPU inference.
GPU_SPEC = os.getenv("MODAL_GPU") or None


@app.function(
    image=image,
    gpu=GPU_SPEC,
    cpu=2.0,
    memory=4096,
    scaledown_window=300,
    volumes={"/models": models_volume},
    secrets=[modal.Secret.from_name("runwayai-inference-secrets")],
    env={
        "PYTHONPATH": "/root/ml",
        "INFERENCE_MODE": os.getenv("INFERENCE_MODE", "auto"),
        "YOLO_MODEL_PATH": "/models/runway_defect_yolo.pt",
        "YOLO_DEVICE": "0" if GPU_SPEC else "cpu",
        "YOLO_CONFIDENCE_THRESHOLD": os.getenv("YOLO_CONFIDENCE_THRESHOLD", "0.35"),
        "YOLO_TILE_SIZE": os.getenv("YOLO_TILE_SIZE", "0"),
        "YOLO_HALF": "true" if GPU_SPEC else "false",
        "INFERENCE_ALLOWED_IMAGE_HOSTS": os.getenv(
            "INFERENCE_ALLOWED_IMAGE_HOSTS", "*.supabase.co"
        ),
    },
)
@modal.concurrent(max_inputs=4)
@modal.asgi_app()
def fastapi_app():
    from inference.app import create_app

    return create_app()
