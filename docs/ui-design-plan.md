# RunwayAI — UI & Design System Plan (Phase 1 Wireframes)

## 1. Visual Design System

RunwayAI uses a high-contrast, dark-mode **Airport Operations Control Center** aesthetic:

- **Primary Canvas:** `#070D19` (Deep Operations Navy)
- **Elevated Cards / Panels:** `#0F172A` (Slate 900) and `#162033` (Surface Panel)
- **Borders / Gridlines:** `#1E293B` (Slate 800) / `#273549`
- **Primary Accent:** `#38BDF8` (Aviation Sky Blue) / `#0EA5E9`
- **Typography:** `Inter` (UI & labels) + `JetBrains Mono` (coordinates, runway IDs, confidence/area metrics)
- **Text Hierarchy:** `#F8FAFC` (Primary), `#94A3B8` (Secondary), `#64748B` (Muted)
- **Preliminary Severity Badges (Distinct from Confidence):**
  - `Critical`: `#EF4444` (Red)
  - `High`: `#F97316` (Orange)
  - `Medium`: `#F59E0B` (Amber)
  - `Low`: `#10B981` (Emerald)
- **AI Mode Indicator:** Persistent `DEMO MODE` (Amber) vs `YOLO LIVE` (Sky/Emerald) pill in the top operational header alongside the Academic Prototype disclaimer.

---

## 2. Application Shell & 8 Main Navigation Views

```text
+----------------------------------------------------------------------------------+
| [RunwayAI]  Airport Ops Telemetry   | Mode: DEMO | Academic Prototype Disclaimer |
|                                                        [User Role Badge] [Logout]|
+------------------+---------------------------------------------------------------+
| NAVIGATION       | MAIN WORKSPACE                                                |
| 1. Overview      |                                                               |
| 2. New Inspection|   Active Route Content Area                                   |
| 3. Insp. History |   (Responsive 12-column grid, Recharts telemetry,               |
| 4. Defect Analys.|    Inspection Forms, Image Dropzone, Split Comparators)       |
| 5. Runway Monit. |                                                               |
| 6. Hist. Compar. |                                                               |
| 7. Reports       |                                                               |
| 8. Settings      |                                                               |
+------------------+---------------------------------------------------------------+
```

---

## 3. Wireframes by View

### View 1: Overview (`/`)
```text
+--------------------+ +--------------------+ +--------------------+ +--------------------+
| Total Inspections  | | Total Defects      | | Critical Findings  | | High Priority      |
|        [count]     | |      [count]       | |      [count]       | |      [count]       |
+--------------------+ +--------------------+ +--------------------+ +--------------------+
[ Filters: Date Range v | Airport/Runway v | Defect Category v ]
+------------------------------------------+ +--------------------------------------------+
| Inspection Activity Over Time (Recharts) | | Defect Category Distribution (Recharts)    |
+------------------------------------------+ +--------------------------------------------+
| Recent Inspections Table (Airport · Runway · Section · Date · Status · Action -> View)   |
+------------------------------------------------------------------------------------------+
```

### View 2: New Inspection (`/inspections/new`)
```text
+---------------------------------------------------+ +------------------------------------+
| Inspection Metadata Form                          | | Direct-to-Supabase Image Uploader  |
| - Airport Name / Select + Airport Code (opt)      | | [ Drag & Drop JPG/PNG/WEBP <=25MB ]|
| - Runway ID (e.g., 09L/27R) + Section (e.g., TDZ) | | File Queue:                        |
| - Inspection Date                                 | |  * img_001.jpg  [Valid] [Uploaded] |
| - Inspection Notes                                | |  * img_002.png  [Valid] [Uploading]|
| [ Create Inspection ]                             | | [ Upload Selected Images ]         |
+---------------------------------------------------+ +------------------------------------+
```

### View 3: Inspection History (`/inspections`)
```text
[ Search box ] [ Airport Filter v ] [ Runway Filter v ] [ Date From - To ] [ Status v ]
+------------------------------------------------------------------------------------------+
| Date       | Airport       | Runway | Section     | Images | Status   | Actions          |
| 2026-12-07 | Intl Test Apt | 09L/27R| Touchdown Z | 4      | uploaded | [Open][Edit][Del]|
+------------------------------------------------------------------------------------------+
```

### View 4: Defect Analysis (`/analysis/:inspectionId?`)
```text
[ Inspection Selector ] [ Toggle: Original | Annotated | Side-by-Side ] [ Category Filter ]
+----------------------------------------------------+ +-----------------------------------+
| Interactive Zoom/Pan Runway Image Canvas           | | Detected Defects Inspector        |
|  [ Bounding Boxes with Category + Defect ID ]      | |  #1 Surface Crack                 |
|  Zoom: [-] 100% [+] [Reset]                        | |     Confidence: 0.87              |
|                                                    | |     Prelim. Severity: HIGH*       |
|                                                    | |     Box: [x1, y1, x2, y2]         |
+----------------------------------------------------+ +-----------------------------------+
```

### View 5: Runway Monitoring (`/monitoring`)
```text
+------------------------------------------------------------------------------------------+
| Airport & Runway Health Matrix (Runway ID · Length/Width · Last Inspected · Open Findings)|
+------------------------------------------------------------------------------------------+
| Section-by-Section Coverage Timeline & Recurring Hotspots                                |
+------------------------------------------------------------------------------------------+
```

### View 6: Historical Comparison (`/comparisons`)
```text
[ Runway & Section Filter ] [ Baseline Inspection (Date A) v ] [ Current Inspection (Date B) v ]
[ Alignment Quality Banner: Homography Inlier Ratio / Perspective & Lighting Caveat ]
+------------------------------------------+ +--------------------------------------------+
| Baseline Image (Date A)                  | | Current Image (Date B)                   |
+------------------------------------------+ +--------------------------------------------+
| Matched Candidate Pairs · Dimension Deltas (px / % area) · Progression Summary           |
+------------------------------------------------------------------------------------------+
```

### View 7: Reports (`/reports`)
```text
[ Select Inspection v ] [ Generate PDF Report (ReportLab) ]
+------------------------------------------------------------------------------------------+
| Generated Reports Archive (Inspection · Date · Storage Path · [Signed Download PDF])     |
+------------------------------------------------------------------------------------------+
```

### View 8: Settings (`/settings`)
```text
+------------------------------------------+ +--------------------------------------------+
| Operator Profile & Role                  | | System & AI Diagnostics                    |
| - Full Name (editable)                   | | - Inference Mode: demo / yolo              |
| - Email (read-only)                      | | - Supabase Connection Status               |
| - Role Badge (inspector/admin/etc.)      | | - Severity Criteria Transparency Notice    |
+------------------------------------------+ +--------------------------------------------+
```

### Auth & Password Recovery (`/auth`, `/auth/reset-password`)
- Tabbed Sign In / Register / Forgot Password card + dedicated Reset Password landing route for Supabase Auth recovery links.
