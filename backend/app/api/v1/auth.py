"""Authentication API endpoints under /api/v1/auth."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    extract_access_token,
    get_current_user,
    verify_csrf_for_cookie_request,
)
from app.core.config import Settings, get_settings
from app.core.errors import RateLimitError
from app.core.rate_limit import login_rate_limiter
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    UserResponse,
)
from app.services.auth_service import (
    IssuedAuthTokens,
    authenticate_user,
    logout_session,
    register_user,
    rotate_refresh_session,
)
from uuid import UUID

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_auth_cookies(
    response: Response,
    tokens: IssuedAuthTokens,
    settings: Settings,
) -> None:
    access_max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    refresh_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    refresh_path = f"{settings.API_V1_PREFIX}/auth"

    response.set_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        value=tokens.access_token,
        max_age=access_max_age,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=tokens.refresh_token,
        max_age=refresh_max_age,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path=refresh_path,
    )
    # Double-submit CSRF cookie: readable by frontend JS to echo in X-CSRF-Token header.
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=tokens.csrf_token,
        max_age=refresh_max_age,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    refresh_path = f"{settings.API_V1_PREFIX}/auth"
    response.delete_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        domain=settings.COOKIE_DOMAIN,
        path=refresh_path,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )


@router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    tokens = register_user(
        db,
        name=payload.name,
        email=payload.email,
        password=payload.password,
        settings=settings,
    )
    _set_auth_cookies(response, tokens, settings)
    return AuthSessionResponse(
        user=UserResponse.model_validate(tokens.user),
        expires_at=tokens.access_expires_at,
        csrf_token=tokens.csrf_token,
    )


@router.post(
    "/login",
    response_model=AuthSessionResponse,
    summary="Authenticate user and start a session",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    ip = _client_ip(request)
    ip_key = f"login:ip:{ip}"
    acct_key = f"login:ip_email:{ip}:{payload.email}"

    ip_ok, ip_retry = login_rate_limiter.check_and_record(
        ip_key,
        max_attempts=settings.LOGIN_RATE_LIMIT_IP_MAX_ATTEMPTS,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not ip_ok:
        raise RateLimitError(retry_after_seconds=ip_retry)

    acct_ok, acct_retry = login_rate_limiter.check_and_record(
        acct_key,
        max_attempts=settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not acct_ok:
        raise RateLimitError(retry_after_seconds=acct_retry)

    tokens = authenticate_user(
        db,
        email=payload.email,
        password=payload.password,
        settings=settings,
    )
    login_rate_limiter.reset_key(acct_key)
    _set_auth_cookies(response, tokens, settings)
    return AuthSessionResponse(
        user=UserResponse.model_validate(tokens.user),
        expires_at=tokens.access_expires_at,
        csrf_token=tokens.csrf_token,
    )


@router.post(
    "/refresh",
    response_model=AuthSessionResponse,
    summary="Rotate refresh token and issue a fresh access token",
)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    verify_csrf_for_cookie_request(request, settings)
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    try:
        tokens = rotate_refresh_session(
            db,
            raw_refresh_token=raw_refresh,
            settings=settings,
        )
    except Exception:
        _clear_auth_cookies(response, settings)
        raise

    _set_auth_cookies(response, tokens, settings)
    return AuthSessionResponse(
        user=UserResponse.model_validate(tokens.user),
        expires_at=tokens.access_expires_at,
        csrf_token=tokens.csrf_token,
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Revoke the active refresh session and clear auth cookies",
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LogoutResponse:
    verify_csrf_for_cookie_request(request, settings)
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    revoke_user_id: UUID | None = None

    if not raw_refresh:
        token = extract_access_token(request, settings)
        if token:
            try:
                payload = decode_access_token(token, settings)
                revoke_user_id = UUID(str(payload["sub"]))
            except Exception:
                revoke_user_id = None

    revoked = logout_session(
        db,
        raw_refresh_token=raw_refresh,
        revoke_user_id=revoke_user_id,
    )
    _clear_auth_cookies(response, settings)
    return LogoutResponse(revoked=revoked, message="Signed out successfully.")


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Return the currently authenticated user's profile",
)
def read_current_user(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
