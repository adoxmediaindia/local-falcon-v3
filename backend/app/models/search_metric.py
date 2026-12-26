"""SearchMetric ORM model storing demand ranges and provenance metadata.

Note: Internal estimation multipliers are intentionally NOT stored as
API-exposed columns. Only ``estimation_method_version`` is persisted for auditability.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.models.constants import METRIC_CONFIDENCE_LEVELS, sql_in_list

if TYPE_CHECKING:
    from app.models.search_query import SearchQuery


class SearchMetric(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "search_metrics"
    __table_args__ = (
        CheckConstraint(
            f"confidence IN ({sql_in_list(METRIC_CONFIDENCE_LEVELS)})",
            name="valid_confidence",
        ),
        CheckConstraint(
            "search_volume_min IS NULL OR search_volume_min >= 0",
            name="non_negative_search_volume_min",
        ),
        CheckConstraint(
            "search_volume_max IS NULL OR search_volume_max >= 0",
            name="non_negative_search_volume_max",
        ),
        CheckConstraint(
            "search_volume_min IS NULL OR search_volume_max IS NULL "
            "OR search_volume_max >= search_volume_min",
            name="search_volume_range_order",
        ),
        CheckConstraint(
            "website_demand_min IS NULL OR website_demand_min >= 0",
            name="non_negative_website_demand_min",
        ),
        CheckConstraint(
            "website_demand_max IS NULL OR website_demand_max >= 0",
            name="non_negative_website_demand_max",
        ),
        CheckConstraint(
            "website_demand_min IS NULL OR website_demand_max IS NULL "
            "OR website_demand_max >= website_demand_min",
            name="website_demand_range_order",
        ),
        Index("ix_search_metrics_search_provider", "search_id", "provider"),
    )

    search_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("search_queries.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    source_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    search_volume_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    search_volume_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    website_demand_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    website_demand_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="insufficient_data",
        server_default="insufficient_data",
    )
    estimation_method_version: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    geographic_coverage: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    search_query: Mapped[SearchQuery] = relationship(back_populates="metrics")
