"""Run AI defect detection for an inspection image and persist the results.

Flow: RLS-checked inspection lookup -> owner/admin check -> short-lived signed
URL -> inference service -> annotated JPEG to the private annotated bucket ->
replace this image's rows in public.defects -> update image + inspection.

Honesty rules enforced here:
* the stored ``inference_mode`` is what the service actually ran, never the
  configured wish; if the backend requires ``yolo`` and the service answers in
  demo mode, the analysis is rejected instead of stored;
* demo rows get ``is_demo = true`` and ``confidence_score = null``;
* severity comes from the Phase 5 rules (category, relative size, clustering,
  runway section) and is never derived from confidence.

Phase 4: every new row starts ``review_status = 'pending'``. Re-analysis
replaces detector rows (and so their reviews, which judged the old output) but
keeps the inspector's manual missed-defect boxes.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, NotFoundError, UpstreamError
from app.core.security import AuthenticatedUser
from app.integrations.inference_client import InferenceClient
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.detection import SEVERITY_NOT_ASSESSED, DefectOut, ImageAnalysisOut
from app.services.severity_service import SeverityService, fields_changed, now_iso

VALID_CATEGORIES = {"surface_crack", "pothole_deterioration", "fod", "standing_water", "marking_deterioration"}


def detection_to_defect_row(
    det: Dict[str, Any], *, inspection_id: str, image_id: str, mode: str, model_version: str | None
) -> Dict[str, Any] | None:
    category = det.get("category")
    if category not in VALID_CATEGORIES:
        return None
    is_demo = mode == "demo" or bool(det.get("is_demo"))
    bbox = det.get("bbox") or {}
    return {
        "inspection_id": inspection_id,
        "image_id": image_id,
        "defect_category": category,
        "class_name": det.get("class_name"),
        "confidence_score": None if is_demo else det.get("confidence"),
        "bounding_box": {**bbox, "coordinate_space": "original_image_pixels"},
        "severity": "unassessed",
        "measured_dimensions": {
            "area_px": det.get("area_px"),
            "area_ratio": det.get("area_ratio"),
            "units": "pixels",
            "note": "No ground sample distance calibration; no physical units.",
        },
        "is_verified_criteria": False,
        "severity_rationale": SEVERITY_NOT_ASSESSED,
        "is_demo": is_demo,
        "model_version": model_version,
        "detection_source": "demo" if is_demo else "model",
        "review_status": "pending",
    }


class AnalysisService:
    def __init__(self, gateway: SupabaseGateway, inference: InferenceClient, settings: Settings) -> None:
        self.gateway = gateway
        self.inference = inference
        self.settings = settings
        self.severity = SeverityService(gateway)

    async def analyze_image(self, inspection_id: str, image_id: str, user: AuthenticatedUser) -> ImageAnalysisOut:
        inspection = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not inspection:
            raise NotFoundError("Inspection not found")
        if not (inspection.get("user_id") == user.user_id or user.role == "admin"):
            raise AuthorizationError("You do not have permission to analyze this inspection")
        image = next((i for i in inspection.get("inspection_images") or [] if i["id"] == image_id), None)
        if not image:
            raise NotFoundError("Inspection image not found")

        signed = await self.gateway.create_signed_url(
            self.settings.supabase_bucket_originals,
            image["original_image_path"],
            expires_in=self.settings.ai_inference_signed_url_seconds,
            user_token=user.raw_token,
        )
        if not signed:
            raise UpstreamError("Could not create a signed URL for the original image", status_code=502)

        previous_status = inspection.get("status")
        await self.gateway.update_inspection(inspection_id, {"status": "analyzing"}, user.raw_token)
        try:
            result = await self.inference.detect(signed, return_annotated=True)
            mode = result.get("inference_mode")
            if mode not in {"demo", "yolo"}:
                raise UpstreamError("Inference service returned no valid inference_mode", status_code=502)
            if self.settings.ai_inference_mode.lower() == "yolo" and mode != "yolo":
                raise UpstreamError(
                    "Backend requires AI_INFERENCE_MODE=yolo but the inference service is in demo mode "
                    "(no trained weights loaded). Nothing was stored.",
                    status_code=503,
                )
            model_version = result.get("model_version")

            annotated_path = None
            annotated_b64 = result.get("annotated_image_jpeg_base64")
            if annotated_b64:
                try:
                    jpeg = base64.b64decode(annotated_b64, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise UpstreamError("Inference service returned an invalid annotated image") from exc
                annotated_path = f"{inspection['user_id']}/{inspection_id}/{image_id}_annotated.jpg"
                await self.gateway.upload_storage_object(
                    self.settings.supabase_bucket_annotated, annotated_path, jpeg, "image/jpeg", user.raw_token
                )

            rows: List[Dict[str, Any]] = []
            for det in result.get("detections") or []:
                row = detection_to_defect_row(
                    det, inspection_id=inspection_id, image_id=image_id, mode=mode, model_version=model_version
                )
                if row:
                    rows.append(row)

            # Phase 5: score the new rows together with the inspector's kept manual
            # boxes, because clustering counts every real defect in the frame.
            manual = [
                d for d in inspection.get("defects") or []
                if d.get("image_id") == image_id and d.get("detection_source") == "manual"
            ]
            criteria = await self.severity.criteria_for_airport(inspection.get("airport_id"), user.raw_token)
            plans = self.severity.plan(rows + manual, inspection.get("runway_section"), criteria, now_iso())
            for row, patch in zip(rows, plans[: len(rows)]):
                if patch:
                    row.update(patch)
            manual_out: List[Dict[str, Any]] = []
            for d, patch in zip(manual, plans[len(rows):]):
                if patch and fields_changed(d, patch):
                    d = await self.gateway.update_defect(d["id"], patch, user.raw_token) or {**d, **patch}
                manual_out.append(d)

            stored = await self.gateway.replace_image_defects(image_id, rows, user.raw_token)

            analyzed_at = datetime.now(timezone.utc)
            info = result.get("image") or {}
            image_patch: Dict[str, Any] = {
                "inference_mode": mode,
                "model_version": model_version,
                "analyzed_at": analyzed_at.isoformat(),
                "annotated_image_path": annotated_path,
                "analysis_params": result.get("detector_params") or None,
            }
            if info.get("width_px") and info.get("height_px"):
                image_patch["width_px"] = int(info["width_px"])
                image_patch["height_px"] = int(info["height_px"])
            await self.gateway.update_inspection_image(image_id, image_patch, user.raw_token)
            await self.gateway.update_inspection(inspection_id, {"status": "analyzed"}, user.raw_token)
        except Exception:
            # Leave the inspection usable: "failed" if it was mid-analysis.
            try:
                await self.gateway.update_inspection(
                    inspection_id, {"status": "failed" if previous_status != "analyzed" else "analyzed"},
                    user.raw_token,
                )
            except Exception:
                pass
            raise

        annotated_signed = None
        if annotated_path:
            try:
                annotated_signed = await self.gateway.create_signed_url(
                    self.settings.supabase_bucket_annotated, annotated_path,
                    expires_in=self.settings.signed_url_expires_seconds, user_token=user.raw_token,
                )
            except Exception:
                annotated_signed = None

        defects = [DefectOut(**r) for r in (stored or [])]
        # Manual missed-defect rows survive re-analysis; return them too.
        defects += [DefectOut(**d) for d in manual_out]
        return ImageAnalysisOut(
            inspection_id=inspection_id,
            image_id=image_id,
            inference_mode=mode,
            model_version=model_version,
            demo_notice=result.get("demo_notice"),
            analyzed_at=analyzed_at,
            annotated_signed_url=annotated_signed,
            defect_count=len(defects),
            defects=defects,
            warnings=list(result.get("warnings") or []),
            timing_ms=result.get("timing_ms") or {},
            analysis_params=result.get("detector_params") or {},
        )
