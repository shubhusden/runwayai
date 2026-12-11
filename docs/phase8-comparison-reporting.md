# Phase 8 — Reporting & Historical Comparison

Phase 8 delivers cross-date historical inspection comparison (with OpenCV
alignment validation and explicit uncertainty reporting) and aviation-styled
ReportLab PDF reports stored in private Supabase Storage.

## 1. What was built

| Area | What | Where |
|---|---|---|
| OpenCV alignment (`ml/`) | ORB / AKAZE (with SIFT fallback on OpenCV 5.x) + Lowe's ratio test + RANSAC homography estimation, luminance delta, homography sanity checks, bounding-box projection, and explicit `aligned` / `uncertain` / `unreliable` uncertainty notices; exposed via `POST /v1/compare`. | `ml/runway_cv/comparison.py`, `ml/inference/app.py` |
| Backend comparison service & API | Greedy same-category IoU matching for projected boxes, relative area & severity progression (`worsened` / `stable` / `improved`), category count & area-share deltas, graceful `"unavailable"` mode if inference service is not configured, and `GET/POST/DELETE /api/v1/comparisons`. | `backend/app/services/comparison_service.py`, `backend/app/api/v1/comparisons.py`, `backend/app/schemas/comparison.py` |
| ReportLab PDF builder & Reports API | Aviation-styled PDF report (Academic Prototype notice, DEMO mode banner when applicable, metadata, severity summary, embedded preview imagery, and detailed defect ledger) uploaded to `inspection-reports` private bucket; `GET/POST/DELETE /api/v1/reports` and `GET /api/v1/reports/{id}/download`. | `backend/app/services/pdf_builder.py`, `backend/app/services/report_service.py`, `backend/app/api/v1/reports.py` |
| Storage migration | Migration `0007`: adds owner/admin insert & update policies on `storage.objects` for the private `inspection-reports` bucket. | `supabase/migrations/0007_phase8_reports_storage.sql` |
| Frontend pages | Replaced the Phase 8 placeholders on `/comparisons` and `/reports` with full `ComparisonsPage` (alignment banner, side-by-side imagery, matched pairs, category deltas, archive) and `ReportsPage` (PDF generator + signed URL archive). | `frontend/src/pages/ComparisonsPage.tsx`, `frontend/src/pages/ReportsPage.tsx`, `frontend/src/App.tsx` |

## 2. Setup steps

1. Apply `supabase/migrations/0007_phase8_reports_storage.sql` (after `0006`).
2. Redeploy/restart backend (installs `reportlab`), `ml/inference` (exposes `/v1/compare`), and frontend.
