# RunwayAI — Technical Architecture (Vercel + Supabase)

**PRD Version:** 2.0  
**License:** GNU AGPL-3.0  
**Deployment Stack:** Vercel (Frontend + FastAPI Serverless) + Supabase (PostgreSQL, Auth, Private Storage) + Independent YOLO Inference Service

---

## 1. High-Level System Architecture

RunwayAI is built around a decoupled, serverless-first cloud architecture tailored for **Vercel**, **Supabase**, and **GitHub**, without Docker or Docker Compose:

```text
+-----------------------------------------------------------------------------+
|                        User Browser (React + TypeScript)                    |
|                Tailwind CSS · Recharts · @supabase/supabase-js              |
+------------------+----------------------------------+-----------------------+
                   |                                  |
   Auth / Direct   |                                  | HTTPS REST JSON
   Storage Upload  | (JWT + Signed URLs)              | (Authorization: Bearer <JWT>)
                   v                                  v
+--------------------------------------+   +----------------------------------+
|           Supabase Platform          |   |   Vercel Serverless Functions    |
|  - Supabase Auth (Sign up, Login,    |   |        (api/index.py ->         |
|    Password Recovery, JWT/JWKS)      |<--|     backend/app/main.py FastAPI) |
|  - PostgreSQL 15 + Row Level Security|   |  - JWT verification & RBAC       |
|  - Private Storage Buckets:          |   |  - Inspection & Airport CRUD     |
|    * inspection-originals            |   |  - Upload validation & signing   |
|    * inspection-annotated            |   |  - Severity & comparison logic   |
|    * inspection-reports              |   |  - ReportLab PDF generation      |
+--------------------------------------+   +-----------------+----------------+
                                                             |
                                             HTTPS Inference | Request
                                             (Signed Image   | URL)
                                                             v
                                           +----------------------------------+
                                           | Independent AI Inference Service |
                                           |         (ml/inference/)          |
                                           |  - OpenCV Preprocessing          |
                                           |  - PyTorch + Ultralytics YOLO    |
                                           |  - Explicit Demo Fallback Mode   |
                                           +----------------------------------+
```

---

## 2. Why This Split Exists (Vercel + Supabase Constraints)

1. **Direct Browser-to-Supabase Uploads:** Vercel Functions have strict request payload limits (4.5 MB on standard plans). Uploading high-resolution runway imagery (up to 25 MB) directly from the browser to Supabase's private `inspection-originals` bucket via `@supabase/supabase-js` avoids Vercel payload bottlenecks while enforcing bucket MIME/size rules and `storage.objects` RLS.
2. **Independent YOLO Inference Service:** PyTorch + Ultralytics YOLO + OpenCV exceed Vercel's 250 MB serverless bundle size limit and require sustained CPU/GPU memory. Keeping `ml/inference/` as an independent HTTP service ensures model capability is never compromised to fit serverless limits. The FastAPI backend passes short-lived signed image URLs to the inference service (or falls back to a clearly labeled `demo` mode when configured).
3. **Private Buckets + Signed URLs:** No inspection images or PDF reports are publicly readable. Access uses short-lived signed URLs after verifying Supabase JWT authentication and Row Level Security.

---

## 3. Repository Structure

```text
RunwayAI/
├── api/                         # Vercel Python serverless entrypoint (Phase 2)
├── backend/                     # Modular FastAPI application (Phase 2+)
│   ├── app/
│   │   ├── api/v1/              # Versioned REST routers (health, auth, inspections, etc.)
│   │   ├── core/                # Settings, Supabase JWT verification, exceptions
│   │   ├── integrations/        # Supabase REST/Storage & AI inference clients
│   │   ├── schemas/             # Pydantic v2 request/response contracts
│   │   └── services/            # Business logic (inspections, uploads, severity, PDFs)
│   └── tests/                   # Pytest unit & API integration tests
├── frontend/                    # React + TypeScript + Tailwind + Recharts SPA (Phase 2+)
│   └── src/
│       ├── components/          # Reusable aviation UI components
│       ├── hooks/               # Auth & data hooks
│       ├── layouts/             # Operations AppShell
│       ├── pages/               # 8 navigation views + Auth/Password Recovery
│       ├── services/            # Supabase client & FastAPI REST client
│       └── types/               # TypeScript contracts
├── ml/                          # Independent AI/ML workspace
│   ├── datasets/                # Dataset manifests, validation & split scripts (Phase 2)
│   ├── training/                # Ultralytics YOLO training scripts (Phase 3+)
│   ├── inference/               # Standalone OpenCV + YOLO HTTP service (Phase 3+)
│   ├── evaluation/              # mAP, Precision, Recall, F1, latency reporting (Phase 9)
│   └── models/                  # Local/untracked model weights (.gitignored)
├── supabase/
│   ├── config.toml              # Supabase project settings
│   └── migrations/              # PostgreSQL schema, triggers, RLS, and storage buckets
├── docs/                        # Architecture, research, UI wireframes, deployment guides
├── vercel.json                  # Vercel build, SPA fallback, Python API routing & headers
├── requirements.txt             # Root Vercel Python dependencies (lightweight, no torch)
├── LICENSE                      # GNU AGPL-3.0
└── README.md
```

---

## 4. Database Schema Overview (`supabase/migrations/`)

1. `profiles` — User profile and role (`inspector`, `admin`, `researcher`, `viewer`), auto-provisioned from `auth.users` via `handle_new_user()`.
2. `airports` — Airport name, optional IATA/ICAO code, location.
3. `runways` — Runway identifier, length, width per airport (`UNIQUE(airport_id, runway_identifier)`).
4. `inspections` — Inspection metadata (`user_id`, `airport_id`, `runway_id`, `inspection_date`, `runway_section`, `notes`, `status`).
5. `inspection_images` — Private storage paths for original & annotated images, dimensions, size, inference mode (`demo` | `yolo`), model version.
6. `defects` — Category (`surface_crack`, `pothole_deterioration`, `fod`, `standing_water`, `marking_deterioration`), `confidence_score`, `bounding_box` (JSONB), `severity` (`critical`, `high`, `medium`, `low`), `measured_dimensions` (JSONB), `is_verified_criteria`, `severity_rationale`.
7. `inspection_comparisons` — Paired `previous_inspection_id` and `current_inspection_id` with structured alignment/delta JSONB results.
8. `reports` — ReportLab PDF storage paths in `inspection-reports` bucket.

---

## 5. Non-Negotiable Engineering & Safety Rules

1. **No Fabricated Detections:** Hardcoded mock predictions are never presented as real AI model outputs. Demo mode is visibly labeled across API payloads, UI badges, and PDF reports.
2. **Confidence != Severity:** YOLO confidence measures visual pattern certainty, never operational risk. Severity is derived from explicit criteria (category, relative bounding area, density, section context) and labeled **Preliminary / Unverified** when calibrated aviation standards are absent.
3. **No Invented Physical Measurements:** Without Ground Sample Distance (GSD) calibration, dimensions remain in pixel/area-percentage coordinates.
4. **Honest Historical Comparisons:** Cross-date comparisons explicitly evaluate alignment quality (ORB/AKAZE + RANSAC inlier ratio) and flag camera angle, perspective, or illumination uncertainty.
5. **Credential Hygiene:** `SUPABASE_SERVICE_ROLE_KEY` is strictly server-side (Vercel env vars) and never exposed to `VITE_*` frontend code.
