"""Aviation-styled ReportLab PDF inspection report builder (Phase 8)."""

from __future__ import annotations

import io
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CATEGORY_LABELS = {
    "surface_crack": "Surface Crack",
    "pothole_deterioration": "Pothole / Deterioration",
    "fod": "Foreign Object Debris (FOD)",
    "standing_water": "Standing Water",
    "marking_deterioration": "Marking Deterioration",
}

SEVERITY_ORDER = ["critical", "high", "medium", "low", "unassessed"]


def _table_style(header_bg: colors.Color) -> TableStyle:
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), header_bg),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
    )


def build_inspection_pdf(
    inspection: Dict[str, Any],
    *,
    report_id: str,
    generated_by_label: str,
    image_blobs: Optional[List[Tuple[str, bytes]]] = None,
) -> bytes:
    """Build an aviation-styled ReportLab PDF for an inspection."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=f"RunwayAI Inspection Report {report_id}",
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0F172A")
    sky = colors.HexColor("#0284C7")
    amber_bg = colors.HexColor("#FEF3C7")
    amber_border = colors.HexColor("#D97706")

    h1 = ParagraphStyle("RunwayH1", parent=styles["Heading1"], fontSize=16, textColor=navy, spaceAfter=4)
    h2 = ParagraphStyle("RunwayH2", parent=styles["Heading2"], fontSize=11, textColor=navy, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("RunwayBody", parent=styles["Normal"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#1E293B"))
    small = ParagraphStyle("RunwaySmall", parent=styles["Normal"], fontSize=7.5, leading=10, textColor=colors.HexColor("#475569"))

    airport = inspection.get("airports") or {}
    runway = inspection.get("runways") or {}
    images = inspection.get("inspection_images") or []
    all_defects = inspection.get("defects") or []
    live_defects = [d for d in all_defects if d.get("review_status") != "false_positive"]
    has_demo = any(img.get("inference_mode") == "demo" for img in images) or any(
        d.get("is_demo") for d in all_defects
    )
    any_verified = any(d.get("is_verified_criteria") for d in live_defects)

    story: List[Any] = []
    story.append(Paragraph("RunwayAI — Runway Surface Inspection Report", h1))
    story.append(
        Paragraph(
            f"Report ID: <b>{report_id}</b> · Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} · By: {generated_by_label}",
            small,
        )
    )
    story.append(Spacer(1, 8))

    # Academic prototype disclaimer banner
    disclaimer = Table(
        [
            [
                Paragraph(
                    "<b>ACADEMIC PROTOTYPE NOTICE:</b> RunwayAI is an open-source academic decision-support prototype, "
                    "not a certified aviation inspection authority. All automated detections and preliminary severity "
                    "assessments require qualified human verification prior to operational decisions.",
                    body,
                )
            ]
        ],
        colWidths=[7.4 * inch],
    )
    disclaimer.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#E0F2FE")),
                ("BOX", (0, 0), (-1, -1), 0.8, sky),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(disclaimer)
    story.append(Spacer(1, 6))

    if has_demo:
        demo_box = Table(
            [
                [
                    Paragraph(
                        "<b>DEMO MODE WARNING:</b> One or more images in this inspection were processed in labelled "
                        "<b>DEMO</b> mode (heuristic placeholders without trained YOLO weights). Demo boxes carry no "
                        "model confidence and must not be treated as real AI detections.",
                        body,
                    )
                ]
            ],
            colWidths=[7.4 * inch],
        )
        demo_box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), amber_bg),
                    ("BOX", (0, 0), (-1, -1), 0.9, amber_border),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(demo_box)
        story.append(Spacer(1, 8))

    # Inspection metadata
    story.append(Paragraph("1. Inspection Metadata", h2))
    meta_rows = [
        ["Field", "Value", "Field", "Value"],
        [
            "Airport",
            f"{airport.get('airport_name') or '—'} ({airport.get('airport_code') or '—'})",
            "Inspection Date",
            str(inspection.get("inspection_date") or "—"),
        ],
        [
            "Runway",
            str(runway.get("runway_identifier") or "—"),
            "Runway Section",
            str(inspection.get("runway_section") or "—"),
        ],
        [
            "Status",
            str(inspection.get("status") or "—").upper(),
            "Images / Live Defects",
            f"{len(images)} image(s) / {len(live_defects)} live finding(s)",
        ],
        [
            "Severity Basis",
            "Airport-verified criteria" if any_verified else "Preliminary / Unverified defaults",
            "Notes",
            str(inspection.get("notes") or "None"),
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[1.2 * inch, 2.5 * inch, 1.3 * inch, 2.4 * inch])
    meta_table.setStyle(_table_style(navy))
    story.append(meta_table)
    story.append(Spacer(1, 8))

    # Severity & category summary
    story.append(Paragraph("2. Preliminary Severity & Category Summary", h2))
    sev_counts: Counter = Counter(d.get("severity") or "unassessed" for d in live_defects)
    sev_table = Table(
        [
            ["Critical", "High", "Medium", "Low", "Unassessed", "False Positives Excluded"],
            [
                str(sev_counts["critical"]),
                str(sev_counts["high"]),
                str(sev_counts["medium"]),
                str(sev_counts["low"]),
                str(sev_counts["unassessed"]),
                str(len(all_defects) - len(live_defects)),
            ],
        ],
        colWidths=[1.1 * inch, 1.1 * inch, 1.1 * inch, 1.1 * inch, 1.2 * inch, 1.8 * inch],
    )
    sev_table.setStyle(_table_style(sky))
    story.append(sev_table)
    story.append(Spacer(1, 5))
    story.append(
        Paragraph(
            "Note: Preliminary severity is computed from explicit rules (category baseline, relative photo area/length, "
            "clustering, and runway section keywords). Detection confidence is never mapped to severity, and box dimensions "
            "are relative pixel/area percentages without ground sample distance (GSD) calibration.",
            small,
        )
    )

    # Embedded imagery (when available)
    if image_blobs:
        story.append(Paragraph("3. Inspection Imagery", h2))
        for label, raw in image_blobs[:4]:
            try:
                rl_img = RLImage(io.BytesIO(raw))
                max_w, max_h = 6.8 * inch, 2.8 * inch
                scale = min(max_w / max(1, rl_img.drawWidth), max_h / max(1, rl_img.drawHeight), 1.0)
                rl_img.drawWidth *= scale
                rl_img.drawHeight *= scale
                story.append(Paragraph(label, small))
                story.append(rl_img)
                story.append(Spacer(1, 6))
            except Exception:
                story.append(Paragraph(f"{label} (image preview unavailable)", small))

    # Detailed defect ledger
    story.append(Paragraph("4. Defect Ledger (Live & Reviewed Findings)", h2))
    if not live_defects:
        story.append(Paragraph("No live defects recorded for this inspection.", body))
    else:
        ledger_rows: List[List[Any]] = [
            ["#", "Category", "Source", "Review", "Conf.", "Area %", "Severity", "Score", "Rationale"]
        ]
        for idx, d in enumerate(live_defects[:100], start=1):
            dims = d.get("measured_dimensions") or {}
            area_ratio = dims.get("area_ratio")
            area_str = f"{float(area_ratio) * 100:.2f}%" if area_ratio is not None else "—"
            conf = d.get("confidence_score")
            conf_str = "N/A (Demo)" if d.get("is_demo") else (f"{float(conf):.2f}" if conf is not None else "Manual")
            sev_label = str(d.get("severity") or "unassessed").upper()
            if not d.get("is_verified_criteria") and sev_label != "UNASSESSED":
                sev_label += "*"
            score_str = f"{d['severity_score']}/100" if d.get("severity_score") is not None else "—"
            rationale = Paragraph(str(d.get("severity_rationale") or "—")[:180], small)
            ledger_rows.append(
                [
                    str(idx),
                    CATEGORY_LABELS.get(d.get("defect_category", ""), d.get("defect_category", "—")),
                    str(d.get("detection_source") or "model"),
                    str(d.get("review_status") or "pending"),
                    conf_str,
                    area_str,
                    sev_label,
                    score_str,
                    rationale,
                ]
            )
        ledger = Table(
            ledger_rows,
            colWidths=[0.3 * inch, 1.15 * inch, 0.55 * inch, 0.65 * inch, 0.6 * inch, 0.55 * inch, 0.75 * inch, 0.55 * inch, 2.3 * inch],
            repeatRows=1,
        )
        ledger.setStyle(_table_style(navy))
        story.append(ledger)

    doc.build(story)
    return buf.getvalue()
