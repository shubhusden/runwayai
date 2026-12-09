# Phase 4 — Advanced Defect Detection

Phase 4 widens the taxonomy, adds the tools to make the detector more accurate,
and lets inspectors measure how accurate it really is on their own imagery.
Nothing here needs Docker: local development stays venv + npm against Supabase.

## 1. What changed

| Area | Change | Where |
|---|---|---|
| Taxonomy | `standing_water` (id 3) and `marking_deterioration` (id 4) appended; Phase 3 ids and weights unchanged; aliases for common dataset labels (puddle, RDD `D43`/`D44`, worn/faded marking, rubber deposit) | `ml/runway_cv/taxonomy.py`, `ml/datasets/data.yaml` |
| Dataset prep | `raw/<source>/images` layout, collision-free output names (fixes the same-filename overwrite), shared-stem clash reported, per-source counts, warning for classes with no labels | `ml/datasets/prepare_dataset.py` |
| Accuracy tuning | Per-class confidence thresholds (tuned on val, stored in the weights sidecar, env override), tiled inference + class-wise NMS for small FOD, TTA, minimum box size, detection cap | `ml/runway_cv/postprocess.py`, `ml/runway_cv/detectors/yolo.py` |
| Training | `runway` augmentation preset, cosine LR, cache, freeze, resume; preset recorded in the sidecar | `ml/training/` |
| Offline FP/FN analysis | Typed errors, recall by object size, class confusion, exact per-class threshold sweep, annotated worst-case images, CSV | `ml/evaluation/matching.py`, `ml/evaluation/error_analysis.py` |
| Demo mode | Labelled heuristic stand-ins for the two new categories (`demo-heuristic-v2`) so the UI can be exercised; still never a model result | `ml/runway_cv/detectors/demo.py` |
| Database | Migration `0004`: `detection_source` (model / demo / manual), `review_status`, reviewer fields, `analysis_params`; CHECKs keep demo and manual rows honest | `supabase/migrations/0004_phase4_defect_review.sql` |
| API | Review a detection, add / remove a missed-defect box, field quality summary | `backend/app/services/review_service.py` |
| UI | `/analysis`: zoom/pan canvas with numbered boxes, category / review / confidence filters, inspector panel with Confirm / False positive, "Mark missed defect" drawing, FP/FN chart and table | `frontend/src/pages/DefectAnalysisPage.tsx` |

## 2. Two kinds of FP/FN analysis

1. **Offline (benchmark).** `error_analysis.py` on the labelled val/test split.
   This is the reference: ground truth exists for every box. Tune thresholds on
   **val**, report on **test**.
2. **Field review (in the app).** Inspectors confirm or reject detections and
   draw boxes the model missed. `GET /api/v1/analysis/quality` turns that into
   per-category precision and recall *estimates*. They only cover what was
   reviewed, and recall counts only misses an inspector noticed, so treat them
   as a sanity check on real airport imagery, not as metrics for a report.

Demo output is excluded from field statistics by default and cannot be
reviewed in the UI.

## 3. API (Phase 4 additions)

| Method | Path | Who |
|---|---|---|
| `PATCH` | `/api/v1/inspections/{id}/defects/{defect_id}/review` body `{review_status, review_note?}` | owner or admin |
| `POST` | `/api/v1/inspections/{id}/images/{image_id}/defects` body `{defect_category, x1_norm, y1_norm, x2_norm, y2_norm, review_note?}` | owner or admin; image must be analysed |
| `DELETE` | `/api/v1/inspections/{id}/defects/{defect_id}` (manual boxes only) | owner or admin |
| `GET` | `/api/v1/analysis/quality?inspection_id=&model_version=&include_demo=` | any signed-in user |

Re-running AI analysis on an image replaces the detector rows (and their
reviews, which judged the previous output) but keeps manual missed-defect boxes.

## 4. Suggested accuracy workflow (RTX 3050 6 GB)

```powershell
python ml\datasets\prepare_dataset.py --raw-dir ml\datasets\raw --out-dir ml\datasets\processed
python ml\training\train.py --model yolo11n.pt --epochs 100 --imgsz 640 --device 0
python ml\evaluation\error_analysis.py --split val --device 0 --tune-thresholds --min-recall fod=0.8
python ml\evaluation\error_analysis.py --split val --device 0 --tile-size 640   # does tiling help small FOD?
python ml\evaluation\error_analysis.py --split test --device 0 --save-examples 25
```

Look at `fp_types` / `fn_types` before changing anything: many `background`
FPs call for more negative (defect-free) images; many `small` misses call for
`--imgsz 1280` or tiling; `class_confusion` between pothole and crack calls for
clearer labelling rules.

## 5. Setup steps

1. Apply `supabase/migrations/0004_phase4_defect_review.sql` (after `0003`).
2. Restart the inference service (new env vars are optional; see `ml/inference/README.md`).
3. Redeploy backend + frontend.

## 6. Known limits

* No model can detect the two new classes until labelled images exist for them;
  public data is scarce, so expect to annotate your own photos.
* Boxes are axis-aligned; long diagonal cracks and markings get loose boxes.
  Segmentation is out of scope for the prototype.
* Severity was `unassessed` in Phase 4; Phase 5 scores it (see `docs/phase5-severity-assessment.md`).
