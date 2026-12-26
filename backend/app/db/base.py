"""SQLAlchemy 2.x DeclarativeBase and PostGIS-compatible schema conventions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from geoalchemy2 import Geometry
from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import Uuid

# Deterministic constraint naming convention for clean Alembic migrations
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

DEFAULT_WGS84_SRID = 4326


def postgis_geometry(
    geometry_type: str,
    srid: int = DEFAULT_WGS84_SRID,
    spatial_index: bool = True,
) -> Geometry[Any]:
    """Helper for defining PostGIS geometry columns (POINT, POLYGON, MULTIPOLYGON, etc.)."""
    return Geometry(
        geometry_type=geometry_type,
        srid=srid,
        spatial_index=spatial_index,
    )


class Base(DeclarativeBase):
    """Shared SQLAlchemy 2.x declarative base registered with Alembic."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPrimaryKeyMixin:
    """Reusable UUID primary key column."""

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )


class TimestampMixin:
    """Reusable UTC created/updated timestamp columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
