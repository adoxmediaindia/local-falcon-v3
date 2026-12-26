"""Report ORM model storing generated report metadata and file references."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.models.constants import (
    REPORT_FORMATS,
    REPORT_STATUSES,
    SUPPORTED_LANGUAGES,
    sql_in_list,
)

if TYPE_CHECKING:
    from app.models.search_query import SearchQuery
    from app.models.user import User


class Report(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            f"language IN ({sql_in_list(SUPPORTED_LANGUAGES)})",
            name="valid_language",
        ),
        CheckConstraint(
            f"report_format IN ({sql_in_list(REPORT_FORMATS)})",
            name="valid_report_format",
        ),
        CheckConstraint(
            f"status IN ({sql_in_list(REPORT_STATUSES)})",
            name="valid_report_status",
        ),
        Index("ix_reports_user_created", "user_id", "created_at"),
    )

    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    search_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("search_queries.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    language: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="en",
        server_default="en",
    )
    report_format: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="pdf",
        server_default="pdf",
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default="pending",
    )
    file_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    user: Mapped[User | None] = relationship(back_populates="reports")
    search_query: Mapped[SearchQuery | None] = relationship(back_populates="reports")
