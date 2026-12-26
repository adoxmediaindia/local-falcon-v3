"""Health and database connectivity endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.core.cache import provider_cache
from app.core.config import Settings, get_settings
from app.schemas.health import DatabaseHealthInfo, HealthResponse
from app.services.health_service import build_health_response, check_database_health

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    summary="API and database health status",
    description=(
        "Reports live API status alongside real PostgreSQL and PostGIS "
        "connectivity. Never returns fabricated database health."
    ),
)
def get_health(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    health = build_health_response(settings)
    if health.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return health


@router.get(
    "/db",
    response_model=DatabaseHealthInfo,
    summary="PostgreSQL and PostGIS connectivity check",
    description=(
        "Executes a real SELECT 1 query and verifies the PostGIS extension "
        "when DATABASE_URL is configured. Returns HTTP 503 if unconfigured, "
        "unreachable, or missing required PostGIS."
    ),
)
def get_database_health(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> DatabaseHealthInfo:
    db_info = check_database_health(settings)
    db_ready = db_info.status == "connected" and (
        not settings.POSTGIS_REQUIRED or db_info.postgis_status == "available"
    )
    if not db_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return db_info


@router.get(
    "/cache",
    summary="Redis / cache adapter health status",
    description=(
        "Reports live Redis connectivity when REDIS_URL is configured, or "
        "explicitly indicates bounded in-memory fallback mode."
    ),
)
def get_cache_health() -> dict[str, object]:
    return provider_cache.health()
