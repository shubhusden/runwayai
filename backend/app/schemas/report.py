"""Schemas for Phase 8 ReportLab PDF inspection reports."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ReportCreateIn(BaseModel):
    inspection_id: str


class ReportOut(BaseModel):
    id: str
    inspection_id: str
    report_storage_path: str
    generated_by: Optional[str] = None
    generated_at: Optional[datetime] = None
    download_signed_url: Optional[str] = None
    expires_in: Optional[int] = None
    inspection_date: Optional[str] = None
    airport_name: Optional[str] = None
    airport_code: Optional[str] = None
    runway_identifier: Optional[str] = None
    runway_section: Optional[str] = None
    includes_demo: bool = False
