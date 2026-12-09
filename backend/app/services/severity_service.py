"""Severity assessment orchestration (Phase 5).

* Resolves the criteria for an inspection's airport: an admin-managed airport
  profile when one exists, otherwise the built-in defaults (unverified).
* Scores the defects of an image with :mod:`app.services.severity_engine` and
  patches only the rows whose result changed.
* Inspector overrides: a level set by a person, with a required note. Rule
  rescoring leaves overrides alone; a false-positive verdict clears them.
* Dashboard summary across inspections.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.core.security import AuthenticatedUser
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.detection import DefectOut
from app.schemas.severity import (
    CategorySeverity,
    CriteriaUpsertIn,
    EffectiveCriteriaOut,
    InspectionSeverity,
    PriorityDefect,
    ReassessOut,
    SeverityCounts,
    SeverityCriteria,
    SeverityOverrideIn,
    SeveritySummaryOut,
)
from app.services import severity_engine as engine

CATEGORIES = ["surface_crack", "pothole_deterioration", "fod", "standing_water", "marking_deterioration"]
LEVEL_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "unassessed": 4}

DEFAULT_NOTICE = (
    "Built-in default criteria. They are not an aviation standard: every result is Preliminary / "
    "Unverified and needs an inspector's judgement."
)
AIRPORT_UNVERIFIED_NOTICE = (
    "Airport-specific criteria without an approval reference: results stay Preliminary / Unverified."
)
AIRPORT_VERIFIED_NOTICE = (
    "Airport-specific criteria approved by an admin against the referenced operator standard. "
    "Results are still decision support and need an inspector's confirmation."
)
SUMMARY_NOTE = (
    "Severity is computed from explicit rules (category baseline, size relative to the photo, same-category "
    "clustering, runway section keywords); detection confidence is never used. False positives are excluded. "
    "'Preliminary' rows were scored with criteria that no airport has approved."
)

COMPARED_FIELDS = (
    "severity", "severity_score", "severity_factors", "severity_criteria_version",
    "severity_source", "is_verified_criteria", "severity_rationale",
)


class Criteria:
    """The criteria in force for one airport."""

    def __init__(self, criteria: SeverityCriteria, version_label: str, verified: bool,
                 row: Optional[Dict[str, Any]] = None) -> None:
        self.criteria = criteria
        self.version_label = version_label
        self.verified = verified
        self.row = row


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def fields_changed(current: Dict[str, Any], patch: Dict[str, Any]) -> bool:
    return any(current.get(k) != patch.get(k) for k in COMPARED_FIELDS)


class SeverityService:
    def __init__(self, gateway: SupabaseGateway) -> None:
        self.gateway = gateway

    # ------------------------------------------------------------------
    # Criteria
    # ------------------------------------------------------------------
    async def criteria_for_airport(self, airport_id: Optional[str], token: str) -> Criteria:
        row = await self.gateway.get_severity_criteria(airport_id, token) if airport_id else None
        if not row:
            return Criteria(engine.DEFAULT_CRITERIA, engine.DEFAULT_CRITERIA_VERSION, False)
        criteria = SeverityCriteria.model_validate(row["criteria"])
        verified = bool(row.get("approval_reference") and row.get("approved_at"))
        label = f"airport-{str(row['airport_id'])[:8]}-v{row.get('version') or 1}"
        return Criteria(criteria, label, verified, row)

    async def effective_criteria(self, airport_id: Optional[str], user: AuthenticatedUser) -> EffectiveCriteriaOut:
        c = await self.criteria_for_airport(airport_id, user.raw_token)
        row = c.row or {}
        return EffectiveCriteriaOut(
            airport_id=airport_id,
            source="airport" if c.row else "default",
            version_label=c.version_label,
            is_verified=c.verified,
            criteria=c.criteria,
            version=row.get("version"),
            approval_reference=row.get("approval_reference"),
            approved_by=row.get("approved_by"),
            approved_at=row.get("approved_at"),
            updated_at=row.get("updated_at"),
            notice=(AIRPORT_VERIFIED_NOTICE if c.verified else AIRPORT_UNVERIFIED_NOTICE) if c.row else DEFAULT_NOTICE,
        )

    async def upsert_criteria(
        self, airport_id: str, payload: CriteriaUpsertIn, user: AuthenticatedUser
    ) -> EffectiveCriteriaOut:
        if user.role != "admin":
            raise AuthorizationError("Only admins can change severity criteria")
        existing = await self.gateway.get_severity_criteria(airport_id, user.raw_token)
        approved = payload.approval_reference is not None
        row = {
            "airport_id": airport_id,
            "criteria": payload.criteria.model_dump(mode="json"),
            "version": (existing.get("version") or 1) + 1 if existing else 1,
            "approval_reference": payload.approval_reference.strip() if approved else None,
            "approved_by": user.user_id if approved else None,
            "approved_at": now_iso() if approved else None,
            "created_by": (existing or {}).get("created_by") or user.user_id,
        }
        await self.gateway.upsert_severity_criteria(row, user.raw_token)
        return await self.effective_criteria(airport_id, user)

    async def delete_criteria(self, airport_id: str, user: AuthenticatedUser) -> None:
        if user.role != "admin":
            raise AuthorizationError("Only admins can change severity criteria")
        await self.gateway.delete_severity_criteria(airport_id, user.raw_token)

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------
    @staticmethod
    def plan(
        defects: List[Dict[str, Any]], runway_section: Optional[str], c: Criteria, assessed_at: str
    ) -> List[Optional[Dict[str, Any]]]:
        """Severity fields for each defect of ONE image (aligned with input).

        None means "leave the row as it is" (an inspector override).
        """
        results = engine.assess_image(
            defects, runway_section=runway_section, criteria=c.criteria,
            criteria_version=c.version_label, verified=c.verified,
        )
        plans: List[Optional[Dict[str, Any]]] = []
        for d, res in zip(defects, results):
            if res is None:
                plans.append(engine.unassessed_fields(engine.FALSE_POSITIVE_RATIONALE))
            elif d.get("severity_source") == "inspector":
                plans.append(None)
            else:
                plans.append(engine.rule_fields(res, assessed_at))
        return plans

    async def rescore_image(
        self, inspection: Dict[str, Any], image_id: str, token: str, c: Optional[Criteria] = None
    ) -> Tuple[Dict[str, Dict[str, Any]], int, int, int]:
        """Rescore one image's stored defects. Returns (rows by id, assessed, updated, overrides kept)."""
        c = c or await self.criteria_for_airport(inspection.get("airport_id"), token)
        defects = [d for d in inspection.get("defects") or [] if d.get("image_id") == image_id]
        plans = self.plan(defects, inspection.get("runway_section"), c, now_iso())
        rows: Dict[str, Dict[str, Any]] = {}
        assessed = updated = kept = 0
        for d, patch in zip(defects, plans):
            rows[d["id"]] = d
            if patch is None:
                kept += 1
                continue
            if patch["severity"] != "unassessed":
                assessed += 1
            if fields_changed(d, patch):
                new_row = await self.gateway.update_defect(d["id"], patch, token)
                rows[d["id"]] = new_row or {**d, **patch}
                updated += 1
        return rows, assessed, updated, kept

    async def rescore_after_change(
        self, inspection_id: str, image_id: str, user: AuthenticatedUser
    ) -> Dict[str, Dict[str, Any]]:
        inspection = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not inspection:
            return {}
        rows, *_ = await self.rescore_image(inspection, image_id, user.raw_token)
        return rows

    async def _owned_inspection(self, inspection_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        inspection = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not inspection:
            raise NotFoundError("Inspection not found")
        if not (inspection.get("user_id") == user.user_id or user.role == "admin"):
            raise AuthorizationError("Only the inspection owner or an admin can change its severity assessment")
        return inspection

    async def reassess_inspection(self, inspection_id: str, user: AuthenticatedUser) -> ReassessOut:
        inspection = await self._owned_inspection(inspection_id, user)
        c = await self.criteria_for_airport(inspection.get("airport_id"), user.raw_token)
        assessed = updated = kept = 0
        image_ids = {d["image_id"] for d in inspection.get("defects") or []}
        for image_id in sorted(image_ids):
            _, a, u, k = await self.rescore_image(inspection, image_id, user.raw_token, c)
            assessed, updated, kept = assessed + a, updated + u, kept + k
        return ReassessOut(
            inspection_id=inspection_id, criteria_version=c.version_label, is_verified_criteria=c.verified,
            assessed=assessed, updated=updated, skipped_overrides=kept,
        )

    async def override_severity(
        self, inspection_id: str, defect_id: str, payload: SeverityOverrideIn, user: AuthenticatedUser
    ) -> DefectOut:
        inspection = await self._owned_inspection(inspection_id, user)
        defect = next((d for d in inspection.get("defects") or [] if d["id"] == defect_id), None)
        if not defect:
            raise NotFoundError("Defect not found in this inspection")
        if defect.get("review_status") == "false_positive":
            raise ValidationError("A false positive has no severity; undo the review first")
        if defect.get("detection_source") == "demo":
            raise ValidationError("Demo detections cannot be given an inspector severity")

        if payload.severity is None:
            # Back to the rules: rescore this row as if it had never been overridden.
            if defect.get("severity_source") != "inspector":
                return DefectOut(**defect)
            c = await self.criteria_for_airport(inspection.get("airport_id"), user.raw_token)
            image_defects = [
                {**d, "severity_source": "rules"} if d["id"] == defect_id else d
                for d in inspection.get("defects") or [] if d.get("image_id") == defect["image_id"]
            ]
            plans = self.plan(image_defects, inspection.get("runway_section"), c, now_iso())
            patch = next(p for d, p in zip(image_defects, plans) if d["id"] == defect_id)
            row = await self.gateway.update_defect(defect_id, patch, user.raw_token)
            return DefectOut(**(row or {**defect, **patch}))

        rule_level = defect.get("severity") if defect.get("severity_source") == "rules" else None
        rule_score = defect.get("severity_score")
        basis = (
            f"rules said {engine.LEVEL_LABELS[rule_level]} (score {rule_score})" if rule_level and rule_score is not None
            else "no rule result"
        )
        note = (payload.note or "").strip()
        row = await self.gateway.update_defect(
            defect_id,
            {
                "severity": payload.severity,
                "severity_source": "inspector",
                "severity_override_by": user.user_id,
                "severity_override_note": note,
                "severity_assessed_at": now_iso(),
                "severity_rationale": (
                    f"Inspector override: {engine.LEVEL_LABELS[payload.severity]} ({basis}). Reason: {note}"
                ),
            },
            user.raw_token,
        )
        if not row:
            raise NotFoundError("Defect not found")
        return DefectOut(**row)

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------
    async def summary(
        self,
        user: AuthenticatedUser,
        *,
        inspection_id: Optional[str] = None,
        airport_id: Optional[str] = None,
        runway_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        include_demo: bool = False,
        priority_limit: int = 15,
    ) -> SeveritySummaryOut:
        rows = await self.gateway.list_defects_for_severity(
            user.raw_token, inspection_id=inspection_id, airport_id=airport_id, runway_id=runway_id,
            date_from=date_from, date_to=date_to, include_demo=include_demo,
        )
        fp = [r for r in rows if r.get("review_status") == "false_positive"]
        live = [r for r in rows if r.get("review_status") != "false_positive"]

        totals: Counter = Counter(r.get("severity") or "unassessed" for r in live)
        by_cat: Dict[str, Counter] = {c: Counter() for c in CATEGORIES}
        by_insp: Dict[str, Counter] = defaultdict(Counter)
        insp_info: Dict[str, Dict[str, Any]] = {}
        for r in live:
            sev = r.get("severity") or "unassessed"
            if r.get("defect_category") in by_cat:
                by_cat[r["defect_category"]][sev] += 1
            by_insp[r["inspection_id"]][sev] += 1
            insp_info.setdefault(r["inspection_id"], r.get("inspections") or {})

        def ctx(info: Dict[str, Any]) -> Dict[str, Optional[str]]:
            airport = info.get("airports") or {}
            runway = info.get("runways") or {}
            return {
                "inspection_date": info.get("inspection_date"),
                "airport": airport.get("airport_code") or airport.get("airport_name"),
                "runway": runway.get("runway_identifier"),
                "runway_section": info.get("runway_section"),
            }

        inspections: List[InspectionSeverity] = []
        for iid, counts in by_insp.items():
            c = ctx(insp_info.get(iid) or {})
            label = " · ".join(v for v in (c["inspection_date"], c["airport"], c["runway"], c["runway_section"]) if v)
            inspections.append(InspectionSeverity(
                inspection_id=iid, inspection_date=c["inspection_date"], label=label or iid[:8],
                **{k: counts[k] for k in LEVEL_RANK},
            ))
        inspections.sort(key=lambda i: (i.inspection_date or "", i.inspection_id))
        inspections = inspections[-20:]

        assessed = [r for r in live if (r.get("severity") or "unassessed") != "unassessed"]
        assessed.sort(key=lambda r: (LEVEL_RANK[r["severity"]], -(r.get("severity_score") or 0),
                                     r.get("review_status") != "confirmed", r["id"]))
        priority = [
            PriorityDefect(
                id=r["id"], inspection_id=r["inspection_id"], image_id=r["image_id"],
                defect_category=r["defect_category"], severity=r["severity"],
                severity_score=r.get("severity_score"), severity_source=r.get("severity_source"),
                is_verified_criteria=bool(r.get("is_verified_criteria")), is_demo=bool(r.get("is_demo")),
                detection_source=r.get("detection_source") or "model",
                review_status=r.get("review_status") or "pending",
                severity_rationale=r.get("severity_rationale"),
                **ctx(r.get("inspections") or {}),
            )
            for r in assessed[:priority_limit]
        ]
        verified = sum(1 for r in assessed if r.get("is_verified_criteria"))
        return SeveritySummaryOut(
            scope={"inspection_id": inspection_id, "airport_id": airport_id, "runway_id": runway_id,
                   "date_from": date_from, "date_to": date_to},
            includes_demo=include_demo,
            totals=SeverityCounts(**{k: totals[k] for k in LEVEL_RANK}),
            categories=[CategorySeverity(defect_category=c, **{k: by_cat[c][k] for k in LEVEL_RANK})
                        for c in CATEGORIES],
            inspections=inspections,
            priority=priority,
            verified=verified,
            preliminary=len(assessed) - verified,
            inspector_overrides=sum(1 for r in assessed if r.get("severity_source") == "inspector"),
            false_positives_excluded=len(fp),
            criteria_versions=sorted({v for r in assessed if (v := r.get("severity_criteria_version"))}),
            note=SUMMARY_NOTE,
        )
