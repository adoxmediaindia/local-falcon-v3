"""Authentication business logic: Argon2id, JWT, refresh rotation & reuse detection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AuthenticationError, ConflictError
from app.core.security import (
    consume_dummy_password_check,
    create_access_token,
    generate_csrf_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_password,
)
from app.models.auth_session import AuthSession
from app.models.user import User

logger = logging.getLogger(__name__)

GENERIC_LOGIN_ERROR = "Invalid email or password."


@dataclass(frozen=True)
class IssuedAuthTokens:
    user: User
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime
    csrf_token: str
    session_id: UUID


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _issue_session_tokens(
    db: Session,
    *,
    user: User,
    settings: Settings,
) -> IssuedAuthTokens:
    now = _utc_now()
    raw_refresh = generate_refresh_token()
    refresh_hash = hash_refresh_token(raw_refresh)
    refresh_expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    session_row = AuthSession(
        user_id=user.id,
        refresh_token_hash=refresh_hash,
        expires_at=refresh_expires_at,
        created_at=now,
        last_used_at=now,
    )
    db.add(session_row)
    db.flush()

    access_token, access_expires_at = create_access_token(
        user_id=user.id,
        role=user.role,
        settings=settings,
    )
    csrf_token = generate_csrf_token()

    return IssuedAuthTokens(
        user=user,
        access_token=access_token,
        access_expires_at=access_expires_at,
        refresh_token=raw_refresh,
        refresh_expires_at=refresh_expires_at,
        csrf_token=csrf_token,
        session_id=session_row.id,
    )


def revoke_all_user_sessions(db: Session, *, user_id: UUID) -> int:
    """Revoke every active refresh session belonging to a user."""
    now = _utc_now()
    result = db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return int(result.rowcount or 0)


def register_user(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
    settings: Settings,
) -> IssuedAuthTokens:
    """Create a lowest-privilege ('member') active user and issue an initial session."""
    normalized_email = email.strip().lower()
    existing = db.scalar(select(User.id).where(User.email == normalized_email))
    if existing is not None:
        raise ConflictError(
            code="EMAIL_ALREADY_EXISTS",
            message="An account with this email already exists.",
        )

    user = User(
        name=name.strip(),
        email=normalized_email,
        password_hash=hash_password(password),
        role="member",
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            code="EMAIL_ALREADY_EXISTS",
            message="An account with this email already exists.",
        ) from exc

    tokens = _issue_session_tokens(db, user=user, settings=settings)
    db.commit()
    db.refresh(user)
    logger.info("Registered new user account", extra={"user_id": str(user.id)})
    return tokens


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    settings: Settings,
) -> IssuedAuthTokens:
    """Authenticate email/password with Argon2id and generic error messages."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))

    if user is None:
        consume_dummy_password_check(password)
        raise AuthenticationError(
            code="INVALID_CREDENTIALS",
            message=GENERIC_LOGIN_ERROR,
        )

    if not verify_password(password, user.password_hash):
        raise AuthenticationError(
            code="INVALID_CREDENTIALS",
            message=GENERIC_LOGIN_ERROR,
        )

    # Inactive accounts receive the exact same generic failure message to avoid
    # leaking account state to unauthenticated callers.
    if not user.is_active:
        logger.warning(
            "Blocked login attempt for inactive account",
            extra={"user_id": str(user.id)},
        )
        raise AuthenticationError(
            code="INVALID_CREDENTIALS",
            message=GENERIC_LOGIN_ERROR,
        )

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    tokens = _issue_session_tokens(db, user=user, settings=settings)
    db.commit()
    db.refresh(user)
    logger.info("User authenticated", extra={"user_id": str(user.id)})
    return tokens


def rotate_refresh_session(
    db: Session,
    *,
    raw_refresh_token: str | None,
    settings: Settings,
) -> IssuedAuthTokens:
    """Validate, rotate, and detect reuse of opaque refresh tokens."""
    if not raw_refresh_token:
        raise AuthenticationError(
            code="REFRESH_TOKEN_MISSING",
            message="Refresh session is missing.",
        )

    token_hash = hash_refresh_token(raw_refresh_token)
    session_row = db.scalar(
        select(AuthSession)
        .where(AuthSession.refresh_token_hash == token_hash)
        .with_for_update()
    )

    if session_row is None:
        raise AuthenticationError(
            code="REFRESH_TOKEN_INVALID",
            message="Invalid refresh session.",
        )

    now = _utc_now()

    # Reuse detection: presenting an already-revoked token signals possible theft.
    # Revoke ALL active sessions for the user immediately.
    if session_row.revoked_at is not None:
        revoked_count = revoke_all_user_sessions(db, user_id=session_row.user_id)
        db.commit()
        logger.warning(
            "Refresh token reuse detected; revoked all active sessions for user",
            extra={
                "user_id": str(session_row.user_id),
                "revoked_sessions": revoked_count,
            },
        )
        raise AuthenticationError(
            code="REFRESH_TOKEN_REUSED",
            message="Session invalidated for security. Please sign in again.",
        )

    if session_row.expires_at <= now:
        session_row.revoked_at = now
        session_row.last_used_at = now
        db.commit()
        raise AuthenticationError(
            code="REFRESH_TOKEN_EXPIRED",
            message="Refresh session has expired. Please sign in again.",
        )

    user = db.get(User, session_row.user_id)
    if user is None or not user.is_active:
        revoke_all_user_sessions(db, user_id=session_row.user_id)
        db.commit()
        raise AuthenticationError(
            code="ACCOUNT_INACTIVE",
            message="Account is unavailable. Please sign in again.",
        )

    # Rotate: revoke old session and mint a brand-new refresh token + access JWT.
    session_row.revoked_at = now
    session_row.last_used_at = now
    tokens = _issue_session_tokens(db, user=user, settings=settings)
    db.commit()
    db.refresh(user)
    return tokens


def logout_session(
    db: Session,
    *,
    raw_refresh_token: str | None,
    revoke_user_id: UUID | None = None,
) -> bool:
    """Revoke the current refresh session (and never fail destructively if absent)."""
    now = _utc_now()
    revoked = False

    if raw_refresh_token:
        token_hash = hash_refresh_token(raw_refresh_token)
        session_row = db.scalar(
            select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)
        )
        if session_row is not None and session_row.revoked_at is None:
            session_row.revoked_at = now
            session_row.last_used_at = now
            revoked = True
    elif revoke_user_id is not None:
        revoked = revoke_all_user_sessions(db, user_id=revoke_user_id) > 0

    if revoked:
        db.commit()
    return revoked
