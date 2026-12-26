"""update crm lead statuses

Revision ID: ae0bfc6d8ab6
Revises: e12dc7f9d0ba
Create Date: 2026-12-26 18:17:45
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "ae0bfc6d8ab6"
down_revision: Union[str, Sequence[str], None] = "e12dc7f9d0ba"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_STATUS_SQL = (
    "'new_lead', 'not_contacted', 'contacted', 'interested', "
    "'demo_required', 'demo_given', 'follow_up', 'negotiation', "
    "'advance_received', 'closed_won', 'closed_lost'"
)

_OLD_STATUS_SQL = (
    "'new', 'contacted', 'no_response', 'callback_scheduled', "
    "'interested', 'not_interested', 'qualified', 'proposal_sent', "
    "'negotiation', 'won', 'lost'"
)

# Deterministic mapping if this migration is ever applied to a database
# containing rows written under the superseded initial draft statuses.
_UPGRADE_MAP: tuple[tuple[str, str], ...] = (
    ("new", "new_lead"),
    ("no_response", "not_contacted"),
    ("callback_scheduled", "follow_up"),
    ("not_interested", "closed_lost"),
    ("qualified", "interested"),
    ("proposal_sent", "negotiation"),
    ("won", "closed_won"),
    ("lost", "closed_lost"),
)

_DOWNGRADE_MAP: tuple[tuple[str, str], ...] = (
    ("new_lead", "new"),
    ("not_contacted", "no_response"),
    ("demo_required", "qualified"),
    ("demo_given", "qualified"),
    ("follow_up", "callback_scheduled"),
    ("advance_received", "proposal_sent"),
    ("closed_won", "won"),
    ("closed_lost", "lost"),
)


def _apply_status_map(mapping: tuple[tuple[str, str], ...]) -> None:
    bind = op.get_bind()
    for src, dst in mapping:
        bind.execute(
            sa.text("UPDATE leads SET status = :dst WHERE status = :src"),
            {"src": src, "dst": dst},
        )
        bind.execute(
            sa.text(
                "UPDATE lead_activities SET previous_status = :dst "
                "WHERE previous_status = :src"
            ),
            {"src": src, "dst": dst},
        )
        bind.execute(
            sa.text(
                "UPDATE lead_activities SET new_status = :dst "
                "WHERE new_status = :src"
            ),
            {"src": src, "dst": dst},
        )


def upgrade() -> None:
    # 1. Drop superseded CHECK constraints (no tables dropped or recreated).
    # Note: MetaData naming convention expands these to ck_<table>_<name>.
    op.drop_constraint("valid_lead_status", "leads", type_="check")
    op.drop_constraint("valid_previous_status", "lead_activities", type_="check")
    op.drop_constraint("valid_new_status", "lead_activities", type_="check")

    # 2. Safely map any existing legacy status values before applying strict checks.
    _apply_status_map(_UPGRADE_MAP)

    # 3. Update column server default on leads.status.
    op.alter_column(
        "leads",
        "status",
        existing_type=sa.String(length=32),
        existing_nullable=False,
        server_default="new_lead",
    )

    # 4. Recreate CHECK constraints with the exact 11 product-spec statuses.
    op.create_check_constraint(
        "valid_lead_status",
        "leads",
        f"status IN ({_NEW_STATUS_SQL})",
    )
    op.create_check_constraint(
        "valid_previous_status",
        "lead_activities",
        f"previous_status IS NULL OR previous_status IN ({_NEW_STATUS_SQL})",
    )
    op.create_check_constraint(
        "valid_new_status",
        "lead_activities",
        f"new_status IS NULL OR new_status IN ({_NEW_STATUS_SQL})",
    )


def downgrade() -> None:
    op.drop_constraint("valid_lead_status", "leads", type_="check")
    op.drop_constraint("valid_previous_status", "lead_activities", type_="check")
    op.drop_constraint("valid_new_status", "lead_activities", type_="check")

    _apply_status_map(_DOWNGRADE_MAP)

    op.alter_column(
        "leads",
        "status",
        existing_type=sa.String(length=32),
        existing_nullable=False,
        server_default="new",
    )

    op.create_check_constraint(
        "valid_lead_status",
        "leads",
        f"status IN ({_OLD_STATUS_SQL})",
    )
    op.create_check_constraint(
        "valid_previous_status",
        "lead_activities",
        f"previous_status IS NULL OR previous_status IN ({_OLD_STATUS_SQL})",
    )
    op.create_check_constraint(
        "valid_new_status",
        "lead_activities",
        f"new_status IS NULL OR new_status IN ({_OLD_STATUS_SQL})",
    )
