"""Inspection management and storage validation business logic."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.core.security import AuthenticatedUser, require_writer
from app.integrations.supabase_client import SupabaseGateway
from app.schemas.inspection import (
    ImageSignedUrlsOut,
    InspectionCreate,
    InspectionDetailOut,
    InspectionImageOut,
    InspectionImageRegister,
    InspectionOut,
    InspectionUpdate,
)

ALLOWED_CONTENT_TYPES = {
    "jpg": {"image/jpeg", "image/jpg"},
    "jpeg": {"image/jpeg", "image/jpg"},
    "png": {"image/png"},
    "webp": {"image/webp"},
}


class InspectionService:
    """Coordinates inspection CRUD, RBAC ownership checks, and signed storage metadata."""

    def __init__(self, gateway: SupabaseGateway, settings: Settings) -> None:
        self.gateway = gateway
        self.settings = settings

    @staticmethod
    def _can_modify(inspection: Dict[str, Any], user: AuthenticatedUser) -> bool:
        return inspection.get("user_id") == user.user_id or user.role == "admin"

    @staticmethod
    def _to_inspection_out(row: Dict[str, Any]) -> InspectionOut:
        airport = row.get("airports") or {}
        runway = row.get("runways") or {}
        images = row.get("inspection_images") or []
        raw_defects = row.get("defects") or []
        if isinstance(raw_defects, list):
            live_defects = [d for d in raw_defects if d.get("review_status") != "false_positive"]
            defect_count = len(live_defects)
            critical_high_count = sum(
                1 for d in live_defects if d.get("severity") in {"critical", "high"}
            )
        else:
            defect_count = int(row.get("defect_count", 0))
            critical_high_count = int(row.get("critical_high_count", 0))
        return InspectionOut(
            id=row["id"],
            user_id=row["user_id"],
            airport_id=row["airport_id"],
            runway_id=row["runway_id"],
            airport_name=airport.get("airport_name") or row.get("airport_name"),
            airport_code=airport.get("airport_code") or row.get("airport_code"),
            runway_identifier=runway.get("runway_identifier") or row.get("runway_identifier"),
            inspection_date=row["inspection_date"],
            runway_section=row["runway_section"],
            notes=row.get("notes"),
            status=row["status"],
            image_count=len(images) if isinstance(images, list) else int(row.get("image_count", 0)),
            defect_count=defect_count,
            critical_high_count=critical_high_count,
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
        )

    async def list_inspections(
        self,
        user: AuthenticatedUser,
        *,
        search: Optional[str] = None,
        mine_only: bool = False,
        airport_id: Optional[str] = None,
        runway_id: Optional[str] = None,
        status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> List[InspectionOut]:
        # When searching across joined fields in Python, fetch the filtered set first
        # so pagination slices the matched items accurately.
        has_search = bool(search and search.strip())
        rows = await self.gateway.list_inspections(
            user.raw_token,
            user_id=user.user_id if mine_only else None,
            airport_id=airport_id,
            runway_id=runway_id,
            status=status,
            date_from=date_from,
            date_to=date_to,
            limit=None if has_search else limit,
            offset=0 if has_search else offset,
        )
        items = [self._to_inspection_out(r) for r in rows]
        if has_search:
            q = search.strip().lower()  # type: ignore[union-attr]
            items = [
                item
                for item in items
                if q in (item.airport_name or "").lower()
                or q in (item.airport_code or "").lower()
                or q in (item.runway_identifier or "").lower()
                or q in item.runway_section.lower()
                or q in (item.notes or "").lower()
            ]
            if limit is not None:
                items = items[offset : offset + limit]
            elif offset:
                items = items[offset:]
        return items

    async def create_inspection(
        self, payload: InspectionCreate, user: AuthenticatedUser
    ) -> InspectionDetailOut:
        require_writer(user, "Viewer accounts have read-only access")

        airport_id = payload.airport_id
        runway_id = payload.runway_id

        if not airport_id and payload.airport_name:
            existing_airport = await self.gateway.find_airport_by_name(
                payload.airport_name, user.raw_token
            )
            if existing_airport:
                airport_id = existing_airport["id"]
            else:
                created_airport = await self.gateway.create_airport(
                    {
                        "airport_name": payload.airport_name.strip(),
                        "airport_code": payload.airport_code.strip().upper() if payload.airport_code else None,
                        "created_by": user.user_id,
                    },
                    user.raw_token,
                )
                airport_id = created_airport["id"]

        if not runway_id and airport_id and payload.runway_identifier:
            existing_runway = await self.gateway.find_runway(
                airport_id, payload.runway_identifier, user.raw_token
            )
            if existing_runway:
                runway_id = existing_runway["id"]
            else:
                created_runway = await self.gateway.create_runway(
                    {
                        "airport_id": airport_id,
                        "runway_identifier": payload.runway_identifier.strip().upper(),
                    },
                    user.raw_token,
                )
                runway_id = created_runway["id"]

        created = await self.gateway.create_inspection(
            {
                "user_id": user.user_id,
                "airport_id": airport_id,
                "runway_id": runway_id,
                "inspection_date": payload.inspection_date.isoformat(),
                "runway_section": payload.runway_section.strip(),
                "notes": payload.notes.strip() if payload.notes else None,
                "status": "draft",
            },
            user.raw_token,
        )
        return await self.get_inspection_detail(created["id"], user)

    async def get_inspection_detail(
        self, inspection_id: str, user: AuthenticatedUser
    ) -> InspectionDetailOut:
        row = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not row:
            raise NotFoundError("Inspection not found")

        base = self._to_inspection_out(row)
        raw_images = row.get("inspection_images") or []
        defects_by_image: Dict[str, List[Dict[str, Any]]] = {}
        for defect in row.get("defects") or []:
            defects_by_image.setdefault(defect["image_id"], []).append(defect)
        images_out: List[InspectionImageOut] = []

        for img in raw_images:
            orig_signed, ann_signed, expires_at = await self._sign_image_urls(img, user.raw_token)

            images_out.append(
                InspectionImageOut(
                    id=img["id"],
                    inspection_id=img["inspection_id"],
                    original_image_path=img["original_image_path"],
                    annotated_image_path=img.get("annotated_image_path"),
                    original_filename=img["original_filename"],
                    content_type=img["content_type"],
                    file_size_bytes=img["file_size_bytes"],
                    width_px=img.get("width_px"),
                    height_px=img.get("height_px"),
                    inference_mode=img.get("inference_mode"),
                    model_version=img.get("model_version"),
                    uploaded_at=img.get("uploaded_at"),
                    analyzed_at=img.get("analyzed_at"),
                    analysis_params=img.get("analysis_params"),
                    original_signed_url=orig_signed,
                    annotated_signed_url=ann_signed,
                    signed_url_expires_at=expires_at,
                    defects=defects_by_image.get(img["id"], []),
                )
            )

        return InspectionDetailOut(**base.model_dump(), images=images_out)

    async def _sign_image_urls(
        self, img: Dict[str, Any], user_token: str
    ) -> tuple[Optional[str], Optional[str], Optional[datetime]]:
        expires_in = self.settings.signed_url_expires_seconds
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        orig_signed = None
        ann_signed = None
        try:
            orig_signed = await self.gateway.create_signed_url(
                self.settings.supabase_bucket_originals,
                img["original_image_path"],
                expires_in=expires_in,
                user_token=user_token,
            )
        except Exception:
            orig_signed = None

        if img.get("annotated_image_path"):
            try:
                ann_signed = await self.gateway.create_signed_url(
                    self.settings.supabase_bucket_annotated,
                    img["annotated_image_path"],
                    expires_in=expires_in,
                    user_token=user_token,
                )
            except Exception:
                ann_signed = None

        return orig_signed, ann_signed, expires_at if (orig_signed or ann_signed) else None

    async def refresh_image_signed_urls(
        self, inspection_id: str, image_id: str, user: AuthenticatedUser
    ) -> ImageSignedUrlsOut:
        """Mint fresh short-lived signed URLs for a visible inspection image."""
        existing = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not existing:
            raise NotFoundError("Inspection not found")
        target = next(
            (img for img in existing.get("inspection_images") or [] if img["id"] == image_id),
            None,
        )
        if not target:
            raise NotFoundError("Inspection image not found")

        orig_signed, ann_signed, expires_at = await self._sign_image_urls(target, user.raw_token)
        return ImageSignedUrlsOut(
            inspection_id=inspection_id,
            image_id=image_id,
            original_signed_url=orig_signed,
            annotated_signed_url=ann_signed,
            expires_in=self.settings.signed_url_expires_seconds,
            expires_at=expires_at or (datetime.now(timezone.utc) + timedelta(seconds=self.settings.signed_url_expires_seconds)),
        )

    async def update_inspection(
        self, inspection_id: str, payload: InspectionUpdate, user: AuthenticatedUser
    ) -> InspectionDetailOut:
        existing = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not existing:
            raise NotFoundError("Inspection not found")
        if not self._can_modify(existing, user):
            raise AuthorizationError("You do not have permission to edit this inspection")

        patch_data: Dict[str, Any] = {}
        if payload.inspection_date is not None:
            patch_data["inspection_date"] = payload.inspection_date.isoformat()
        if payload.runway_section is not None:
            patch_data["runway_section"] = payload.runway_section.strip()
        if payload.notes is not None:
            patch_data["notes"] = payload.notes.strip() or None
        if payload.status is not None:
            patch_data["status"] = payload.status

        if patch_data:
            await self.gateway.update_inspection(inspection_id, patch_data, user.raw_token)

        return await self.get_inspection_detail(inspection_id, user)

    async def delete_inspection(self, inspection_id: str, user: AuthenticatedUser) -> None:
        existing = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not existing:
            raise NotFoundError("Inspection not found")
        if not self._can_modify(existing, user):
            raise AuthorizationError("You do not have permission to delete this inspection")

        for img in existing.get("inspection_images") or []:
            if img.get("original_image_path"):
                await self.gateway.delete_storage_object(
                    self.settings.supabase_bucket_originals,
                    img["original_image_path"],
                    user.raw_token,
                )
            if img.get("annotated_image_path"):
                await self.gateway.delete_storage_object(
                    self.settings.supabase_bucket_annotated,
                    img["annotated_image_path"],
                    user.raw_token,
                )

        try:
            reports = await self.gateway.list_reports_for_inspection(inspection_id, user.raw_token)
        except Exception:
            reports = []
        for report in reports:
            if report.get("report_storage_path"):
                await self.gateway.delete_storage_object(
                    self.settings.supabase_bucket_reports,
                    report["report_storage_path"],
                    user.raw_token,
                )

        await self.gateway.delete_inspection(inspection_id, user.raw_token)

    def _validate_image_registration(
        self, inspection_id: str, payload: InspectionImageRegister, user: AuthenticatedUser
    ) -> None:
        if payload.file_size_bytes > self.settings.max_upload_size_bytes:
            raise ValidationError(
                f"File exceeds maximum allowed size of {self.settings.max_upload_size_mb} MB"
            )

        ext = PurePosixPath(payload.original_filename).suffix.lower().lstrip(".")
        if ext not in self.settings.allowed_extensions_set:
            raise ValidationError(
                f"Unsupported file extension '.{ext}'. Allowed: {', '.join(sorted(self.settings.allowed_extensions_set))}"
            )

        allowed_mimes = ALLOWED_CONTENT_TYPES.get(ext, set())
        if payload.content_type.lower() not in allowed_mimes:
            raise ValidationError(
                f"Content-Type '{payload.content_type}' does not match extension '.{ext}'"
            )

        normalized = payload.storage_path.strip().replace("\\", "/")
        if ".." in normalized or normalized.startswith("/"):
            raise ValidationError("Invalid storage path")

        expected_prefix = f"{user.user_id}/{inspection_id}/"
        if not normalized.startswith(expected_prefix):
            raise AuthorizationError(
                f"Storage path must reside under '{expected_prefix}'"
            )

    async def register_image(
        self,
        inspection_id: str,
        payload: InspectionImageRegister,
        user: AuthenticatedUser,
    ) -> InspectionImageOut:
        existing = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not existing:
            raise NotFoundError("Inspection not found")
        if not self._can_modify(existing, user):
            raise AuthorizationError("You do not have permission to attach images to this inspection")

        self._validate_image_registration(inspection_id, payload, user)

        record = await self.gateway.register_inspection_image(
            {
                "inspection_id": inspection_id,
                "original_image_path": payload.storage_path.strip(),
                "original_filename": payload.original_filename.strip(),
                "content_type": payload.content_type.lower(),
                "file_size_bytes": payload.file_size_bytes,
                "width_px": payload.width_px,
                "height_px": payload.height_px,
            },
            user.raw_token,
        )

        if existing.get("status") == "draft":
            await self.gateway.update_inspection(inspection_id, {"status": "uploaded"}, user.raw_token)

        signed_url, _, expires_at = await self._sign_image_urls(record, user.raw_token)

        return InspectionImageOut(
            **record,
            original_signed_url=signed_url,
            signed_url_expires_at=expires_at,
        )

    async def delete_image(
        self, inspection_id: str, image_id: str, user: AuthenticatedUser
    ) -> None:
        existing = await self.gateway.get_inspection(inspection_id, user.raw_token)
        if not existing:
            raise NotFoundError("Inspection not found")
        if not self._can_modify(existing, user):
            raise AuthorizationError("You do not have permission to delete this image")

        target = next(
            (img for img in existing.get("inspection_images") or [] if img["id"] == image_id),
            None,
        )
        if not target:
            raise NotFoundError("Inspection image not found")

        await self.gateway.delete_storage_object(
            self.settings.supabase_bucket_originals,
            target["original_image_path"],
            user.raw_token,
        )
        if target.get("annotated_image_path"):
            await self.gateway.delete_storage_object(
                self.settings.supabase_bucket_annotated,
                target["annotated_image_path"],
                user.raw_token,
            )
        await self.gateway.delete_inspection_image(image_id, user.raw_token)
