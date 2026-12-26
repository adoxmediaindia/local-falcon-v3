"""Health check response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DbStatus = Literal["connected", "unconfigured", "unreachable"]
PostgisStatus = Literal["available", "missing", "unknown"]
ApiStatus = Literal["ok", "degraded"]


class DatabaseHealthInfo(BaseModel):
    configured: bool
    status: DbStatus
    driver: str = "psycopg"
    host: str | None = None
    port: int | None = None
    database: str | None = None
    postgis_required: bool = True
    postgis_status: PostgisStatus = "unknown"
    postgis_version: str | None = None
    latency_ms: float | None = None
    error: str | None = Field(
        default=None,
        description="Safe diagnostic message without credentials or secrets.",
    )


class HealthResponse(BaseModel):
    status: ApiStatus
    service: str
    version: str
    environment: str
    api_prefix: str
    timestamp: datetime
    database: DatabaseHealthInfo
