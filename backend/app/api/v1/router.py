"""Root v1 router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import airports, analysis, auth, comparisons, defects, health, inspections, reports, severity

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(airports.router)
api_router.include_router(inspections.router)
api_router.include_router(defects.router)
api_router.include_router(analysis.router)
api_router.include_router(severity.router)
api_router.include_router(comparisons.router)
api_router.include_router(reports.router)
