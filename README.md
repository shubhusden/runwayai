# RunwayAI — AI-Powered Runway Inspection & Defect Monitoring System

> **Academic Prototype Notice:** RunwayAI is an open-source academic prototype and decision-support system. It is **not** a certified aviation inspection authority and must never be used independently to determine runway operational safety. All automated detections and preliminary severity assessments require qualified human verification.

RunwayAI is a cloud-native, AI-powered airport runway inspection platform built on **Vercel**, **Supabase**, **FastAPI**, **React**, and **Ultralytics YOLO**.

---

## Key Capabilities

- **Authentication & RBAC (Supabase Auth):** Registration, login, logout, password recovery, user profiles, protected routes, and role-based permissions (`inspector`, `admin`, `researcher`, `viewer`).
- **Inspection Management & Direct Storage Uploads:** Airport/runway metadata management and direct browser-to-Supabase private bucket uploads with signed URLs.
- **Modular Computer Vision Pipeline (`ml/`):** OpenCV preprocessing and Ultralytics YOLO + PyTorch defect detection for **Surface Cracks**, **Potholes & Surface Deterioration**, and **Foreign Object Debris (FOD)** plus **Standing Water** and **Runway Marking Deterioration** (Phase 4), plus an explicitly labeled demonstration mode when trained weights are absent.
- **Preliminary Severity Assessment:** Rule-based severity (`Critical`, `High`, `Medium`, `Low`) strictly decoupled from model detection confidence: category baseline, size relative to the photo, clustering and runway section, with every factor shown, inspector overrides and admin-approved per-airport criteria (Phase 5, `/severity` dashboard).
- **Historical Inspection Comparison:** Cross-date comparison for the same runway section with OpenCV image alignment validation and explicit uncertainty reporting.
- **Automated PDF Reports:** Aviation-styled inspection reports generated with Python ReportLab and stored in private Supabase Storage.

---

## Technology Stack

- **Frontend:** React, TypeScript, Tailwind CSS, Recharts (`@supabase/supabase-js`)
- **Backend API:** Python, FastAPI, Pydantic (Vercel Native Python Runtime)
- **AI / Computer Vision:** Ultralytics YOLO, PyTorch, OpenCV (Independent Inference Service)
- **Database, Auth & Storage:** Supabase (PostgreSQL + RLS, Supabase Auth, Private Storage Buckets)
- **PDF Reporting:** Python ReportLab
- **Hosting & CI/CD:** Vercel + GitHub *(No Docker or Docker Compose)*
- **License:** GNU AGPL-3.0

---

## Local Development (Without Docker)

1. Copy `.env.example` to `.env` (for backend) and `frontend/.env.local` (for Vite `VITE_*` variables), then fill in your Supabase project keys.
2. Apply `supabase/migrations/0001_initial_schema.sql` through `0007_phase8_reports_storage.sql` to your Supabase project.
3. **Run FastAPI backend:**
   ```powershell
   cd backend
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```
4. **Run React frontend:**
   ```powershell
   cd frontend
   npm.cmd run dev
   ```
5. **Run verification checks:**
   - Backend tests: `cd backend && .\.venv\Scripts\python.exe -m pytest -v`
   - ML tests: `cd ml && .\.venv\Scripts\python.exe -m pytest -v`
   - Frontend tests & build: `cd frontend && npm.cmd run test && npm.cmd run build`

---

## Development Status

Current milestone: **Phase 10 Completed — Deployment Tooling, CI & Demonstration Pack** (ready for cloud provisioning on Vercel + Supabase + Modal/Render and trained YOLO weights)  
See [docs/phase-tracker.md](docs/phase-tracker.md) for the 10-phase roadmap.

---

## Documentation

- [Technical Architecture](docs/architecture.md)
- [Research & ML Strategy](docs/research-and-ml-strategy.md)
- [UI & Design System Wireframes](docs/ui-design-plan.md)
- [Vercel + Supabase Setup & Deployment Guide](docs/deployment-vercel-supabase.md)
- [Phase 10 Deployment & Demonstration Guide](docs/phase10-deployment-demonstration.md) · [Final Presentation Outline](docs/final-presentation.md)
- [Development Phase Tracker](docs/phase-tracker.md)
- [Inference Service](ml/inference/README.md) · [Inference Hosting (`ml/deploy/`)](ml/deploy/README.md) · [YOLO Training & Evaluation](ml/training/README.md)
- [Third-Party Notices](THIRD_PARTY_NOTICES.md)

---

## License

Licensed under the **GNU Affero General Public License v3.0 (GNU AGPL-3.0)** — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
