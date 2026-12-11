"""Historical inspection comparison, OpenCV alignment, and defect delta logic (Phase 8)."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.core.security import AuthenticatedUser, require_writer
from app.integrations.inference_client import InferenceClient
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.comparison import (
    AlignmentMetrics,
    CategoryDelta,
    ComparisonCreateIn,
    ComparisonOut,
    MatchedDefectPair,
)

CATEGORIES = ["surface_crack", "pothole_deterioration", "fod", "standing_water", "marking_deterioration"]
SEVERITY_RANK = {"unassessed": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
MIN_MATCH_IOU = 0.15


def _bbox_iou(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    ax1, ay1, ax2, ay2 = float(a["x1_norm"]), float(a["y1_norm"]), float(a["x2_norm"]), float(a["y2_norm"])
    bx1, by1, bx2, by2 = float(b["x1_norm"]), float(b["y1_norm"]), float(b["x2_norm"]), float(b["y2_norm"])
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return round(inter / union, 4) if union > 0 else 0.0


def _area_ratio(defect: Dict[str, Any]) -> float:
    dims = defect.get("measured_dimensions") or {}
    if isinstance(dims, dict) and dims.get("area_ratio") is not None:
        return float(dims["area_ratio"])
    box = defect.get("bounding_box") or {}
    if all(k in box for k in ("x1_norm", "y1_norm", "x2_norm", "y2_norm")):
        return max(0.0, float(box["x2_norm"]) - float(box["x1_norm"])) * max(
            0.0, float(box["y2_norm"]) - float(box["y1_norm"])
        )
    return 0.0


def _progression(
    base_area: float, curr_area: float, base_sev: str, curr_sev: str
) -> str:
    b_rank = SEVERITY_RANK.get(base_sev, 0)
    c_rank = SEVERITY_RANK.get(curr_sev, 0)
    if b_rank and c_rank and c_rank != b_rank:
        return "worsened" if c_rank > b_rank else "improved"
    if base_area > 0:
        rel_change = (curr_area - base_area) / base_area
        if rel_change >= 0.15:
            return "worsened"
        if rel_change <= -0.15:
            return "improved"
    return "stable"


def _live_defects(inspection: Dict[str, Any], image_id: Optional[str] = None) -> List[Dict[str, Any]]:
    rows = [
        d
        for d in (inspection.get("defects") or [])
        if d.get("review_status") != "false_positive"
    ]
    if image_id:
        rows = [d for d in rows if d.get("image_id") == image_id]
    return rows


def match_defects_and_deltas(
    baseline_defects: List[Dict[str, Any]],
    current_defects: List[Dict[str, Any]],
    alignment: AlignmentMetrics,
    projected_boxes: List[Dict[str, Any]],
) -> Tuple[List[MatchedDefectPair], int, int, List[CategoryDelta]]:
    """Match projected baseline defects to current defects and compute category deltas."""
    proj_by_id = {p.get("defect_id"): p for p in projected_boxes if p.get("defect_id")}
    matched_pairs: List[MatchedDefectPair] = []
    used_base: set[str] = set()
    used_curr: set[str] = set()

    if alignment.alignment_status in {"aligned", "uncertain"} and proj_by_id:
        candidates: List[Tuple[float, Dict[str, Any], Dict[str, Any]]] = []
        for bd in baseline_defects:
            proj = proj_by_id.get(bd["id"])
            if not proj:
                continue
            for cd in current_defects:
                if cd.get("defect_category") != bd.get("defect_category"):
                    continue
                iou = _bbox_iou(proj, cd.get("bounding_box") or {})
                if iou >= MIN_MATCH_IOU:
                    candidates.append((iou, bd, cd))
        candidates.sort(key=lambda item: item[0], reverse=True)
        match_conf = (
            "projected_alignment" if alignment.alignment_status == "aligned" else "uncertain_alignment"
        )
        for iou, bd, cd in candidates:
            if bd["id"] in used_base or cd["id"] in used_curr:
                continue
            used_base.add(bd["id"])
            used_curr.add(cd["id"])
            b_area = round(_area_ratio(bd), 6)
            c_area = round(_area_ratio(cd), 6)
            delta = round(c_area - b_area, 6)
            delta_pct = round(((c_area - b_area) / b_area) * 100.0, 2) if b_area > 0 else None
            b_sev = bd.get("severity") or "unassessed"
            c_sev = cd.get("severity") or "unassessed"
            matched_pairs.append(
                MatchedDefectPair(
                    defect_category=cd["defect_category"],
                    baseline_defect_id=bd["id"],
                    current_defect_id=cd["id"],
                    iou=iou,
                    baseline_area_ratio=b_area,
                    current_area_ratio=c_area,
                    area_delta_ratio=delta,
                    area_delta_pct=delta_pct,
                    baseline_severity=b_sev,
                    current_severity=c_sev,
                    progression=_progression(b_area, c_area, b_sev, c_sev),  # type: ignore[arg-type]
                    match_confidence=match_conf,  # type: ignore[arg-type]
                )
            )

    base_counts: Counter = Counter(d["defect_category"] for d in baseline_defects)
    curr_counts: Counter = Counter(d["defect_category"] for d in current_defects)
    base_area_sum: Dict[str, float] = defaultdict(float)
    curr_area_sum: Dict[str, float] = defaultdict(float)
    for d in baseline_defects:
        base_area_sum[d["defect_category"]] += _area_ratio(d)
    for d in current_defects:
        curr_area_sum[d["defect_category"]] += _area_ratio(d)

    deltas = [
        CategoryDelta(
            defect_category=cat,
            baseline_count=base_counts[cat],
            current_count=curr_counts[cat],
            count_delta=curr_counts[cat] - base_counts[cat],
            baseline_area_ratio_sum=round(base_area_sum[cat], 6),
            current_area_ratio_sum=round(curr_area_sum[cat], 6),
            area_ratio_delta=round(curr_area_sum[cat] - base_area_sum[cat], 6),
        )
        for cat in CATEGORIES
        if base_counts[cat] or curr_counts[cat]
    ]
    unmatched_base = len(baseline_defects) - len(used_base)
    unmatched_curr = len(current_defects) - len(used_curr)
    return matched_pairs, unmatched_base, unmatched_curr, deltas


class ComparisonService:
    def __init__(
        self, gateway: SupabaseGateway, inference: InferenceClient, settings: Settings
    ) -> None:
        self.gateway = gateway
        self.inference = inference
        self.settings = settings

    async def _hydrate(self, row: Dict[str, Any], user_token: str) -> ComparisonOut:
        res = dict(row.get("comparison_results") or {})
        prev_insp = await self.gateway.get_inspection(row["previous_inspection_id"], user_token)
        curr_insp = await self.gateway.get_inspection(row["current_inspection_id"], user_token)

        prev_img_id = res.get("previous_image_id")
        curr_img_id = res.get("current_image_id")
        prev_signed = None
        curr_signed = None

        if prev_insp and prev_img_id:
            prev_img = next(
                (i for i in (prev_insp.get("inspection_images") or []) if i["id"] == prev_img_id), None
            )
            if prev_img:
                try:
                    prev_signed = await self.gateway.create_signed_url(
                        self.settings.supabase_bucket_originals,
                        prev_img["original_image_path"],
                        expires_in=self.settings.signed_url_expires_seconds,
                        user_token=user_token,
                    )
                except Exception:
                    prev_signed = None

        if curr_insp and curr_img_id:
            curr_img = next(
                (i for i in (curr_insp.get("inspection_images") or []) if i["id"] == curr_img_id), None
            )
            if curr_img:
                try:
                    curr_signed = await self.gateway.create_signed_url(
                        self.settings.supabase_bucket_originals,
                        curr_img["original_image_path"],
                        expires_in=self.settings.signed_url_expires_seconds,
                        user_token=user_token,
                    )
                except Exception:
                    curr_signed = None

        airport = (curr_insp or prev_insp or {}).get("airports") or {}
        runway = (curr_insp or prev_insp or {}).get("runways") or {}
        alignment = AlignmentMetrics(**(res.get("alignment") or {}))
        matched_pairs = [MatchedDefectPair(**p) for p in (res.get("matched_pairs") or [])]
        category_deltas = [CategoryDelta(**c) for c in (res.get("category_deltas") or [])]

        return ComparisonOut(
            id=row["id"],
            previous_inspection_id=row["previous_inspection_id"],
            current_inspection_id=row["current_inspection_id"],
            created_by=row.get("created_by"),
            created_at=row.get("created_at"),
            previous_inspection_date=(prev_insp or {}).get("inspection_date"),
            current_inspection_date=(curr_insp or {}).get("inspection_date"),
            airport_name=airport.get("airport_name"),
            airport_code=airport.get("airport_code"),
            runway_identifier=runway.get("runway_identifier"),
            previous_section=(prev_insp or {}).get("runway_section"),
            current_section=(curr_insp or {}).get("runway_section"),
            previous_image_id=prev_img_id,
            current_image_id=curr_img_id,
            previous_signed_url=prev_signed,
            current_signed_url=curr_signed,
            alignment=alignment,
            matched_pairs=matched_pairs,
            unmatched_baseline_count=int(res.get("unmatched_baseline_count", 0)),
            unmatched_current_count=int(res.get("unmatched_current_count", 0)),
            category_deltas=category_deltas,
            summary_notes=list(res.get("summary_notes") or []),
            comparison_results=res,
        )

    async def list_comparisons(
        self, user: AuthenticatedUser, *, inspection_id: Optional[str] = None
    ) -> List[ComparisonOut]:
        rows = await self.gateway.list_comparisons(user.raw_token, inspection_id=inspection_id)
        return [await self._hydrate(r, user.raw_token) for r in rows]

    async def get_comparison(self, comparison_id: str, user: AuthenticatedUser) -> ComparisonOut:
        row = await self.gateway.get_comparison(comparison_id, user.raw_token)
        if not row:
            raise NotFoundError("Comparison not found")
        return await self._hydrate(row, user.raw_token)

    async def create_comparison(
        self, payload: ComparisonCreateIn, user: AuthenticatedUser
    ) -> ComparisonOut:
        require_writer(user, "Viewer accounts cannot create historical comparisons")

        prev_insp = await self.gateway.get_inspection(payload.previous_inspection_id, user.raw_token)
        if not prev_insp:
            raise NotFoundError("Baseline inspection not found")
        curr_insp = await self.gateway.get_inspection(payload.current_inspection_id, user.raw_token)
        if not curr_insp:
            raise NotFoundError("Current inspection not found")

        prev_imgs = prev_insp.get("inspection_images") or []
        curr_imgs = curr_insp.get("inspection_images") or []

        prev_img = (
            next((i for i in prev_imgs if i["id"] == payload.previous_image_id), None)
            if payload.previous_image_id
            else (prev_imgs[0] if prev_imgs else None)
        )
        curr_img = (
            next((i for i in curr_imgs if i["id"] == payload.current_image_id), None)
            if payload.current_image_id
            else (curr_imgs[0] if curr_imgs else None)
        )
        if payload.previous_image_id and not prev_img:
            raise NotFoundError("Baseline image not found in baseline inspection")
        if payload.current_image_id and not curr_img:
            raise NotFoundError("Current image not found in current inspection")

        base_defects = _live_defects(prev_insp, prev_img["id"] if prev_img else None)
        curr_defects = _live_defects(curr_insp, curr_img["id"] if curr_img else None)

        summary_notes: List[str] = []
        if prev_insp.get("runway_id") != curr_insp.get("runway_id"):
            summary_notes.append(
                "Inspections belong to different runways; cross-date defect progression may not represent the same pavement surface."
            )
        elif (
            prev_insp.get("runway_section", "").strip().lower()
            != curr_insp.get("runway_section", "").strip().lower()
        ):
            summary_notes.append(
                f"Runway sections differ ('{prev_insp.get('runway_section')}' vs '{curr_insp.get('runway_section')}')."
            )

        if any(d.get("is_demo") for d in base_defects + curr_defects):
            summary_notes.append(
                "One or both inspections include DEMO mode detections; do not interpret as real AI findings."
            )

        projected_boxes: List[Dict[str, Any]] = []
        alignment: AlignmentMetrics

        if not prev_img or not curr_img:
            alignment = AlignmentMetrics(
                method="none",
                alignment_status="unavailable",
                warnings=["One or both inspections have no uploaded images to align."],
                uncertainty_notice=(
                    "Alignment could not be run without an image pair; only category-level counts are shown."
                ),
            )
        elif not self.inference.is_configured:
            alignment = AlignmentMetrics(
                method="none",
                alignment_status="unavailable",
                warnings=[
                    "OpenCV alignment service (AI_INFERENCE_SERVICE_URL) is not configured."
                ],
                uncertainty_notice=(
                    "Alignment service unavailable: 1:1 physical defect matching was skipped; only "
                    "category-level count and area-share deltas are shown."
                ),
            )
        else:
            prev_signed = await self.gateway.create_signed_url(
                self.settings.supabase_bucket_originals,
                prev_img["original_image_path"],
                expires_in=self.settings.ai_inference_signed_url_seconds,
                user_token=user.raw_token,
            )
            curr_signed = await self.gateway.create_signed_url(
                self.settings.supabase_bucket_originals,
                curr_img["original_image_path"],
                expires_in=self.settings.ai_inference_signed_url_seconds,
                user_token=user.raw_token,
            )
            if not prev_signed or not curr_signed:
                raise ValidationError("Could not generate signed URLs for the comparison image pair")

            boxes_in = [
                {
                    "defect_id": d["id"],
                    "x1_norm": d["bounding_box"]["x1_norm"],
                    "y1_norm": d["bounding_box"]["y1_norm"],
                    "x2_norm": d["bounding_box"]["x2_norm"],
                    "y2_norm": d["bounding_box"]["y2_norm"],
                }
                for d in base_defects
                if all(k in (d.get("bounding_box") or {}) for k in ("x1_norm", "y1_norm", "x2_norm", "y2_norm"))
            ]
            raw_align = await self.inference.compare(
                prev_signed, curr_signed, baseline_boxes=boxes_in, method=payload.method
            )
            projected_boxes = list(raw_align.get("projected_boxes") or [])
            alignment = AlignmentMetrics(
                method=raw_align.get("method") or payload.method,
                alignment_status=raw_align.get("alignment_status") or "unreliable",
                keypoints_baseline=int(raw_align.get("keypoints_baseline", 0)),
                keypoints_current=int(raw_align.get("keypoints_current", 0)),
                good_matches=int(raw_align.get("good_matches", 0)),
                inlier_count=int(raw_align.get("inlier_count", 0)),
                inlier_ratio=float(raw_align.get("inlier_ratio", 0.0)),
                reprojection_error_px=raw_align.get("reprojection_error_px"),
                luminance_delta=raw_align.get("luminance_delta"),
                warnings=list(raw_align.get("warnings") or []),
                uncertainty_notice=raw_align.get("uncertainty_notice") or "",
            )

        matched_pairs, unmatched_base, unmatched_curr, deltas = match_defects_and_deltas(
            base_defects, curr_defects, alignment, projected_boxes
        )
        if alignment.alignment_status != "aligned" and (base_defects or curr_defects):
            summary_notes.append(
                "Without strong homography alignment, unmatched defects may reflect viewpoint/lighting shifts rather than physical repair or new damage."
            )

        results_payload = {
            "previous_image_id": prev_img["id"] if prev_img else None,
            "current_image_id": curr_img["id"] if curr_img else None,
            "alignment": alignment.model_dump(mode="json"),
            "matched_pairs": [p.model_dump(mode="json") for p in matched_pairs],
            "unmatched_baseline_count": unmatched_base,
            "unmatched_current_count": unmatched_curr,
            "category_deltas": [c.model_dump(mode="json") for c in deltas],
            "summary_notes": summary_notes,
        }
        stored = await self.gateway.upsert_comparison(
            {
                "previous_inspection_id": payload.previous_inspection_id,
                "current_inspection_id": payload.current_inspection_id,
                "comparison_results": results_payload,
                "created_by": user.user_id,
            },
            user.raw_token,
        )
        return await self._hydrate(stored, user.raw_token)

    async def delete_comparison(self, comparison_id: str, user: AuthenticatedUser) -> None:
        existing = await self.gateway.get_comparison(comparison_id, user.raw_token)
        if not existing:
            raise NotFoundError("Comparison not found")
        if existing.get("created_by") != user.user_id and user.role != "admin":
            raise AuthorizationError("Only the creator or an admin can delete this comparison")
        await self.gateway.delete_comparison(comparison_id, user.raw_token)
