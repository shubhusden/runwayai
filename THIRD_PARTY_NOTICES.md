# Third-Party Notices & Licensing

RunwayAI is licensed under the **GNU Affero General Public License v3.0 (GNU AGPL-3.0)** (see `LICENSE`), subject to verifying compatibility with all third-party libraries, datasets, and pre-trained model weights used in deployment.

## Core Runtime & Framework Dependencies

| Component | License (Verify exact lockfile versions) | Notes |
|---|---|---|
| React & React DOM | MIT | Frontend UI framework |
| TypeScript | Apache-2.0 | Frontend type system |
| Tailwind CSS | MIT | Styling utility framework |
| Recharts | MIT | Dashboard telemetry charting |
| Lucide React | ISC | Aviation UI iconography |
| `@supabase/supabase-js` | MIT | Supabase Auth, PostgreSQL & Storage client |
| FastAPI | MIT | Backend REST API framework |
| Pydantic | MIT | Data validation and schemas |
| ReportLab | BSD-3-Clause | Automated PDF report generation |
| OpenCV (`opencv-python`) | Apache-2.0 | Image preprocessing and alignment |
| PyTorch | BSD-style | Deep learning runtime |
| Ultralytics YOLO | AGPL-3.0 (commercial license also offered by Ultralytics) | Object detection framework — aligns with RunwayAI's AGPL-3.0 open-source license |

## Dataset & Pre-Trained Weight Notice

Public pavement, crack, and FOD datasets (e.g., RDD2022, Crack500, FOD-A, Roboflow datasets) carry dataset-specific licenses (CC BY 4.0, MIT, academic-only, etc.). Verify each dataset's and base checkpoint's license terms before publishing trained model weights or deploying commercially.
