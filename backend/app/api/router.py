"""Top-level API v1 router aggregator."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.crm import router as crm_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.health import router as health_router
from app.api.v1.market_opportunity import router as market_opportunity_router
from app.api.v1.reports import router as reports_router
from app.api.v1.search import router as search_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(search_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(market_opportunity_router)
api_v1_router.include_router(crm_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(admin_router)
