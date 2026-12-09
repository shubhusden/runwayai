# RunwayAI — Development Phase Tracker (PRD v2.0)

| Phase | Scope | Status | Notes |
|---|---|---|---|
| **Phase 1** | Research & Architecture | **Completed** | Research & ML strategy, Vercel + Supabase architecture, 8-table PostgreSQL schema + RLS + private storage buckets, UI wireframes, GNU AGPL-3.0 `LICENSE`, repo & Vercel config |
| **Phase 2** | Dataset & Application Foundation | **Completed** | YOLO dataset validation/split CLI & tests (`ml/datasets/`), Vercel FastAPI backend (`api/index.py`, `backend/`), Supabase Auth + RBAC + direct browser-to-Supabase upload, React aviation UI |
| **Phase 3** | Initial AI Model Development | **Completed (awaiting dataset/weights)** | OpenCV preprocessing (`ml/runway_cv`), pluggable detector interface with YOLO + labelled demo providers, independent inference API (`ml/inference`), YOLO train/evaluate/export scripts, backend analyze endpoint persisting detections (migration `0003`), detection overlay UI. First real model needs a curated dataset. |
| **Phase 4** | Advanced Defect Detection | **Completed (awaiting labelled data for new classes)** | `standing_water` (3) & `marking_deterioration` (4) appended to the taxonomy without shifting Phase 3 ids; multi-source dataset prep with collision-free names; per-class tuned thresholds, tiled small-object (FOD) inference, TTA, runway augmentation preset; offline FP/FN error analysis + exact threshold sweep (`ml/evaluation/error_analysis.py`); migration `0004` + review API (confirm / false positive / missed-defect boxes) + field quality summary; `/analysis` zoom/pan bbox canvas, category filters, FP/FN chart. See `docs/phase4-advanced-detection.md`. |
| **Phase 5** | Severity Assessment | Pending | Rule-based preliminary severity scoring decoupled from confidence, explicit threshold transparency, severity dashboard |
| **Phase 6** | Backend & Database Integration | Pending | Complete REST endpoints, persistent PostgreSQL inspection/defect history, signed URL lifecycle, RBAC |
| **Phase 7** | Runway Inspection Dashboard | Pending | Complete Recharts analytics dashboard, inspection history search/filters, responsive aviation UI |
| **Phase 8** | Reporting & Historical Comparison | Pending | OpenCV alignment & uncertainty check, defect matching & dimension deltas, ReportLab PDFs in Supabase Storage |
| **Phase 9** | Testing & Optimization | Pending | Precision/Recall/F1/mAP benchmarks, pytest + frontend tests, RLS/database tests, inference optimization |
| **Phase 10** | Deployment & Demonstration | Pending | Final trained weights, production Vercel + Supabase + inference service deployment, docs & final presentation |
