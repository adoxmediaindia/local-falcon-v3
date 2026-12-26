"""Real health and database/PostGIS connectivity probe service."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import time

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import get_engine
from app.schemas.health import ApiStatus, DatabaseHealthInfo, HealthResponse

logger = logging.getLogger(__name__)


def check_database_health(settings: Settings) -> DatabaseHealthInfo:
    """Execute a live connectivity check against PostgreSQL and inspect PostGIS.

    Never fabricates a healthy response:
    - If DATABASE_URL is unset -> status="unconfigured"
    - If connecting or querying fails -> status="unreachable" with a safe error summary
    - If connected -> runs SELECT 1 and checks pg_extension for PostGIS
    """
    target = settings.safe_database_target()
    host = target.get("host") if isinstance(target.get("host"), str) else None
    port = target.get("port") if isinstance(target.get("port"), int) else None
    database = target.get("database") if isinstance(target.get("database"), str) else None

    if not settings.is_database_configured:
        return DatabaseHealthInfo(
            configured=False,
            status="unconfigured",
            driver="psycopg",
            host=None,
            port=None,
            database=None,
            postgis_required=settings.POSTGIS_REQUIRED,
            postgis_status="unknown",
            error="DATABASE_URL is not configured. Database connection pending.",
        )

    engine = get_engine(settings)
    if engine is None:
        return DatabaseHealthInfo(
            configured=False,
            status="unconfigured",
            driver="psycopg",
            postgis_required=settings.POSTGIS_REQUIRED,
            postgis_status="unknown",
            error="Database engine is unavailable because DATABASE_URL is unset.",
        )

    started_at = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            ext_row = conn.execute(
                text(
                    "SELECT extversion FROM pg_extension "
                    "WHERE extname = 'postgis' LIMIT 1"
                )
            ).first()
        latency_ms = round((time.perf_counter() - started_at) * 1000.0, 2)

        if ext_row is not None and ext_row[0]:
            return DatabaseHealthInfo(
                configured=True,
                status="connected",
                driver="psycopg",
                host=host,
                port=port,
                database=database,
                postgis_required=settings.POSTGIS_REQUIRED,
                postgis_status="available",
                postgis_version=str(ext_row[0]),
                latency_ms=latency_ms,
            )

        return DatabaseHealthInfo(
            configured=True,
            status="connected",
            driver="psycopg",
            host=host,
            port=port,
            database=database,
            postgis_required=settings.POSTGIS_REQUIRED,
            postgis_status="missing",
            latency_ms=latency_ms,
            error="PostGIS extension is not installed in the target database.",
        )
    except SQLAlchemyError as exc:
        latency_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
        error_type = type(exc).__name__
        logger.error(
            "Database health check failed",
            extra={
                "error_type": error_type,
                "host": host,
                "port": port,
                "database": database,
                "latency_ms": latency_ms,
            },
        )
        return DatabaseHealthInfo(
            configured=True,
            status="unreachable",
            driver="psycopg",
            host=host,
            port=port,
            database=database,
            postgis_required=settings.POSTGIS_REQUIRED,
            postgis_status="unknown",
            latency_ms=latency_ms,
            error=f"Database connection failed ({error_type}). Check server logs for details.",
        )


def build_health_response(settings: Settings) -> HealthResponse:
    """Assemble overall API health reflecting real database and PostGIS readiness."""
    db_info = check_database_health(settings)

    is_healthy = db_info.status == "connected" and (
        not settings.POSTGIS_REQUIRED or db_info.postgis_status == "available"
    )
    overall_status: ApiStatus = "ok" if is_healthy else "degraded"

    return HealthResponse(
        status=overall_status,
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        api_prefix=settings.API_V1_PREFIX,
        timestamp=datetime.now(timezone.utc),
        database=db_info,
    )
