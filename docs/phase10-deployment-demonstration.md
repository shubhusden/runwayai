# Phase 10 — Deployment & Demonstration

Phase 10 packages RunwayAI for production deployment on **Vercel + Supabase + an independent Python inference host (no Docker)**, adds automated GitHub Actions CI and deployment verification tooling, and provides a live demonstration script and final presentation pack.

---

## 1. What Was Built in Phase 10

| Area | What | Where |
|---|---|---|
| Deep Health Diagnostics | Added optional `?deep=true` probe to `GET /api/v1/health` checking live reachability, mode, and `model_version` of `ml/inference`; surfaced in Settings diagnostics with a manual Re-check button. | `backend/app/api/v1/health.py`, `backend/app/integrations/inference_client.py`, `frontend/src/pages/SettingsPage.tsx` |
| Frontend Bundle Splitting | Added route-level `React.lazy` + `Suspense` and Rollup `manualChunks` (`react-vendor`, `charts`, `supabase`), reducing the entry JS chunk from ~866 kB to ~29 kB and removing Vite's 500 kB warning. | `frontend/src/App.tsx`, `frontend/vite.config.ts` |
| Native Inference Deployment | Added zero-Docker deployment specs for Modal (CPU/GPU + persistent model volume), Render (`render.yaml`), Railway/Railpack (`Procfile`), and Ubuntu `systemd`. | `ml/deploy/modal_app.py`, `ml/deploy/render.yaml`, `ml/deploy/Procfile`, `ml/deploy/runwayai-inference.service`, `ml/deploy/README.md` |
| CI & Verification Tooling | Added GitHub Actions CI (`backend`, `ml`, `frontend` jobs) and a stdlib-only deployment verifier checking `/api/v1/health?deep=true`, `/health` + `/v1/model`, and all 9 Supabase tables + 3 private buckets. | `.github/workflows/ci.yml`, `scripts/verify_deployment.py` |
| Demo Fixture Generator | Deterministic synthetic runway pavement generator (`baseline`, shifted/progressed `followup`, `apron_fod`) yielding ~97.9% RANSAC inlier alignment for offline/live demos. | `scripts/generate_demo_samples.py` |
| Docs & Final Presentation | Complete Phase 10 deployment/demo guide and 12-slide academic presentation outline. | `docs/phase10-deployment-demonstration.md`, `docs/final-presentation.md` |

---

## 2. Production Deployment Checklist

### Step A — Supabase (Database, Auth & Private Storage)
1. Create a Supabase project and run `supabase/migrations/0001_initial_schema.sql` through `0007_phase8_reports_storage.sql` in order via **SQL Editor** or `supabase db push`.
2. Verify all **9 tables** have RLS enabled and all **3 storage buckets** (`inspection-originals`, `inspection-annotated`, `inspection-reports`) have `public = false`.
3. Under **Authentication -> URL Configuration**, set **Site URL** to your Vercel domain (`https://<your-app>.vercel.app`) and add **Redirect URLs**: `https://<your-app>.vercel.app/**` and `https://*.vercel.app/**`.
4. Create your first admin account by signing up in the app, then promoting that user once in Supabase SQL Editor:
   ```sql
   UPDATE public.profiles SET role = 'admin' WHERE email = 'your-admin@example.com';
   ```

### Step B — Independent Inference Service (`ml/inference/`)
Choose one native Python host from [`ml/deploy/README.md`](../ml/deploy/README.md):
- **Modal (recommended):**
  ```powershell
  pip install modal
  modal setup
  modal secret create runwayai-inference-secrets INFERENCE_API_KEY="<long-random-secret>"
  cd ml
  modal deploy deploy/modal_app.py
  ```
- **Render / Railway / Linux VM:** use `ml/deploy/render.yaml`, `ml/deploy/Procfile`, or `ml/deploy/runwayai-inference.service`.

#### Plugging in Final Trained YOLO Weights
Once a labelled runway dataset is prepared under `ml/datasets/processed/data.yaml`:
1. Train weights (with GPU):
   ```powershell
   python ml\training\train.py --model yolo11n.pt --epochs 100 --imgsz 640 --device 0
   ```
2. Tune per-class thresholds on `val` (never `test`) and evaluate on `test`:
   ```powershell
   python ml\evaluation\error_analysis.py --split val --device 0 --tune-thresholds --min-recall fod=0.8
   python ml\evaluation\benchmark.py --runs 10 --weights ml\models\runway_defect_yolo.pt --device 0
   ```
3. Upload `ml/models/runway_defect_yolo.pt` and `ml/models/runway_defect_yolo.pt.json` to your inference host (e.g., `modal volume put runwayai-models ...`), set `INFERENCE_MODE=yolo`, and set `AI_INFERENCE_MODE=yolo` in Vercel so demo output is strictly rejected in production.

### Step C — Vercel (Frontend + FastAPI Backend)
1. Import the GitHub repo into Vercel with Root Directory `.` (uses `vercel.json`).
2. Configure **Frontend (`VITE_*`)** env vars: `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_API_BASE_URL=/api/v1`.
3. Configure **Server-only** env vars: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWKS_URL`, `AI_INFERENCE_MODE` (`demo` or `yolo`), `AI_INFERENCE_SERVICE_URL`, `AI_INFERENCE_API_KEY`, `CORS_ORIGINS`.
4. Deploy `main` and run the verification script:
   ```powershell
   python scripts\verify_deployment.py `
     --backend-url https://<your-app>.vercel.app `
     --inference-url https://<your-inference-host> `
     --inference-key "<same-key>" `
     --check-supabase
   ```
   Add `--expect-yolo` once real trained weights are active.

---

## 3. Live 10-Minute Demonstration Script

Before presenting, generate local demo images if you do not have real airfield photos:
```powershell
.\ml\.venv\Scripts\python.exe scripts\generate_demo_samples.py
```

1. **System Honesty & Diagnostics (`/settings`, Header):** Point out the Academic Prototype notice, live `AI Mode: Demo` (or `YOLO Live`) header pill, Backend Runtime Diagnostics (`Supabase Wired`, `Inference Service` reachability), and Admin RBAC role table.
2. **Create Inspection & Direct Upload (`/inspections/new`):** Create an inspection for an airport/runway (e.g., `09L/27R`, section `Touchdown Zone`) and upload `demo_samples/runway_09L_tdz_baseline.jpg` directly to private Supabase Storage.
3. **Run Detection & Inspector Review (`/analysis`):** Trigger detection, inspect bounding boxes with zoom/pan and category filters, verify `DEMO MODE` or `YOLO` provenance, and demonstrate **Confirm / False Positive / Add Missed Defect** review actions.
4. **Severity Transparency (`/severity`):** Show the rule-based preliminary score breakdown (Category + Size + Cluster + Runway Section), demonstrate that confidence never drives severity, test an inspector override with a required rationale note, and show Admin airport criteria calibration (`is_verified_criteria`).
5. **Historical Comparison (`/comparisons`):** Create a second inspection with `demo_samples/runway_09L_tdz_followup.jpg` on a later date, run comparison, and inspect the OpenCV ORB/AKAZE + RANSAC alignment banner (`inlier_ratio`, reprojection error, and uncertainty flags) plus matched defect area deltas.
6. **PDF Report Export (`/reports`):** Generate a ReportLab PDF inspection report, show that it is stored in the private `inspection-reports` bucket, and open it via a short-lived signed URL.
7. **Analytics & History (`/`, `/inspections`, `/monitoring`):** Wrap up with the Overview KPIs, Recharts trends, Defect Log filters, and Runway Health Matrix.
