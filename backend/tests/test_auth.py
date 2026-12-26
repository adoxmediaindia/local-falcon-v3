"""Comprehensive security tests for Phase 3 Step 1 Authentication.

Uses the real PostgreSQL database (local_falcon_v3) for full end-to-end session,
constraint, cookie, rotation, and reuse-detection verification. Every test user
created during a test is deleted in fixture teardown so zero test rows remain.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import Settings
from app.core.rate_limit import login_rate_limiter
from app.core.security import create_access_token, hash_refresh_token
from app.db.session import get_db, get_engine
from app.models.auth_session import AuthSession
from app.models.search_query import SearchQuery
from app.models.user import User
from main import create_app

TEST_JWT_SECRET = "test-jwt-secret-key-at-least-thirty-two-bytes-long-012345"


@pytest.fixture
def auth_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        DATABASE_URL=Settings().DATABASE_URL,
        JWT_SECRET_KEY=TEST_JWT_SECRET,  # type: ignore[arg-type]
        ACCESS_TOKEN_EXPIRE_MINUTES=15,
        REFRESH_TOKEN_EXPIRE_DAYS=7,
        COOKIE_SECURE=False,
        COOKIE_SAMESITE="lax",
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=5,
        LOGIN_RATE_LIMIT_IP_MAX_ATTEMPTS=50,
        LOGIN_RATE_LIMIT_WINDOW_SECONDS=60,
    )


@pytest.fixture
def created_user_ids() -> list[UUID]:
    return []


@pytest.fixture
def auth_client(
    auth_settings: Settings,
    created_user_ids: list[UUID],
) -> TestClient:
    if not auth_settings.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")

    login_rate_limiter.clear()
    app = create_app(settings_override=auth_settings)

    # Mount lightweight test-only routes to verify RBAC & user data isolation dependencies
    @app.get("/api/v1/_test/admin-only")
    def _admin_only(user: User = Depends(require_roles("admin"))) -> dict[str, str]:
        return {"user_id": str(user.id), "role": user.role}

    @app.get("/api/v1/_test/my-searches")
    def _my_searches(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, list[str]]:
        rows = db.scalars(
            select(SearchQuery.keyword).where(SearchQuery.user_id == user.id)
        ).all()
        return {"keywords": list(rows)}

    with TestClient(app) as client:
        yield client

    # Guaranteed cleanup of any test users (cascades auth_sessions; removes search_queries)
    engine = get_engine(auth_settings)
    if engine is not None and created_user_ids:
        with Session(engine) as session:
            session.execute(
                delete(SearchQuery).where(SearchQuery.user_id.in_(created_user_ids))
            )
            session.execute(delete(User).where(User.id.in_(created_user_ids)))
            session.commit()
    login_rate_limiter.clear()


def _unique_email(prefix: str = "auth") -> str:
    return f"{prefix}-{uuid4().hex[:10]}@example.com"


def _register_helper(
    client: TestClient,
    created_user_ids: list[UUID],
    *,
    email: str | None = None,
    password: str = "StrongPass123",
    name: str = "Test Member",
) -> tuple[str, dict[str, object]]:
    chosen_email = email or _unique_email()
    response = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": chosen_email, "password": password},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    created_user_ids.append(UUID(body["user"]["id"]))
    return chosen_email, body


def _open_db(settings: Settings) -> Session:
    engine = get_engine(settings)
    assert engine is not None
    return Session(engine)


def test_security_settings_validation() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, JWT_SECRET_KEY="too-short")  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            APP_ENV="production",
            JWT_SECRET_KEY=None,
            COOKIE_SECURE=True,
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            APP_ENV="production",
            JWT_SECRET_KEY=TEST_JWT_SECRET,  # type: ignore[arg-type]
            COOKIE_SECURE=False,
        )


def test_register_hashes_password_sets_cookies_and_hides_secrets(
    auth_client: TestClient,
    auth_settings: Settings,
    created_user_ids: list[UUID],
) -> None:
    email, body = _register_helper(
        auth_client,
        created_user_ids,
        password="MySecurePassword9",
    )

    assert body["user"]["email"] == email
    assert body["user"]["role"] == "member"
    assert body["user"]["is_active"] is True
    assert "password_hash" not in body["user"]
    assert "refresh_token" not in body
    assert "access_token" not in body
    assert body["csrf_token"]

    set_cookie_headers = auth_client.cookies
    raw_access = set_cookie_headers.get(auth_settings.ACCESS_COOKIE_NAME)
    raw_refresh = set_cookie_headers.get(auth_settings.REFRESH_COOKIE_NAME)
    raw_csrf = set_cookie_headers.get(auth_settings.CSRF_COOKIE_NAME)
    assert raw_access is not None
    assert raw_refresh is not None
    assert raw_csrf == body["csrf_token"]

    # Confirm HttpOnly attribute on access and refresh cookies (not on readable CSRF cookie)
    with _open_db(auth_settings) as db:
        user = db.get(User, UUID(str(body["user"]["id"])))
        assert user is not None
        assert user.password_hash != "MySecurePassword9"
        assert user.password_hash.startswith("$argon2id$")

        session_row = db.scalar(
            select(AuthSession).where(AuthSession.user_id == user.id)
        )
        assert session_row is not None
        assert session_row.refresh_token_hash == hash_refresh_token(raw_refresh)
        assert session_row.refresh_token_hash != raw_refresh


def test_register_cookie_httponly_flags(
    auth_client: TestClient,
    auth_settings: Settings,
    created_user_ids: list[UUID],
) -> None:
    email = _unique_email("cookie")
    res = auth_client.post(
        "/api/v1/auth/register",
        json={"name": "Cookie Test", "email": email, "password": "StrongPass123"},
    )
    assert res.status_code == 201
    created_user_ids.append(UUID(res.json()["user"]["id"]))

    raw_cookies = res.headers.get_list("set-cookie")
    access_header = next(c for c in raw_cookies if f"{auth_settings.ACCESS_COOKIE_NAME}=" in c)
    refresh_header = next(c for c in raw_cookies if f"{auth_settings.REFRESH_COOKIE_NAME}=" in c)
    csrf_header = next(c for c in raw_cookies if f"{auth_settings.CSRF_COOKIE_NAME}=" in c)

    assert "httponly" in access_header.lower()
    assert "httponly" in refresh_header.lower()
    assert "httponly" not in csrf_header.lower()
    assert "path=/api/v1/auth" in refresh_header.lower()


def test_duplicate_email_rejected_case_insensitive(
    auth_client: TestClient,
    created_user_ids: list[UUID],
) -> None:
    email, _ = _register_helper(auth_client, created_user_ids)
    dup = auth_client.post(
        "/api/v1/auth/register",
        json={
            "name": "Duplicate",
            "email": email.upper(),
            "password": "AnotherPassword1",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"


def test_weak_password_rejected(auth_client: TestClient) -> None:
    res = auth_client.post(
        "/api/v1/auth/register",
        json={"name": "Weak", "email": _unique_email("weak"), "password": "onlyletters"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_success_and_generic_invalid_credentials(
    auth_client: TestClient,
    created_user_ids: list[UUID],
) -> None:
    email, _ = _register_helper(auth_client, created_user_ids, password="CorrectHorse1")
    auth_client.cookies.clear()

    bad_pw = auth_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword1"},
    )
    unknown = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _unique_email("nobody"), "password": "WrongPassword1"},
    )
    assert bad_pw.status_code == 401
    assert unknown.status_code == 401
    assert bad_pw.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert bad_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

    ok = auth_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "CorrectHorse1"},
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["email"] == email

    me = auth_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == email


def test_inactive_account_blocked_on_login_me_and_refresh(
    auth_client: TestClient,
    auth_settings: Settings,
    created_user_ids: list[UUID],
) -> None:
    email, body = _register_helper(auth_client, created_user_ids, password="ActivePass1")
    user_id = UUID(str(body["user"]["id"]))
    csrf = str(body["csrf_token"])

    with _open_db(auth_settings) as db:
        user = db.get(User, user_id)
        assert user is not None
        user.is_active = False
        db.commit()

    # Existing access token must be rejected because account is now inactive
    me_res = auth_client.get("/api/v1/auth/me")
    assert me_res.status_code == 401

    # Refresh must fail and revoke sessions
    refresh_res = auth_client.post(
        "/api/v1/auth/refresh",
        headers={auth_settings.CSRF_HEADER_NAME: csrf},
    )
    assert refresh_res.status_code == 401

    # Login must return the same generic failure message
    login_res = auth_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "ActivePass1"},
    )
    assert login_res.status_code == 401
    assert login_res.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert login_res.json()["error"]["message"] == "Invalid email or password."


def test_login_rate_limiting(
    auth_client: TestClient,
    auth_settings: Settings,
) -> None:
    email = _unique_email("ratelimit")
    for _ in range(auth_settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS):
        r = auth_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "WrongPassword1"},
        )
        assert r.status_code == 401

    blocked = auth_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword1"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert "Retry-After" in blocked.headers


def test_access_token_bearer_and_expired_token(
    auth_client: TestClient,
    auth_settings: Settings,
    created_user_ids: list[UUID],
) -> None:
    _, body = _register_helper(auth_client, created_user_ids)
    user_id = UUID(str(body["user"]["id"]))
    auth_client.cookies.clear()

    valid_token, _ = create_access_token(
        user_id=user_id,
        role="member",
        settings=auth_settings,
    )
    ok = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {valid_token}"},
    )
    assert ok.status_code == 200
    assert ok.json()["id"] == str(user_id)

    expired_token, _ = create_access_token(
        user_id=user_id,
        role="member",
        settings=auth_settings,
        expires_delta=timedelta(seconds=-10),
    )
    expired = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "TOKEN_EXPIRED"

    tampered = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {valid_token}tampered"},
    )
    assert tampered.status_code == 401
    assert tampered.json()["error"]["code"] == "TOKEN_INVALID"


def test_csrf_protection_on_refresh_and_logout(
    auth_client: TestClient,
    created_user_ids: list[UUID],
) -> None:
    _register_helper(auth_client, created_user_ids)

    no_csrf_refresh = auth_client.post("/api/v1/auth/refresh")
    assert no_csrf_refresh.status_code == 403
    assert no_csrf_refresh.json()["error"]["code"] == "CSRF_TOKEN_INVALID"

    bad_csrf_logout = auth_client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": "wrong-token"},
    )
    assert bad_csrf_logout.status_code == 403
    assert bad_csrf_logout.json()["error"]["code"] == "CSRF_TOKEN_INVALID"


def test_refresh_rotation_and_reuse_detection_revokes_all_sessions(
    auth_client: TestClient,
    auth_settings: Settings,
    created_user_ids: list[UUID],
) -> None:
    _, body = _register_helper(auth_client, created_user_ids)
    user_id = UUID(str(body["user"]["id"]))
    old_refresh = auth_client.cookies.get(auth_settings.REFRESH_COOKIE_NAME)
    old_csrf = str(body["csrf_token"])
    assert old_refresh is not None

    # First refresh rotates token cleanly
    rotated = auth_client.post(
        "/api/v1/auth/refresh",
        headers={auth_settings.CSRF_HEADER_NAME: old_csrf},
    )
    assert rotated.status_code == 200
    new_refresh = auth_client.cookies.get(auth_settings.REFRESH_COOKIE_NAME)
    new_csrf = str(rotated.json()["csrf_token"])
    assert new_refresh is not None
    assert new_refresh != old_refresh

    # Replay the revoked OLD refresh token -> must trigger reuse detection!
    reused = auth_client.post(
        "/api/v1/auth/refresh",
        headers={auth_settings.CSRF_HEADER_NAME: new_csrf},
        cookies={
            auth_settings.REFRESH_COOKIE_NAME: old_refresh,
            auth_settings.CSRF_COOKIE_NAME: new_csrf,
        },
    )
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    # Security containment: even the NEW refresh token must now be revoked!
    with _open_db(auth_settings) as db:
        active_sessions = db.scalars(
            select(AuthSession).where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
            )
        ).all()
        assert active_sessions == []


def test_logout_revokes_session_and_clears_cookies(
    auth_client: TestClient,
    auth_settings: Settings,
    created_user_ids: list[UUID],
) -> None:
    _, body = _register_helper(auth_client, created_user_ids)
    user_id = UUID(str(body["user"]["id"]))
    csrf = str(body["csrf_token"])

    out = auth_client.post(
        "/api/v1/auth/logout",
        headers={auth_settings.CSRF_HEADER_NAME: csrf},
    )
    assert out.status_code == 200
    assert out.json()["revoked"] is True

    with _open_db(auth_settings) as db:
        session_row = db.scalar(
            select(AuthSession).where(AuthSession.user_id == user_id)
        )
        assert session_row is not None
        assert session_row.revoked_at is not None

    after = auth_client.get("/api/v1/auth/me")
    assert after.status_code == 401


def test_rbac_and_user_data_isolation(
    auth_client: TestClient,
    auth_settings: Settings,
    created_user_ids: list[UUID],
) -> None:
    # User A (member)
    _, body_a = _register_helper(auth_client, created_user_ids, email=_unique_email("a"))
    user_a_id = UUID(str(body_a["user"]["id"]))
    token_a, _ = create_access_token(
        user_id=user_a_id,
        role="member",
        settings=auth_settings,
    )

    # User B (promoted to admin in DB strictly inside test cleanup scope)
    _, body_b = _register_helper(auth_client, created_user_ids, email=_unique_email("b"))
    user_b_id = UUID(str(body_b["user"]["id"]))
    with _open_db(auth_settings) as db:
        user_b = db.get(User, user_b_id)
        assert user_b is not None
        user_b.role = "admin"
        db.add(
            SearchQuery(
                user_id=user_a_id,
                keyword="alpha-only",
                normalized_keyword="alpha-only",
                business_type="b2b",
                targeting_mode="radius",
                latitude=28.63,
                longitude=77.21,
                radius_km=10,
            )
        )
        db.add(
            SearchQuery(
                user_id=user_b_id,
                keyword="beta-only",
                normalized_keyword="beta-only",
                business_type="b2c",
                targeting_mode="radius",
                latitude=19.07,
                longitude=72.87,
                radius_km=15,
            )
        )
        db.commit()

    token_b, _ = create_access_token(
        user_id=user_b_id,
        role="admin",
        settings=auth_settings,
    )
    auth_client.cookies.clear()

    # RBAC check
    member_admin = auth_client.get(
        "/api/v1/_test/admin-only",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert member_admin.status_code == 403
    assert member_admin.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    admin_ok = auth_client.get(
        "/api/v1/_test/admin-only",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert admin_ok.status_code == 200
    assert admin_ok.json()["role"] == "admin"

    # Data isolation check
    a_searches = auth_client.get(
        "/api/v1/_test/my-searches",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    b_searches = auth_client.get(
        "/api/v1/_test/my-searches",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert a_searches.json()["keywords"] == ["alpha-only"]
    assert b_searches.json()["keywords"] == ["beta-only"]
