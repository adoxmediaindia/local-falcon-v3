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


@router.get(
    "/schema",
    summary="Non-secret database schema & Alembic migration readiness check",
    description=(
        "Reports whether core authentication tables exist and the current "
        "alembic_version revision. Never exposes credentials or user data."
    ),
)
def get_schema_health(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError

    from app.db.session import get_engine

    if not settings.is_database_configured:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "ready": False,
            "alembic_revision": None,
            "tables": {"users": False, "auth_sessions": False},
            "error": "DATABASE_URL is not configured.",
        }

    engine = get_engine(settings)
    if engine is None:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "ready": False,
            "alembic_revision": None,
            "tables": {"users": False, "auth_sessions": False},
            "error": "Database engine unavailable.",
        }

    try:
        with engine.connect() as conn:
            found_tables = {
                row[0]
                for row in conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public' "
                        "AND table_name IN ('users', 'auth_sessions', 'alembic_version')"
                    )
                )
            }
            revision: str | None = None
            if "alembic_version" in found_tables:
                rev_row = conn.execute(
                    text("SELECT version_num FROM alembic_version LIMIT 1")
                ).first()
                revision = str(rev_row[0]) if rev_row and rev_row[0] else None

        users_ok = "users" in found_tables
        sessions_ok = "auth_sessions" in found_tables
        ready = users_ok and sessions_ok
        if not ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "ready": ready,
            "alembic_revision": revision,
            "tables": {"users": users_ok, "auth_sessions": sessions_ok},
            "error": None if ready else "Required auth tables are missing (migrations pending).",
        }
    except SQLAlchemyError as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "ready": False,
            "alembic_revision": None,
            "tables": {"users": False, "auth_sessions": False},
            "error": f"Schema check failed ({type(exc).__name__}).",
        }
