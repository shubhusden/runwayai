# Deploying `ml/inference/` (No Docker)

Because PyTorch, Ultralytics YOLO, and OpenCV exceed Vercel's 250 MB serverless bundle limit, `ml/inference/` runs as an independent Python ASGI service. Pick **one** of the native Python hosting paths below.

---

## Option A: Modal (Recommended for GPU or Serverless Scale-to-Zero)

```powershell
pip install modal
modal setup
modal secret create runwayai-inference-secrets INFERENCE_API_KEY="<long-random-secret>"

cd ml
# Optional: upload trained weights when ready
modal volume create runwayai-models
modal volume put runwayai-models models/runway_defect_yolo.pt /runway_defect_yolo.pt
modal volume put runwayai-models models/runway_defect_yolo.pt.json /runway_defect_yolo.pt.json

# Deploy CPU (demo/ONNX) or set MODAL_GPU=T4 for CUDA YOLO
modal deploy deploy/modal_app.py
```

Copy the resulting `https://<workspace>--runwayai-inference-fastapi-app.modal.run` URL into Vercel's `AI_INFERENCE_SERVICE_URL` environment variable.

---

## Option B: Render (Native Python Web Service)

1. Push the repository to GitHub.
2. In Render, choose **New -> Blueprint** and point it to `ml/deploy/render.yaml` (or create a Web Service with Root Directory `ml`, Build `pip install -r requirements-service.txt`, Start `uvicorn inference.app:app --host 0.0.0.0 --port $PORT`).
3. Set `INFERENCE_API_KEY` and `INFERENCE_ALLOWED_IMAGE_HOSTS=*.supabase.co`.
4. To enable real YOLO weights on Render, change the build command to `pip install -r requirements.txt` on a plan with sufficient RAM and supply weights or an ONNX model.

---

## Option C: Dedicated Linux GPU/CPU VM (`systemd`)

```bash
git clone https://github.com/Shatwik4483/RunwayAI.git /opt/runwayai
cd /opt/runwayai/ml
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Create /opt/runwayai/ml/.env with INFERENCE_API_KEY, INFERENCE_MODE, YOLO_MODEL_PATH, YOLO_DEVICE
sudo cp deploy/runwayai-inference.service /etc/systemd/system/
sudo systemctl enable --now runwayai-inference
```

Place an HTTPS reverse proxy (Caddy or Nginx + Let's Encrypt) in front of port `8001` so Vercel communicates over TLS.
