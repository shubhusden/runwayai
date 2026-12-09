# RunwayAI — Research & ML Strategy

## 1. Problem Domain & Academic Scope

Airport runway surface inspections protect aircraft against Foreign Object Debris (FOD), pavement cracking, spalling, and potholes during high-speed takeoff and landing operations. Manual visual walks or vehicle patrols are time-consuming, subjective across personnel, and hard to audit longitudinally across months.

RunwayAI addresses this as an **academic engineering prototype and decision-support platform**—not a certified aviation inspection authority. All automated outputs require qualified human verification.

---

## 2. Defect Taxonomy

### Initial Phase Target Categories (Phase 2–3)
| Key | Display Name | Visual Characteristics | Typical Runway Risk |
|---|---|---|---|
| `surface_crack` | Surface Cracks | Linear, alligator, or longitudinal/transverse pavement fissures | Water ingress, freeze-thaw spalling, edge raveling |
| `pothole_deterioration` | Potholes & Surface Deterioration | Localized depressions, aggregate loss, spalled asphalt/concrete | Tire/landing-gear impact, secondary FOD generation |
| `fod` | Foreign Object Debris (FOD) | Loose metallic hardware, rubber fragments, stones, plastic debris | Engine ingestion, tire cuts, airframe strikes |

### Expansion Categories (added in Phase 4, YOLO ids 3 and 4)
| Key | Display Name | Notes |
|---|---|---|
| `standing_water` | Standing Water | Specular ponding / drainage failure risking hydroplaning |
| `marking_deterioration` | Runway Marking Deterioration | Faded, peeled, or rubber-obscured centerline/threshold markings |

---

## 3. Dataset Research & Curation Plan (Executed in Phase 2+)

Because no single public open-source dataset covers all airport runway defect classes equally, RunwayAI adopts a **multi-source YOLO-format curation strategy** managed via `ml/datasets/`:

1. **Surface Cracks & Potholes:** Public pavement distress datasets (e.g., RDD2022, Crack500, DeepCrack, and open-licensed asphalt/concrete crack-pothole collections) normalized to YOLO bounding-box format (`class_id cx cy w h`).
2. **Foreign Object Debris (FOD):** Public airfield FOD object detection datasets (e.g., FOD-A airfield debris imagery and open Roboflow FOD benchmarks, after license verification).
3. **Dataset Hygiene & Splitting:**
   - Deterministic `train` (70%) / `val` (15%) / `test` (15%) splits grouped by source sequence where applicable to avoid frame leakage across splits.
   - Integrity checks: valid image decode via OpenCV/Pillow, normalized `[0, 1]` bounding boxes, zero-area box removal, and class balance reporting.

---

## 4. Computer Vision Pipeline Design

### 4.1 OpenCV Preprocessing (`ml/inference/`)
1. Magic-byte & decode validation (reject corrupt or unsupported files).
2. EXIF orientation normalization so portrait/rotated field photos align properly.
3. Resolution inspection & optional letterbox resizing matching YOLO input (`640x640` or `1280x1280` for small FOD detection).
4. Optional illumination normalization (CLAHE on luminance channel) evaluated cleanly against raw RGB during Phase 3/4 experiments.

### 4.2 Detector Architecture (Ultralytics YOLO + PyTorch)
- Model family: Ultralytics YOLOv8 / YOLO11 (`n`/`s` baseline for fast inference, `m` evaluated if hardware allows).
- Pluggable `BaseDefectDetector` interface:
  - `YoloDefectDetector`: Loads trained `.pt` weights via Ultralytics, runs inference, returns normalized bounding boxes (`x1, y1, x2, y2`), pixel area, class label, and confidence score.
  - `DemoDefectDetector`: Deterministic or heuristic fallback **explicitly tagged** `inference_mode: "demo"` whenever `AI_INFERENCE_MODE=demo` or trained weights are not loaded. Never misrepresented as trained AI predictions.

### 4.3 Preliminary Severity Assessment Strategy (Phase 5)
- **Strict Rule:** Detection `confidence_score` is **never** mapped to `severity`.
- Severity (`critical`, `high`, `medium`, `low`) is computed from explicit, inspectable criteria:
  - Defect category baseline priority (e.g., loose FOD on an active runway section vs. hairline surface crack).
  - Normalized defect area ratio (`bbox_area / image_area`) and cluster density within the frame.
  - Explicit operator/airport threshold overrides when configured; otherwise marked `is_verified_criteria = false` (**Preliminary / Unverified**).

### 4.4 Historical Comparison & Alignment Strategy (Phase 8)
- Runway photos taken on different dates vary in camera pitch, lateral offset, focal length, and sun angle.
- Pipeline: OpenCV feature extraction (ORB / AKAZE) + Lowe's ratio test + RANSAC homography estimation.
- Outputs include an **alignment confidence / inlier ratio**. If alignment quality falls below threshold, RunwayAI warns the operator that bounding-box IoU matching cannot confirm physical 1:1 defect identity.
