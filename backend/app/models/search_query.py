"""SearchQuery ORM model enforcing radius vs administrative targeting invariants."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.constants import (
    BUSINESS_TYPES,
    SEARCH_STATUSES,
    SUPPORTED_LANGUAGES,
    TARGETING_MODES,
    sql_in_list,
)

if TYPE_CHECKING:
    from app.models.competitor import Competitor
    from app.models.location import Location
    from app.models.report import Report
    from app.models.search_metric import SearchMetric
    from app.models.user import User


class SearchQuery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "search_queries"
    __table_args__ = (
        CheckConstraint(
            f"business_type IN ({sql_in_list(BUSINESS_TYPES)})",
            name="valid_business_type",
        ),
        CheckConstraint(
            f"targeting_mode IN ({sql_in_list(TARGETING_MODES)})",
            name="valid_targeting_mode",
        ),
        CheckConstraint(
            f"language IN ({sql_in_list(SUPPORTED_LANGUAGES)})",
            name="valid_language",
        ),
        CheckConstraint(
            f"status IN ({sql_in_list(SEARCH_STATUSES)})",
            name="valid_status",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="valid_latitude",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="valid_longitude",
        ),
        CheckConstraint(
            "(targeting_mode = 'radius' AND radius_km IS NOT NULL "
            "AND radius_km >= 1 AND radius_km <= 100 "
            "AND latitude IS NOT NULL AND longitude IS NOT NULL) "
            "OR "
            "(targeting_mode = 'administrative' AND radius_km IS NULL "
            "AND location_id IS NOT NULL)",
            name="targeting_mode_geometry_rules",
        ),
        CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name="valid_progress_percent",
        ),
        Index("ix_search_queries_user_created", "user_id", "created_at"),
        Index("ix_search_queries_status_created", "status", "created_at"),
    )

    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    keyword: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_keyword: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
    )
    category: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    business_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="auto",
        server_default="auto",
    )
    targeting_mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="radius",
        server_default="radius",
    )
    location_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("locations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    radius_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    language: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="en",
        server_default="en",
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )
    progress_percent: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    progress_stage: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )
    related_keywords: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    classified_business_type: Mapped[str | None] = mapped_column(
        String(16),
        nullable=True,
    )

    # Relationships
    user: Mapped[User | None] = relationship(back_populates="search_queries")
    location: Mapped[Location | None] = relationship(back_populates="search_queries")
    metrics: Mapped[list[SearchMetric]] = relationship(
        back_populates="search_query",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    competitors: Mapped[list[Competitor]] = relationship(
        back_populates="search_query",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    reports: Mapped[list[Report]] = relationship(back_populates="search_query")
