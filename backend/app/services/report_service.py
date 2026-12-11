"""ReportLab PDF generation and private Supabase Storage report management (Phase 8)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

import httpx

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, NotFoundError
from app.core.security import AuthenticatedUser
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.report import ReportOut
from app.services.pdf_builder import build_inspection_pdf


class ReportService:
    def __init__(self, gateway: SupabaseGateway, settings: Settings) -> None:
        self.gateway = gateway
        self.settings = settings

    async def _to_report_out(
        self,
        row: Dict[str, Any],
        user_token: str,
        *,
        insp_override: Optional[Dict[str, Any]] = None,
    ) -> ReportOut:
        insp = insp_override or row.get("inspections") or {}
        airport = insp.get("airports") or {}
        runway = insp.get("runways") or {}
        signed_url = None
        try:
            signed_url = await self.gateway.create_signed_url(
                self.settings.supabase_bucket_reports,
                row["report_storage_path"],
                expires_in=self.settings.signed_url_expires_seconds,
                user_token=user_token,
            )
        except Exception:
            signed_url = None

        images = insp.get("inspection_images") or []
        defects = insp.get("defects") or []
        includes_demo = any(i.get("inference_mode") == "demo" for i in images) or any(
            d.get("is_demo") for d in defects
        )

        return ReportOut(
            id=row["id"],
            inspection_id=row["inspection_id"],
            report_storage_path=row["report_storage_path"],
            generated_by=row.get("generated_by"),
            generated_at=row.get("generated_at"),
            download_signed_url=signed_url,
            expires_in=self.settings.signed_url_expires_seconds if signed_url else None,
            inspection_date=insp.get("inspection_date"),
            airport_name=airport.get("airport_name"),
            airport_code=airport.get("airport_code"),
            runway_identifier=runway.get("runway_identifier"),
            runway_section=insp.get("runway_section"),
            includes_demo=includes_demo,
        )

    async def list_reports(
        self, user: AuthenticatedUser, *, inspection_id: Optional[str] = None
    ) -> List[ReportOut]:
        rows = await self.gateway.list_reports(user.raw_token, inspection_id=inspection_id)
        return [await self._to_report_out(r, user.raw_token) for r in rows]

    async def get_report_download(self, report_id: str, user: AuthenticatedUser) -> ReportOut:
        row = await self.gateway.get_report(report_id, user.raw_token)
        if not row:
            raise NotFoundError("Report not found")
        return await self._to_report_out(row, user.raw_token)

    async def _fetch_preview_images(
        self, inspection: Dict[str, Any], user_token: str
    ) -> List[Tuple[str, bytes]]:
        blobs: List[Tuple[str, bytes]] = []
        for img in (inspection.get("inspection_images") or [])[:4]:
            bucket = (
                self.settings.supabase_bucket_annotated
                if img.get("annotated_image_path")
                else self.settings.supabase_bucket_originals
            )
            path = img.get("annotated_image_path") or img.get("original_image_path")
            if not path:
                continue
            try:
                signed = await self.gateway.create_signed_url(
                    bucket, path, expires_in=120, user_token=user_token
                )
                if not signed or "example.supabase.co" in signed:
                    continue
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(signed)
                if resp.status_code == 200 and len(resp.content) <= 10 * 1024 * 1024:
                    label = f"{img.get('original_filename', 'Image')} ({img.get('inference_mode') or 'uploaded'})"
                    blobs.append((label, resp.content))
            except Exception:
                continue
        return blobs

    async def generate_report(self, inspection_id: str, user: AuthenticatedUser) -> ReportOut:
        inspection = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not inspection:
            raise NotFoundError("Inspection not found")
        if inspection.get("user_id") != user.user_id and user.role != "admin":
            raise AuthorizationError("Only the inspection owner or an admin can generate reports")

        report_id = str(uuid4())
        image_blobs = await self._fetch_preview_images(inspection, user.raw_token)
        pdf_bytes = build_inspection_pdf(
            inspection,
            report_id=report_id,
            generated_by_label=user.full_name or user.email or user.user_id,
            image_blobs=image_blobs,
        )

        storage_path = f"{inspection['user_id']}/{inspection_id}/report_{report_id}.pdf"
        await self.gateway.upload_storage_object(
            self.settings.supabase_bucket_reports,
            storage_path,
            pdf_bytes,
            "application/pdf",
            user.raw_token,
        )

        stored = await self.gateway.insert_report(
            {
                "id": report_id,
                "inspection_id": inspection_id,
                "report_storage_path": storage_path,
                "generated_by": user.user_id,
            },
            user.raw_token,
        )
        return await self._to_report_out(stored, user.raw_token, insp_override=inspection)

    async def delete_report(self, report_id: str, user: AuthenticatedUser) -> None:
        row = await self.gateway.get_report(report_id, user.raw_token)
        if not row:
            raise NotFoundError("Report not found")
        insp = row.get("inspections") or {}
        if insp.get("user_id") != user.user_id and user.role != "admin":
            raise AuthorizationError("Only the inspection owner or an admin can delete reports")
        await self.gateway.delete_storage_object(
            self.settings.supabase_bucket_reports,
            row["report_storage_path"],
            user.raw_token,
        )
        await self.gateway.delete_report(report_id, user.raw_token)
