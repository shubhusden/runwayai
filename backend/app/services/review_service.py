"""Human review of detections and field FP/FN statistics (Phase 4).

* Confirm a detection (true positive) or mark it a false positive.
* Draw a box the detector missed (a false negative): a ``manual`` row.
* Summarize per category: confirmed / false positives / pending / missed and
  the precision and recall *estimates* they imply.

The estimates only cover what inspectors reviewed. They are a field check of
the model on this airport's imagery, not a benchmark: the test-split numbers
from ``ml/evaluation`` remain the reference metrics.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.core.security import AuthenticatedUser
from app.integrations.supabase_client import SupabaseGateway
from app.services import severity_engine
from app.services.severity_service import SeverityService
from app.schemas.detection import (
    SEVERITY_NOT_ASSESSED,
    CategoryQuality,
    DefectOut,
    QualityCounts,
    DefectReviewIn,
    ManualDefectIn,
    QualitySummaryOut,
)

CATEGORIES = ["surface_crack", "pothole_deterioration", "fod", "standing_water", "marking_deterioration"]

QUALITY_NOTE = (
    "Estimates from inspector reviews only: precision = confirmed / (confirmed + false positives), "
    "recall = confirmed / (confirmed + missed). Pending detections are excluded. Missed defects are "
    "only counted where an inspector drew them, so recall is an upper bound. Use the test-split "
    "report from ml/evaluation for benchmark metrics."
)


def _ratio(num: int, den: int) -> Optional[float]:
    return round(num / den, 4) if den else None


class ReviewService:
    def __init__(self, gateway: SupabaseGateway) -> None:
        self.gateway = gateway
        self.severity = SeverityService(gateway)

    async def _rescored(
        self, inspection_id: str, image_id: str, defect_id: Optional[str], user: AuthenticatedUser,
        fallback: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Phase 5: a review changes the image's real defects, so rescore it (clusters)."""
        rows = await self.severity.rescore_after_change(inspection_id, image_id, user)
        return rows.get(defect_id, fallback) if defect_id else None

    async def _owned_inspection(self, inspection_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        inspection = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not inspection:
            raise NotFoundError("Inspection not found")
        if not (inspection.get("user_id") == user.user_id or user.role == "admin"):
            raise AuthorizationError("Only the inspection owner or an admin can review its detections")
        return inspection

    @staticmethod
    def _find_defect(inspection: Dict[str, Any], defect_id: str) -> Dict[str, Any]:
        defect = next((d for d in inspection.get("defects") or [] if d["id"] == defect_id), None)
        if not defect:
            raise NotFoundError("Defect not found in this inspection")
        return defect

    async def review_defect(
        self, inspection_id: str, defect_id: str, payload: DefectReviewIn, user: AuthenticatedUser
    ) -> DefectOut:
        inspection = await self._owned_inspection(inspection_id, user)
        defect = self._find_defect(inspection, defect_id)
        if defect.get("detection_source") == "manual":
            raise ValidationError("Manual (missed-defect) boxes are always confirmed; delete the box instead")
        reviewed = payload.review_status != "pending"
        patch: Dict[str, Any] = {
            "review_status": payload.review_status,
            "review_note": payload.review_note,
            "reviewed_by": user.user_id if reviewed else None,
            "reviewed_at": datetime.now(timezone.utc).isoformat() if reviewed else None,
        }
        if payload.review_status == "false_positive":
            # Not a defect, so no severity (and any inspector override goes with it).
            patch.update(severity_engine.unassessed_fields(severity_engine.FALSE_POSITIVE_RATIONALE))
        row = await self.gateway.update_defect(defect_id, patch, user.raw_token)
        if not row:
            raise NotFoundError("Defect not found")
        row = await self._rescored(inspection_id, defect["image_id"], defect_id, user, row)
        return DefectOut(**row)

    async def add_missed_defect(
        self, inspection_id: str, image_id: str, payload: ManualDefectIn, user: AuthenticatedUser
    ) -> DefectOut:
        inspection = await self._owned_inspection(inspection_id, user)
        image = next((i for i in inspection.get("inspection_images") or [] if i["id"] == image_id), None)
        if not image:
            raise NotFoundError("Inspection image not found")
        if not image.get("analyzed_at"):
            raise ValidationError("Run AI analysis on this image before recording missed defects")

        w, h = image.get("width_px"), image.get("height_px")
        bbox: Dict[str, Any] = {
            "x1_norm": payload.x1_norm, "y1_norm": payload.y1_norm,
            "x2_norm": payload.x2_norm, "y2_norm": payload.y2_norm,
            "coordinate_space": "original_image_pixels",
        }
        dims: Dict[str, Any] = {
            "area_ratio": round((payload.x2_norm - payload.x1_norm) * (payload.y2_norm - payload.y1_norm), 6),
            "units": "pixels",
            "note": "Drawn by an inspector. No ground sample distance calibration; no physical units.",
        }
        if w and h:
            bbox.update(x1=round(payload.x1_norm * w, 2), y1=round(payload.y1_norm * h, 2),
                        x2=round(payload.x2_norm * w, 2), y2=round(payload.y2_norm * h, 2))
            dims["area_px"] = round((bbox["x2"] - bbox["x1"]) * (bbox["y2"] - bbox["y1"]), 2)
        else:
            bbox.update(x1=0.0, y1=0.0, x2=0.0, y2=0.0, coordinate_space="normalized_only")

        row = await self.gateway.insert_defect(
            {
                "inspection_id": inspection_id,
                "image_id": image_id,
                "defect_category": payload.defect_category,
                "class_name": "manual_missed_defect",
                "confidence_score": None,
                "bounding_box": bbox,
                "severity": "unassessed",
                "measured_dimensions": dims,
                "is_verified_criteria": False,
                "severity_rationale": SEVERITY_NOT_ASSESSED,
                "is_demo": False,
                "model_version": None,
                "detection_source": "manual",
                "review_status": "confirmed",
                "reviewed_by": user.user_id,
                "reviewed_at": datetime.now(timezone.utc).isoformat(),
                "review_note": payload.review_note,
            },
            user.raw_token,
        )
        row = await self._rescored(inspection_id, image_id, row["id"], user, row)
        return DefectOut(**row)

    async def delete_missed_defect(self, inspection_id: str, defect_id: str, user: AuthenticatedUser) -> None:
        inspection = await self._owned_inspection(inspection_id, user)
        defect = self._find_defect(inspection, defect_id)
        if defect.get("detection_source") != "manual":
            raise ValidationError("Only manual (missed-defect) boxes can be deleted; mark detections as false positives")
        await self.gateway.delete_defect(defect_id, user.raw_token)
        await self._rescored(inspection_id, defect["image_id"], None, user)

    async def quality_summary(
        self,
        user: AuthenticatedUser,
        *,
        inspection_id: Optional[str] = None,
        model_version: Optional[str] = None,
        include_demo: bool = False,
    ) -> QualitySummaryOut:
        rows = await self.gateway.list_defects_for_quality(
            user.raw_token, inspection_id=inspection_id, include_demo=include_demo
        )

        def effective_version(r: Dict[str, Any]) -> Optional[str]:
            if r.get("model_version"):
                return r["model_version"]
            img = r.get("inspection_images") or {}
            return img.get("model_version") if isinstance(img, dict) else None

        versions = sorted({v for r in rows if (v := effective_version(r))})
        if model_version:
            rows = [r for r in rows if effective_version(r) == model_version]

        counts: Dict[str, Counter] = {c: Counter() for c in CATEGORIES}
        for r in rows:
            c = counts.get(r.get("defect_category"))
            if c is None:
                continue
            if r.get("detection_source") == "manual":
                c["missed"] += 1
                continue
            c["detections"] += 1
            c[r.get("review_status") or "pending"] += 1

        def quality(c: Counter) -> Dict[str, Any]:
            return dict(
                detections=c["detections"],
                confirmed=c["confirmed"],
                false_positives=c["false_positive"],
                pending=c["pending"],
                missed=c["missed"],
                precision_estimate=_ratio(c["confirmed"], c["confirmed"] + c["false_positive"]),
                recall_estimate=_ratio(c["confirmed"], c["confirmed"] + c["missed"]),
            )

        per_cat = [CategoryQuality(defect_category=cat, **quality(counts[cat])) for cat in CATEGORIES]
        total: Counter = Counter()
        for c in counts.values():
            total.update(c)
        reviewed = total["confirmed"] + total["false_positive"]
        return QualitySummaryOut(
            scope={"inspection_id": inspection_id, "model_version": model_version},
            includes_demo=include_demo,
            model_versions=versions,
            totals=QualityCounts(**quality(total)),
            categories=per_cat,
            reviewed_fraction=_ratio(reviewed, total["detections"]),
            note=QUALITY_NOTE,
        )
