# Phase 6 — Backend & Database Integration

Phase 6 completes the REST surface, persistent inspection/defect history queries,
signed URL lifecycle management, and end-to-end RBAC enforcement across FastAPI,
Supabase PostgreSQL/Storage, and the React UI.

## 1. What was added / updated

| Area | What | Where |
|---|---|---|
| Airport & Runway CRUD | Added `GET/PATCH/DELETE /api/v1/airports/{airport_id}` and `PATCH/DELETE /api/v1/airports/{airport_id}/runways/{runway_id}` with creator/admin & admin-only RBAC; allowed `(airport_id + runway_identifier)` when creating inspections; wired runway creation and admin deletion into Runway Monitoring. | `backend/app/api/v1/airports.py`, `backend/app/schemas/inspection.py`, `frontend/src/pages/RunwayMonitoringPage.tsx` |
| Persistent defect & inspection history | Added `GET /api/v1/defects` (filterable by `inspection_id`, `airport_id`, `runway_id`, `defect_category`, `severity`, `review_status`, `detection_source`, `date_from`, `date_to`, `include_demo`, with `limit`/`offset` pagination and embedded airport/runway context) and `GET /api/v1/defects/{defect_id}`. Added `mine_only`, `limit`/`offset`, `defect_count`, and `critical_high_count` to `GET /api/v1/inspections`. | `backend/app/api/v1/defects.py`, `backend/app/services/defect_service.py`, `backend/app/api/v1/inspections.py`, `frontend/src/pages/InspectionHistoryPage.tsx` |
| Signed URL lifecycle | Added `signed_url_expires_at` on image payloads, `POST /api/v1/inspections/{id}/images/{image_id}/signed-urls` to mint fresh short-lived URLs on demand, and automatic `onError` URL refresh in `InspectionDetailPage` and `DefectAnalysisPage`. Inspection deletion also cleans up any stored report objects. | `backend/app/services/inspection_service.py`, `frontend/src/pages/InspectionDetailPage.tsx`, `frontend/src/pages/DefectAnalysisPage.tsx` |
| RBAC & operator management | Added centralized `require_writer` / `require_admin` role guards, `GET /api/v1/auth/users` and `PATCH /api/v1/auth/users/{user_id}/role` (admin-only, self-demotion prevented), and an Operator Role Management table in Settings for admins. | `backend/app/core/security.py`, `backend/app/api/v1/auth.py`, `frontend/src/pages/SettingsPage.tsx` |
| Database & storage migration | Migration `0006`: adds history indexes (`idx_inspections_user_date`, `idx_defects_created_at`, `idx_defects_live_severity`) and aligns private `storage.objects` `SELECT` RLS with inspection visibility. | `supabase/migrations/0006_phase6_rbac_and_history.sql` |

## 2. Setup steps

1. Apply `supabase/migrations/0006_phase6_rbac_and_history.sql` (after `0005`).
2. Redeploy or restart backend + frontend.
