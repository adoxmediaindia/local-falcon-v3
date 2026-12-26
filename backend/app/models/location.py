"""Location ORM model with PostGIS boundary geometry (SRID 4326)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, DEFAULT_WGS84_SRID, TimestampMixin, UUIDPrimaryKeyMixin, postgis_geometry
from app.models.constants import LOCATION_TYPES, sql_in_list

if TYPE_CHECKING:
    from app.models.search_query import SearchQuery


class Location(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint(
            f"location_type IN ({sql_in_list(LOCATION_TYPES)})",
            name="valid_location_type",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="valid_latitude",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="valid_longitude",
        ),
        UniqueConstraint(
            "normalized_name",
            "location_type",
            "parent_location_id",
            name="location_identity",
        ),
        Index("ix_locations_type_normalized", "location_type", "normalized_name"),
        Index(
            "uq_locations_source_record_id",
            "source_record_id",
            unique=True,
            postgresql_where=text("source_record_id IS NOT NULL"),
        ),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
    )
    location_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )
    parent_location_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("locations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Use GEOMETRY (SRID 4326) so both Polygon and MultiPolygon administrative
    # boundaries can be stored accurately with a GiST spatial index.
    boundary_geometry: Mapped[Any | None] = mapped_column(
        postgis_geometry("GEOMETRY", srid=DEFAULT_WGS84_SRID, spatial_index=True),
        nullable=True,
    )
    data_source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_record_id: Mapped[str | None] = mapped_column(
        String(160),
        nullable=True,
        index=True,
    )

    # Relationships
    parent: Mapped[Location | None] = relationship(
        remote_side="Location.id",
        back_populates="children",
    )
    children: Mapped[list[Location]] = relationship(back_populates="parent")
    search_queries: Mapped[list[SearchQuery]] = relationship(back_populates="location")
