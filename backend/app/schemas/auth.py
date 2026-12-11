"""Authentication and user profile schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


UserRole = Literal["inspector", "admin", "researcher", "viewer"]


class ProfileOut(BaseModel):
    id: str
    email: str
    full_name: str = ""
    role: UserRole = "inspector"
    created_at: Optional[datetime] = None


class ProfileUpdate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)


class UserRoleUpdate(BaseModel):
    role: UserRole
