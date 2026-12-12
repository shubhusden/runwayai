# RunwayAI — Final Project Presentation Outline

**Project:** RunwayAI — AI-Powered Runway Inspection & Defect Monitoring System  
**License:** GNU AGPL-3.0  
**Scope:** Academic Prototype & Decision-Support Platform (Not a certified aviation authority)

---

## Slide 1 — Title & Problem Statement
- **Problem:** Manual FOD walks and visual runway patrols are slow, subjective, and difficult to audit longitudinally across months.
- **Goal:** Provide a cloud-native, inspectable decision-support tool for cataloging runway imagery, detecting surface defects, assessing preliminary severity, tracking cross-date progression, and exporting audit-ready PDF reports.
- **Safety Boundary:** Decision-support only — all automated detections and preliminary severities require qualified human verification.

## Slide 2 — Engineering Principles & Honesty Guarantees
1. **No Fabricated Detections:** When trained weights are absent, the pipeline runs an explicitly labeled `DEMO MODE` (banner on image, `is_demo=true`, `confidence=null`). Production `AI_INFERENCE_MODE=yolo` refuses demo output.
2. **Confidence != Severity:** Model confidence measures visual pattern certainty, never operational risk. Severity is computed by a transparent rule engine.
3. **No Invented Physical Units:** Without Ground Sample Distance (GSD) calibration, defect sizes remain in normalized pixel/area ratios.
4. **Honest Historical Comparisons:** Cross-date matches explicitly report RANSAC alignment quality and warn operators when alignment is uncertain or unreliable.

## Slide 3 — Cloud-Native Architecture (Zero Docker)
- **Frontend:** React 18 + TypeScript + Tailwind CSS + Recharts (route-split SPA on Vercel).
- **Backend API:** FastAPI on Vercel Python Serverless Runtime (`api/index.py` -> `backend/app/main.py`).
- **Database, Auth & Storage:** Supabase PostgreSQL (9 tables with RLS), Supabase Auth (JWT/JWKS), and 3 private buckets (`inspection-originals`, `inspection-annotated`, `inspection-reports`) accessed via short-lived signed URLs.
- **Independent Inference Service (`ml/inference/`):** Standalone Python FastAPI service hosting OpenCV + PyTorch + Ultralytics YOLO (bypassing Vercel's 250 MB serverless limit), deployed natively via Modal, Render, or Linux `systemd`.

## Slide 4 — Database Security & RBAC
- 7 versioned SQL migrations (`0001`–`0007`) across 9 tables (`profiles`, `airports`, `runways`, `inspections`, `inspection_images`, `defects`, `inspection_comparisons`, `reports`, `severity_criteria`).
- Row Level Security enabled on every table; private storage buckets enforce owner/admin access policies.
- 4 roles (`admin`, `inspector`, `researcher`, `viewer`) enforced at both FastAPI (`require_writer`, `require_admin`, JWT verification via JWKS/HS256) and PostgreSQL RLS layers.

## Slide 5 — Computer Vision & Defect Taxonomy (`ml/`)
- **5 Defect Classes:**
  - Phase 3: `surface_crack` (0), `pothole_deterioration` (1), `fod` (2)
  - Phase 4: `standing_water` (3), `marking_deterioration` (4)
- **Pipeline (`ml/runway_cv/`):** Magic-byte & decode checks, EXIF normalization, optional CLAHE, letterbox geometry, batched tiled inference (`YOLO_TILE_SIZE`, `YOLO_TILE_OVERLAP`) for small FOD, class-wise NMS, and optional FP16 (`YOLO_HALF`) + startup warmup.
- **Training & Error Analysis:** Multi-source dataset curation with collision-free naming (`ml/datasets/prepare_dataset.py`), runway-safe augmentation preset, validation-only per-class threshold tuning (`ml/evaluation/error_analysis.py`), and multi-resolution latency + mAP benchmarking (`ml/evaluation/benchmark.py`).

## Slide 6 — Inspector-in-the-Loop Quality Controls
- Every detection stores `detection_source` (`yolo`, `demo`, `manual`), `review_status` (`pending`, `confirmed`, `false_positive`), reviewer ID, and `analysis_params` for full reproducibility.
- Inspectors can confirm detections, mark false positives, or draw missed-defect boxes on the zoom/pan `/analysis` canvas.
- False positives are excluded from live defect counts, severity clustering, and quality precision calculations.

## Slide 7 — Rule-Based Preliminary Severity Engine (`Phase 5`)
- Pure deterministic scoring (`0–100` -> `low`, `medium`, `high`, `critical`) combining:
  1. **Category Baseline** (e.g., FOD & potholes prioritized over hairline cracks)
  2. **Relative Size** (area ratio or longest normalized side for linear cracks)
  3. **Same-Category Clustering** (spatial proximity density, excluding false positives)
  4. **Runway Section Context** (Touchdown Zone / Aiming Point vs. Shoulder)
- Displays full per-factor point breakdown ("Why this severity?"), supports inspector overrides with mandatory rationale notes, and allows Admin per-airport calibration (`is_verified_criteria = true`).

## Slide 8 — Historical Comparison & Uncertainty Reporting (`Phase 8`)
- Cross-date comparison for the same runway section via `POST /v1/compare`:
  - OpenCV ORB / AKAZE (with SIFT fallback) + Lowe's ratio test + RANSAC homography estimation.
  - Reports `inlier_count`, `inlier_ratio`, `reprojection_error_px`, and `luminance_delta`.
  - Classifies alignment as `aligned`, `uncertain`, or `unreliable` with explicit operator warnings.
  - Greedy same-category IoU matching computes area deltas (`worsened` / `stable` / `improved`).

## Slide 9 — Automated Aviation PDF Reporting (`Phase 8`)
- `backend/app/services/pdf_builder.py` generates multi-section ReportLab PDFs:
  - Academic Prototype notice + visible `DEMO MODE` banner when applicable.
  - Airport/runway/section metadata, severity distribution table, embedded annotated preview imagery, and full defect ledger.
- Stored privately in Supabase `inspection-reports` bucket and downloaded via short-lived signed URLs.

## Slide 10 — Operations Dashboard & Analytics (`Phase 7`)
- 9 dedicated views: Overview (`/`), New Inspection (`/inspections/new`), Inspection History & Defect Log (`/inspections`), Defect Analysis (`/analysis`), Severity Dashboard (`/severity`), Runway Monitoring (`/monitoring`), Historical Comparison (`/comparisons`), Reports (`/reports`), and Settings & Diagnostics (`/settings`).
- Powered by Recharts visualizations, cascading Airport/Runway filters, and live `/api/v1/health?deep=true` service status.

## Slide 11 — Verification, Testing & Optimization (`Phases 9–10`)
- **Automated Test Suites (run in GitHub Actions CI):**
  - Backend FastAPI + RBAC + RLS migration audit (`pytest` in `backend/tests/`)
  - ML preprocessing, tiling, alignment, error analysis & benchmark tests (`pytest` in `ml/tests/`)
  - Frontend component unit tests + TypeScript + Vite production build (`vitest` & `tsc` in `frontend/`)
- **Performance Optimizations:** Batched tiled inference, CUDA FP16 + warmup, and Vite route-level lazy loading + manual chunk splitting.

## Slide 12 — Limitations, Ethical Scope & Future Work
- **Current Limitations:** Public/curated real airfield dataset & trained YOLO weights are external user prerequisites; GSD camera calibration is required before converting pixel ratios to metric centimeters/meters.
- **Future Work:** Multi-airport GSD calibration profiles, drone/vehicle telemetry ingestion, and formal field validation studies alongside aviation maintenance teams.
