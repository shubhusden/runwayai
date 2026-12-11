"""Persistent PostgreSQL defect history query service (Phase 6)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.core.exceptions import NotFoundError
from app.core.security import AuthenticatedUser
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.detection import DefectHistoryItem, DefectHistoryOut


def _to_history_item(row: Dict[str, Any]) -> DefectHistoryItem:
    insp = row.get("inspections") or {}
    airport = insp.get("airports") or {}
    runway = insp.get("runways") or {}
    clean = {k: v for k, v in row.items() if k != "inspections"}
    return DefectHistoryItem(
        **clean,
        inspection_date=insp.get("inspection_date"),
        airport_id=insp.get("airport_id"),
        airport_name=airport.get("airport_name"),
        airport_code=airport.get("airport_code"),
        runway_id=insp.get("runway_id"),
        runway_identifier=runway.get("runway_identifier"),
        runway_section=insp.get("runway_section"),
    )


class DefectHistoryService:
    """Queries persistent defect records across inspections under Supabase RLS."""

    def __init__(self, gateway: SupabaseGateway) -> None:
        self.gateway = gateway

    async def list_defects(
        self,
        user: AuthenticatedUser,
        *,
        inspection_id: Optional[str] = None,
        airport_id: Optional[str] = None,
        runway_id: Optional[str] = None,
        defect_category: Optional[str] = None,
        severity: Optional[str] = None,
        review_status: Optional[str] = None,
        detection_source: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        include_demo: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> DefectHistoryOut:
        rows, total = await self.gateway.list_defect_history(
            user.raw_token,
            inspection_id=inspection_id,
            airport_id=airport_id,
            runway_id=runway_id,
            defect_category=defect_category,
            severity=severity,
            review_status=review_status,
            detection_source=detection_source,
            date_from=date_from,
            date_to=date_to,
            include_demo=include_demo,
            limit=limit,
            offset=offset,
        )
        return DefectHistoryOut(
            total=total,
            limit=limit,
            offset=offset,
            items=[_to_history_item(r) for r in rows],
        )

    async def get_defect(self, defect_id: str, user: AuthenticatedUser) -> DefectHistoryItem:
        row = await self.gateway.get_defect_with_context(defect_id, user.raw_token)
        if not row:
            raise NotFoundError("Defect not found")
        return _to_history_item(row)
