"""FastAPI authentication, CSRF, and RBAC dependencies."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AuthenticationError, AuthorizationError
from app.core.security import decode_access_token, verify_csrf_token
from app.db.session import get_db
from app.models.user import User


def extract_access_token(request: Request, settings: Settings) -> str | None:
    """Read access JWT from Authorization Bearer header or HttpOnly access cookie."""
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header:
        parts = auth_header.split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()
        raise AuthenticationError(
            code="TOKEN_INVALID",
            message="Invalid Authorization header format.",
        )

    cookie_token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    return None


def verify_csrf_for_cookie_request(request: Request, settings: Settings) -> None:
    """Enforce double-submit CSRF validation when auth cookies are present."""
    has_auth_cookie = bool(
        request.cookies.get(settings.REFRESH_COOKIE_NAME)
        or request.cookies.get(settings.ACCESS_COOKIE_NAME)
    )
    if not has_auth_cookie:
        return

    cookie_csrf = request.cookies.get(settings.CSRF_COOKIE_NAME)
    header_csrf = request.headers.get(settings.CSRF_HEADER_NAME)
    if not verify_csrf_token(cookie_csrf, header_csrf):
        raise AuthorizationError(
            code="CSRF_TOKEN_INVALID",
            message="Missing or invalid CSRF token.",
        )


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Validate access JWT and return the active database User."""
    token = extract_access_token(request, settings)
    if not token:
        raise AuthenticationError(
            code="AUTHENTICATION_REQUIRED",
            message="Authentication required.",
        )

    payload = decode_access_token(token, settings)
    try:
        user_id = UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise AuthenticationError(
            code="TOKEN_INVALID",
            message="Invalid access token subject.",
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError(
            code="ACCOUNT_INACTIVE",
            message="Account is inactive or unavailable.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Dependency factory enforcing role-based access control (RBAC)."""
    allowed = frozenset(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise AuthorizationError(
                code="INSUFFICIENT_ROLE",
                message="You do not have the required role for this action.",
            )
        return current_user

    return _checker
