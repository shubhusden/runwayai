"""Shared helpers for RunwayAI backend tests."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

import jwt

TEST_JWT_SECRET = "test-supabase-jwt-secret-must-be-at-least-32-bytes"


def make_supabase_jwt(
    user_id: str,
    email: str = "inspector@runwayai.test",
    role: str = "inspector",
    full_name: str = "Test Inspector",
) -> str:
    now = int(datetime.now(timezone.utc).timestamp())
    payload = {
        "sub": user_id,
        "email": email,
        "aud": "authenticated",
        "exp": now + 3600,
        "iat": now,
        "user_metadata": {"role": role, "full_name": full_name},
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")


class InMemorySupabaseGateway:
    """In-memory test double mirroring SupabaseGateway behavior."""

    def __init__(self) -> None:
        self.profiles: Dict[str, Dict[str, Any]] = {}
        self.airports: Dict[str, Dict[str, Any]] = {}
        self.runways: Dict[str, Dict[str, Any]] = {}
        self.inspections: Dict[str, Dict[str, Any]] = {}
        self.images: Dict[str, Dict[str, Any]] = {}
        self.deleted_objects: List[tuple[str, str]] = []
        self.defects: Dict[str, Dict[str, Any]] = {}
        self.uploaded_objects: Dict[tuple[str, str], bytes] = {}

    async def get_profile(self, user_id: str, _user_token: str) -> Optional[Dict[str, Any]]:
        return self.profiles.get(user_id)

    async def update_profile(self, user_id: str, full_name: str, _user_token: str) -> Dict[str, Any]:
        profile = self.profiles[user_id]
        profile["full_name"] = full_name
        return profile

    async def list_airports(self, _user_token: str) -> List[Dict[str, Any]]:
        return list(self.airports.values())

    async def find_airport_by_name(self, airport_name: str, _user_token: str) -> Optional[Dict[str, Any]]:
        target = airport_name.strip().lower()
        return next((a for a in self.airports.values() if a["airport_name"].lower() == target), None)

    async def create_airport(self, payload: Dict[str, Any], _user_token: str) -> Dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "created_at": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        self.airports[row["id"]] = row
        return row

    async def list_runways(self, airport_id: str, _user_token: str) -> List[Dict[str, Any]]:
        return [r for r in self.runways.values() if r["airport_id"] == airport_id]

    async def find_runway(
        self, airport_id: str, runway_identifier: str, _user_token: str
    ) -> Optional[Dict[str, Any]]:
        target = runway_identifier.strip().upper()
        return next(
            (
                r
                for r in self.runways.values()
                if r["airport_id"] == airport_id and r["runway_identifier"].upper() == target
            ),
            None,
        )

    async def create_runway(self, payload: Dict[str, Any], _user_token: str) -> Dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "created_at": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        self.runways[row["id"]] = row
        return row

    def _hydrate_inspection(self, row: Dict[str, Any]) -> Dict[str, Any]:
        airport = self.airports.get(row["airport_id"])
        runway = self.runways.get(row["runway_id"])
        imgs = [img for img in self.images.values() if img["inspection_id"] == row["id"]]
        return {
            **row,
            "airports": airport,
            "runways": runway,
            "inspection_images": imgs,
            "defects": [d for d in self.defects.values() if d["inspection_id"] == row["id"]],
        }

    async def list_inspections(
        self,
        _user_token: str,
        *,
        airport_id: Optional[str] = None,
        runway_id: Optional[str] = None,
        status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        rows = [self._hydrate_inspection(r) for r in self.inspections.values()]
        if airport_id:
            rows = [r for r in rows if r["airport_id"] == airport_id]
        if runway_id:
            rows = [r for r in rows if r["runway_id"] == runway_id]
        if status:
            rows = [r for r in rows if r["status"] == status]
        if date_from:
            rows = [r for r in rows if r["inspection_date"] >= date_from]
        if date_to:
            rows = [r for r in rows if r["inspection_date"] <= date_to]
        return rows

    async def get_inspection(self, inspection_id: str, _user_token: str) -> Optional[Dict[str, Any]]:
        row = self.inspections.get(inspection_id)
        return self._hydrate_inspection(row) if row else None

    async def create_inspection(self, payload: Dict[str, Any], _user_token: str) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        row = {
            "id": str(uuid4()),
            "created_at": now,
            "updated_at": now,
            **payload,
        }
        self.inspections[row["id"]] = row
        return row

    async def update_inspection(
        self, inspection_id: str, payload: Dict[str, Any], _user_token: str
    ) -> Optional[Dict[str, Any]]:
        row = self.inspections.get(inspection_id)
        if not row:
            return None
        row.update(payload)
        row["updated_at"] = datetime.now(timezone.utc).isoformat()
        return row

    async def delete_inspection(self, inspection_id: str, _user_token: str) -> None:
        self.inspections.pop(inspection_id, None)
        for img_id in [k for k, v in self.images.items() if v["inspection_id"] == inspection_id]:
            self.images.pop(img_id, None)

    async def register_inspection_image(self, payload: Dict[str, Any], _user_token: str) -> Dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        self.images[row["id"]] = row
        return row

    async def delete_inspection_image(self, image_id: str, _user_token: str) -> None:
        self.images.pop(image_id, None)

    async def create_signed_url(
        self, bucket: str, object_path: str, **_kwargs: Any
    ) -> Optional[str]:
        return f"https://example.supabase.co/storage/v1/object/sign/{bucket}/{object_path}?token=test"

    async def delete_storage_object(
        self, bucket: str, object_path: str, _user_token: Optional[str] = None
    ) -> None:
        self.deleted_objects.append((bucket, object_path))

    async def update_inspection_image(
        self, image_id: str, payload: Dict[str, Any], _user_token: str
    ) -> Optional[Dict[str, Any]]:
        row = self.images.get(image_id)
        if row is not None:
            row.update(payload)
        return row

    async def replace_image_defects(
        self, image_id: str, rows: List[Dict[str, Any]], _user_token: str
    ) -> List[Dict[str, Any]]:
        for key in [k for k, v in self.defects.items() if v["image_id"] == image_id]:
            self.defects.pop(key)
        stored = []
        for r in rows:
            # Mirror the 0003 migration CHECK constraint.
            assert not (r["is_demo"] and r["confidence_score"] is not None)
            row = {"id": str(uuid4()), "created_at": datetime.now(timezone.utc).isoformat(), **r}
            self.defects[row["id"]] = row
            stored.append(row)
        return stored

    async def upload_storage_object(
        self, bucket: str, object_path: str, content: bytes, content_type: str, _user_token: Optional[str] = None
    ) -> None:
        self.uploaded_objects[(bucket, object_path)] = content


class FakeInferenceClient:
    """Stands in for InferenceClient; returns a canned service response."""

    def __init__(self, mode: str = "demo") -> None:
        self.mode = mode
        self.calls: List[str] = []
        self.error: Optional[Exception] = None

    @property
    def is_configured(self) -> bool:
        return True

    async def detect(self, image_url: str, *, return_annotated: bool = True) -> Dict[str, Any]:
        self.calls.append(image_url)
        if self.error:
            raise self.error
        demo = self.mode == "demo"
        bbox = {"x1": 10, "y1": 20, "x2": 110, "y2": 220, "x1_norm": 0.005, "y1_norm": 0.0185,
                "x2_norm": 0.057, "y2_norm": 0.2037}
        return {
            "inference_mode": self.mode,
            "model_version": "demo-heuristic-v1" if demo else "runway-yolo11n-640-20261207-1830",
            "demo_notice": "DEMO MODE" if demo else None,
            "image": {"width_px": 1920, "height_px": 1080, "original_format": "jpeg",
                      "exif_orientation_applied": False, "sha256": "abc"},
            "detections": [
                {"category": "surface_crack", "class_name": "demo_elongated_dark_region" if demo else "surface_crack",
                 "confidence": None if demo else 0.81, "bbox": bbox, "area_px": 20000, "area_ratio": 0.0096,
                 "is_demo": demo},
                {"category": "not_a_category", "class_name": "x", "confidence": None, "bbox": bbox,
                 "area_px": 1, "area_ratio": 0.0, "is_demo": demo},
            ],
            "warnings": [],
            "timing_ms": {"total": 12.0},
            "annotated_image_jpeg_base64": "/9j/AAAA",
        }
