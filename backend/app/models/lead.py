"""Lead ORM model supporting 11 CRM statuses and safe duplicate prevention."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.constants import LEAD_STATUSES, sql_in_list

if TYPE_CHECKING:
    from app.models.competitor import Competitor
    from app.models.lead_activity import LeadActivity
    from app.models.user import User


class Lead(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "leads"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({sql_in_list(LEAD_STATUSES)})",
            name="valid_lead_status",
        ),
        CheckConstraint(
            "deal_amount IS NULL OR deal_amount >= 0",
            name="non_negative_deal_amount",
        ),
        # Prevent clear duplicates when converting the same discovered competitor
        # into a CRM lead for the same user, without ever auto-merging uncertain
        # business-name or shared-phone matches.
        Index(
            "uq_leads_user_competitor",
            "user_id",
            "competitor_id",
            unique=True,
            postgresql_where=text("competitor_id IS NOT NULL"),
        ),
        Index("ix_leads_user_status_followup", "user_id", "status", "follow_up_date"),
        Index("ix_leads_user_phone", "user_id", "phone"),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    competitor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitors.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    business_name: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    contact_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="new_lead",
        server_default="new_lead",
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    deal_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    # Relationships
    user: Mapped[User] = relationship(back_populates="leads")
    competitor: Mapped[Competitor | None] = relationship(back_populates="leads")
    activities: Mapped[list[LeadActivity]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
