"""User ORM model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.constants import USER_ROLES, sql_in_list

if TYPE_CHECKING:
    from app.models.auth_session import AuthSession
    from app.models.lead import Lead
    from app.models.lead_activity import LeadActivity
    from app.models.report import Report
    from app.models.search_query import SearchQuery
    from app.models.system_setting import SystemSetting


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            f"role IN ({sql_in_list(USER_ROLES)})",
            name="valid_user_role",
        ),
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
        unique=True,
        index=True,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="member",
        server_default="member",
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    # Relationships
    search_queries: Mapped[list[SearchQuery]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    leads: Mapped[list[Lead]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    lead_activities: Mapped[list[LeadActivity]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    reports: Mapped[list[Report]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    updated_settings: Mapped[list[SystemSetting]] = relationship(
        back_populates="updated_by_user",
        passive_deletes=True,
    )
    auth_sessions: Mapped[list[AuthSession]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
