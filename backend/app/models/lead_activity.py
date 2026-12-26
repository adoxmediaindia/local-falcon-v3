"""LeadActivity ORM model for CRM status changes, notes, and follow-up history."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.models.constants import LEAD_ACTIVITY_TYPES, LEAD_STATUSES, sql_in_list

if TYPE_CHECKING:
    from app.models.lead import Lead
    from app.models.user import User


class LeadActivity(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "lead_activities"
    __table_args__ = (
        CheckConstraint(
            f"activity_type IN ({sql_in_list(LEAD_ACTIVITY_TYPES)})",
            name="valid_activity_type",
        ),
        CheckConstraint(
            f"previous_status IS NULL OR previous_status IN ({sql_in_list(LEAD_STATUSES)})",
            name="valid_previous_status",
        ),
        CheckConstraint(
            f"new_status IS NULL OR new_status IN ({sql_in_list(LEAD_STATUSES)})",
            name="valid_new_status",
        ),
        Index("ix_lead_activities_lead_created", "lead_id", "created_at"),
    )

    lead_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    activity_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    lead: Mapped[Lead] = relationship(back_populates="activities")
    user: Mapped[User | None] = relationship(back_populates="lead_activities")
