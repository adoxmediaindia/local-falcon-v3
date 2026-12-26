"""Cryptographic primitives: Argon2id password hashing, JWT, opaque tokens, CSRF."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any
from uuid import UUID, uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt

from app.core.config import Settings
from app.core.errors import AuthenticationError

# Argon2id with safe OWASP-aligned defaults (argon2-cffi >= 23 defaults to Type.ID).
_password_hasher = PasswordHasher()

# Precomputed dummy hash used on unknown-email login attempts to reduce timing leaks.
_DUMMY_PASSWORD_HASH = _password_hasher.hash("dummy-timing-equalization-value-00")


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash in constant time."""
    try:
        return bool(_password_hasher.verify(password_hash, plain_password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def consume_dummy_password_check(plain_password: str) -> None:
    """Perform a dummy Argon2 verification when an account does not exist."""
    verify_password(plain_password, _DUMMY_PASSWORD_HASH)


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if stored Argon2 parameters should be upgraded."""
    try:
        return bool(_password_hasher.check_needs_rehash(password_hash))
    except InvalidHashError:
        return False


def generate_refresh_token() -> str:
    """Generate a cryptographically secure 384-bit opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest for secure refresh-token persistence."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF double-submit token."""
    return secrets.token_urlsafe(32)


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    """Compare CSRF cookie and header tokens using a constant-time digest check."""
    if not cookie_token or not header_token:
        return False
    return secrets.compare_digest(cookie_token, header_token)


def create_access_token(
    *,
    user_id: UUID,
    role: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, datetime]:
    """Create a signed JWT access token and return (token, expires_at_utc)."""
    now = datetime.now(timezone.utc)
    ttl = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    expires_at = now + ttl
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid4()),
    }
    token = jwt.encode(
        payload,
        settings.require_jwt_secret(),
        algorithm=settings.JWT_ALGORITHM,
    )
    return token, expires_at


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Validate and decode a signed JWT access token."""
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.require_jwt_secret(),
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "role", "type", "exp", "iat", "nbf", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError(
            code="TOKEN_EXPIRED",
            message="Access token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError(
            code="TOKEN_INVALID",
            message="Invalid access token.",
        ) from exc

    if payload.get("type") != "access":
        raise AuthenticationError(
            code="TOKEN_INVALID",
            message="Invalid token type.",
        )
    return payload
