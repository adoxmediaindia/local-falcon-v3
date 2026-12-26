"""BusinessCategory ORM model for category taxonomy and keyword mapping."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.models.constants import BUSINESS_TYPES, sql_in_list


class BusinessCategory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "business_categories"
    __table_args__ = (
        CheckConstraint(
            f"business_type IN ({sql_in_list(BUSINESS_TYPES)})",
            name="valid_business_type",
        ),
        UniqueConstraint(
            "category_name",
            "parent_category_id",
            name="category_name_parent",
        ),
    )

    category_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    business_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="auto",
        server_default="auto",
        index=True,
    )
    parent_category_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    keywords: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    # Relationships
    parent: Mapped[BusinessCategory | None] = relationship(
        remote_side="BusinessCategory.id",
        back_populates="children",
    )
    children: Mapped[list[BusinessCategory]] = relationship(back_populates="parent")
