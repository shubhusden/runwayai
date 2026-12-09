# Phase 5 — Preliminary Severity Assessment

Phase 5 gives every real defect a **preliminary severity** (`low`, `medium`,
`high`, `critical`) from explicit rules that anyone can read, and a dashboard to
see where the urgent defects are. Detection confidence is never an input.

## 1. What was built

| Area | What | Where |
|---|---|---|
| Rule engine | Pure functions: score = category baseline + size points + cluster points + runway-section points, clamped 0–100, mapped to a level by cutoffs. Confidence is stripped from the input before scoring. | `backend/app/services/severity_engine.py` |
| Criteria model | Validated schema (bands ascending, last band open, every category present, `medium < high < critical`) | `backend/app/schemas/severity.py` |
| Orchestration | Criteria lookup per airport, rescoring of an image after any change, overrides, dashboard summary | `backend/app/services/severity_service.py` |
| Database | Migration `0005`: `severity_score`, `severity_factors`, `severity_criteria_version`, `severity_source`, `severity_assessed_at`, override fields; CHECKs (assessed ⇔ has source, override needs who + note, false positive ⇒ unassessed, verified ⇒ assessed); `severity_criteria` table, admin-only writes via RLS | `supabase/migrations/0005_phase5_severity.sql` |
| API | Override, reassess, criteria read/write, dashboard summary (see §3) | `backend/app/api/v1/severity.py`, `inspections.py` |
| UI | Severity badge (asterisk = preliminary), "Why this severity?" factor table with inspector override, sort by severity, "Reassess severity"; `/severity` dashboard with level tiles, Recharts stacked bars by category and by inspection, priority table, criteria transparency tables and admin editor; Overview tile | `frontend/src/components/Severity*.tsx`, `frontend/src/pages/SeverityDashboardPage.tsx` |

## 2. Default criteria (`default-prelim-v1`)

Cutoffs: **low** < 30 ≤ **medium** < 55 ≤ **high** < 80 ≤ **critical**.

| Category | Base | Size metric | Size points | Cluster points |
|---|---|---|---|---|
| FOD | 55 | box area / frame | <0.2%: 0 · <1%: +10 · <4%: +20 · ≥4%: +30 | ≥3: +10 |
| Pothole / deterioration | 40 | box area / frame | <0.5%: 0 · <2%: +10 · <6%: +20 · ≥6%: +30 | ≥3: +5 · ≥5: +10 |
| Standing water | 30 | box area / frame | <2%: 0 · <8%: +10 · <20%: +20 · ≥20%: +25 | ≥3: +5 |
| Surface crack | 15 | longest side / frame side | <15%: 0 · <35%: +10 · <60%: +20 · ≥60%: +30 | ≥3: +10 · ≥6: +15 |
| Marking deterioration | 10 | longest side / frame side | <25%: 0 · <50%: +10 · ≥50%: +20 | — |

Runway section keywords (case-insensitive, highest match wins): touchdown/tdz
+10, centreline/centerline +10, threshold +5, shoulder/blast pad/overrun/stopway −10.

Cracks and markings use the **longest side** because a thin diagonal crack has a
tiny box area but can cross the whole frame.

These numbers were chosen by the team for the prototype. They are **not** an
aviation standard and sizes are relative to the photo (no ground sample
distance calibration), so every result from them is shown as
**Preliminary / Unverified** (`is_verified_criteria = false`, asterisk in the UI).

## 3. API (Phase 5 additions)

| Method & path | Who | Purpose |
|---|---|---|
| `PATCH /api/v1/inspections/{id}/defects/{defect_id}/severity` | owner / admin | `{"severity": "high", "note": "..."}` sets an inspector level (note required); `{"severity": null}` returns to the rules |
| `POST /api/v1/inspections/{id}/severity/reassess` | owner / admin | Rescore all defects with the criteria now in force; overrides are kept |
| `GET /api/v1/severity/criteria?airport_id=` | any signed-in user | The exact criteria in force, verified or not |
| `PUT /api/v1/severity/criteria/{airport_id}` | admin | Save airport criteria; with `approval_reference` the results become verified |
| `DELETE /api/v1/severity/criteria/{airport_id}` | admin | Fall back to the defaults |
| `GET /api/v1/severity/summary` | any signed-in user | Counts by level, category and inspection, priority list; filters `inspection_id`, `airport_id`, `runway_id`, `date_from`, `date_to`, `include_demo` |

Severity is also recomputed automatically when an image is analysed, a
detection is confirmed / rejected / un-reviewed, a missed box is added or
removed (clusters change), and when an inspection's runway section is edited.

## 4. Honesty rules

* Confidence never feeds severity (tested: three confidences, identical results).
* False positives have no severity (database CHECK) and do not count toward clusters.
* Demo detections are scored so the pipeline can be shown end to end, but stay
  labelled DEMO, are excluded from the dashboard by default and cannot be overridden.
* An override keeps the rule score and factors visible next to the inspector's level and reason.
* "Verified" only means an admin tied the airport's thresholds to a named
  operator standard. It is still decision support, not a safety determination.

## 5. Setup steps

1. Apply `supabase/migrations/0005_phase5_severity.sql` (after `0004`).
2. Redeploy backend + frontend. No inference-service change.
3. Existing detections are `unassessed` until you open each inspection's
   analysis page and press **Reassess severity** (or re-run analysis).

## 6. Known limits

* No physical units: a 1% box means different sizes at different camera heights.
  Phase 8 alignment / a calibrated GSD would allow real dimensions.
* Clustering counts defects per photo, not per runway area.
* Criteria are edited as JSON by admins; the schema rejects invalid shapes, but
  choosing good numbers is the airport's job.
