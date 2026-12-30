"""One-time, startup-only admin bootstrap service.

Safely promotes a single existing active ``member`` account matching
``BOOTSTRAP_ADMIN_EMAIL`` to ``admin`` when zero active admin accounts exist.

Security guarantees:
- Runs strictly at startup inside a single database transaction (no HTTP route).
- Uses a transaction-scoped PostgreSQL advisory lock (PgBouncer-safe) and row
  locking so concurrent startups cannot race.
- Never creates accounts, never modifies other users, never alters passwords,
  and never logs database credentials or secrets.
- Aborts safely if an active admin already exists, no user matches, multiple
  users match, the matched user is inactive, or the user is not a ``member``.
- Records an ``AuditLog`` entry on promotion and is fully idempotent.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Literal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.config import Settings
from app.db.session import get_session_factory
from app.models.user import User

logger = logging.getLogger(__name__)

# Constant 32-bit key for PostgreSQL transaction-scoped advisory lock
# (safe with Neon PgBouncer transaction pooling).
_BOOTSTRAP_ADVISORY_LOCK_KEY = 734_092_811

BOOTSTRAP_AUDIT_ACTION = "system.bootstrap_admin_promoted"

BootstrapStatus = Literal[
    "skipped_not_configured",
    "skipped_no_database",
    "skipped_admin_exists",
    "skipped_user_not_found",
    "skipped_multiple_matches",
    "skipped_user_inactive",
    "skipped_unexpected_role",
    "promoted",
    "error",
]


@dataclass(frozen=True)
class AdminBootstrapResult:
    status: BootstrapStatus
    promoted: bool
    reason: str
    user_id: str | None = None


def _is_postgresql(db: Session) -> bool:
    try:
        bind = db.get_bind()
        return bool(bind is not None and bind.dialect.name == "postgresql")
    except Exception:
        return False


def run_one_time_admin_bootstrap(
    db: Session,
    *,
    bootstrap_email: str | None,
) -> AdminBootstrapResult:
    """Execute the guarded one-time admin promotion inside one DB transaction."""
    normalized_email = (bootstrap_email or "").strip().lower()
    if not normalized_email:
        return AdminBootstrapResult(
            status="skipped_not_configured",
            promoted=False,
            reason="BOOTSTRAP_ADMIN_EMAIL is not configured.",
        )

    is_pg = _is_postgresql(db)
    try:
        if is_pg:
            db.execute(
                text("SELECT pg_advisory_xact_lock(:key)"),
                {"key": _BOOTSTRAP_ADVISORY_LOCK_KEY},
            )

        active_admin_count = int(
            db.scalar(
                select(func.count(User.id)).where(
                    User.role == "admin",
                    User.is_active.is_(True),
                )
            )
            or 0
        )
        if active_admin_count > 0:
            db.rollback()
            return AdminBootstrapResult(
                status="skipped_admin_exists",
                promoted=False,
                reason="An active admin account already exists; bootstrap skipped.",
            )

        user_stmt = select(User).where(func.lower(User.email) == normalized_email)
        if is_pg:
            user_stmt = user_stmt.with_for_update()
        matches = list(db.scalars(user_stmt).all())

        if len(matches) == 0:
            db.rollback()
            return AdminBootstrapResult(
                status="skipped_user_not_found",
                promoted=False,
                reason="No existing user matches BOOTSTRAP_ADMIN_EMAIL; no account created.",
            )

        if len(matches) > 1:
            db.rollback()
            return AdminBootstrapResult(
                status="skipped_multiple_matches",
                promoted=False,
                reason="Multiple users match BOOTSTRAP_ADMIN_EMAIL; bootstrap aborted.",
            )

        target = matches[0]
        if not target.is_active:
            db.rollback()
            return AdminBootstrapResult(
                status="skipped_user_inactive",
                promoted=False,
                user_id=str(target.id),
                reason="Matching user account is inactive; bootstrap aborted.",
            )

        if target.role != "member":
            db.rollback()
            return AdminBootstrapResult(
                status="skipped_unexpected_role",
                promoted=False,
                user_id=str(target.id),
                reason=(
                    f"Matching user has role '{target.role}', expected 'member'; "
                    "bootstrap aborted."
                ),
            )

        previous_role = target.role
        target.role = "admin"

        record_audit_event(
            db,
            actor_user_id=None,
            action=BOOTSTRAP_AUDIT_ACTION,
            target_type="user",
            target_id=str(target.id),
            details={
                "source": "BOOTSTRAP_ADMIN_EMAIL",
                "previous_role": previous_role,
                "new_role": "admin",
                "email": normalized_email,
            },
        )
        db.commit()

        return AdminBootstrapResult(
            status="promoted",
            promoted=True,
            user_id=str(target.id),
            reason="Existing member account promoted to admin via one-time bootstrap.",
        )
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        error_type = type(exc).__name__
        logger.error(
            "One-time admin bootstrap failed (%s); transaction rolled back.",
            error_type,
        )
        return AdminBootstrapResult(
            status="error",
            promoted=False,
            reason=f"Bootstrap failed safely ({error_type}).",
        )


def bootstrap_admin_on_startup(settings: Settings) -> AdminBootstrapResult:
    """Startup entrypoint invoked from FastAPI lifespan when env var is set."""
    if not settings.BOOTSTRAP_ADMIN_EMAIL:
        return AdminBootstrapResult(
            status="skipped_not_configured",
            promoted=False,
            reason="BOOTSTRAP_ADMIN_EMAIL is not configured.",
        )

    factory = get_session_factory(settings)
    if factory is None:
        logger.warning(
            "BOOTSTRAP_ADMIN_EMAIL is set but DATABASE_URL is not configured; "
            "admin bootstrap skipped."
        )
        return AdminBootstrapResult(
            status="skipped_no_database",
            promoted=False,
            reason="DATABASE_URL is not configured.",
        )

    session = factory()
    try:
        result = run_one_time_admin_bootstrap(
            session,
            bootstrap_email=settings.BOOTSTRAP_ADMIN_EMAIL,
        )
    finally:
        session.close()

    log_extra = {
        "bootstrap_status": result.status,
        "promoted": result.promoted,
        "target_user_id": result.user_id,
    }
    if result.promoted:
        logger.info("One-time admin bootstrap completed: %s", result.reason, extra=log_extra)
    elif result.status == "error":
        logger.error("One-time admin bootstrap error: %s", result.reason, extra=log_extra)
    else:
        logger.info("One-time admin bootstrap skipped: %s", result.reason, extra=log_extra)

    return result
