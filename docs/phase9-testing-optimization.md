# Phase 9 — Testing & Optimization

Phase 9 adds automated frontend unit/component tests, database/RLS/RBAC
verification, inference latency & accuracy benchmarking, and inference
optimizations for batched tiling and GPU half precision.

## 1. What was built

| Area | What | Where |
|---|---|---|
| Inference optimizations | Batched tiled inference (`_predict_batch`) so full frame + tiles run in one model pass when supported; optional FP16 half precision (`YOLO_HALF=true`, ignored on CPU); startup `warmup()` in `ml/inference/app.py` for YOLO mode. | `ml/runway_cv/detectors/yolo.py`, `ml/runway_cv/detectors/factory.py`, `ml/inference/app.py` |
| Latency & accuracy benchmark | Unified benchmark script running multi-resolution latency/throughput sweeps (`640x480`, `1280x720`, `1920x1080`) plus Precision/Recall/F1/mAP@0.5/mAP@0.5:0.95 test-split evaluation when weights and dataset exist. | `ml/evaluation/benchmark.py`, `ml/tests/test_benchmark.py` |
| RLS, DB & RBAC tests | Migration audit tests verifying RLS enablement across all 9 tables, private bucket policies, DB `CHECK` invariants (demo/manual/severity/comparison), privilege-escalation guards, and parameterized writer RBAC matrix across all roles. | `backend/tests/test_rls_and_migrations.py` |
| Frontend Vitest suite | Added Vitest + React Testing Library + jsdom (`npm run test`) covering `SeverityBadge` honesty markers, `DemoBanner`, `CategoryFilter` & `applyFilter`, `AirportRunwaySelects`, `RoleBadge`, and `StatusBadge`. | `frontend/vitest.config.ts`, `frontend/src/test/components.test.tsx`, `frontend/package.json` |

## 2. Running all checks

```powershell
# Backend (52 tests)
cd backend && .\.venv\Scripts\python.exe -m pytest -v

# ML pipeline, alignment & benchmarks (65 tests)
cd ml && .\.venv\Scripts\python.exe -m pytest -v

# Frontend unit tests + TypeScript + Vite build
cd frontend && npm.cmd run test && npm.cmd run build

# Multi-resolution latency benchmark
python ml\evaluation\benchmark.py --runs 5
```
