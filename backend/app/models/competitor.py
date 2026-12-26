"""Competitor ORM model with PostGIS point geometry (SRID 4326) and spatial index."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import (
    Base,
    DEFAULT_WGS84_SRID,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    postgis_geometry,
)
from app.models.constants import WEBSITE_STATUSES, sql_in_list

if TYPE_CHECKING:
    from app.models.lead import Lead
    from app.models.search_query import SearchQuery


class Competitor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "competitors"
    __table_args__ = (
        CheckConstraint(
            f"website_status IN ({sql_in_list(WEBSITE_STATUSES)})",
            name="valid_website_status",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="valid_latitude",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="valid_longitude",
        ),
        Index(
            "uq_competitors_search_source_record",
            "search_id",
            "source",
            "source_record_id",
            unique=True,
            postgresql_where=text("source_record_id IS NOT NULL"),
        ),
        Index("ix_competitors_search_website_status", "search_id", "website_status"),
    )

    search_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("search_queries.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    business_name: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    district: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_point: Mapped[Any | None] = mapped_column(
        postgis_geometry("POINT", srid=DEFAULT_WGS84_SRID, spatial_index=True),
        nullable=True,
    )
    source: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    source_record_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    website_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="unknown",
        server_default="unknown",
    )
    website_status_label: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Not Verified",
        server_default="Not Verified",
    )
    opportunity_classification: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Not Verified",
        server_default="Not Verified",
        index=True,
    )
    website_analysis: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    search_query: Mapped[SearchQuery] = relationship(back_populates="competitors")
    leads: Mapped[list[Lead]] = relationship(back_populates="competitor")
