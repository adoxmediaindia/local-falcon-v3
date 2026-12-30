"""Tests for the secure one-time, startup-only admin bootstrap service."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services.admin_bootstrap_service import (
    BOOTSTRAP_AUDIT_ACTION,
    bootstrap_admin_on_startup,
    run_one_time_admin_bootstrap,
)
from main import create_app


class _FakeScalarResult:
    def __init__(self, rows: list[User]) -> None:
        self._rows = rows

    def all(self) -> list[User]:
        return list(self._rows)


class _FakeSession:
    """Stateful SQLAlchemy-like session double for deterministic bootstrap tests."""

    def __init__(
        self,
        *,
        active_admins: int,
        matched_users: list[User],
        dialect_name: str = "sqlite",
        raise_on_scalar: Exception | None = None,
    ) -> None:
        self.active_admins = active_admins
        self.matched_users = matched_users
        self.dialect_name = dialect_name
        self.raise_on_scalar = raise_on_scalar
        self.added: list[object] = []
        self.committed = False
        self.rolled_back = False
        self.flushed = False
        self.closed = False
        self.executed_sql: list[str] = []
        self.last_user_stmt_sql: str | None = None

    def get_bind(self) -> SimpleNamespace:
        return SimpleNamespace(dialect=SimpleNamespace(name=self.dialect_name))

    def execute(self, stmt: object, params: object | None = None) -> None:
        self.executed_sql.append(str(stmt))

    def scalar(self, stmt: object) -> int:
        if self.raise_on_scalar is not None:
            raise self.raise_on_scalar
        return self.active_admins

    def scalars(self, stmt: object) -> _FakeScalarResult:
        self.last_user_stmt_sql = str(stmt)
        return _FakeScalarResult(self.matched_users)

    def add(self, obj: object) -> None:
        self.added.append(obj)

    def flush(self) -> None:
        self.flushed = True

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        self.closed = True


def _make_user(
    *,
    email: str = "owner@example.com",
    role: str = "member",
    is_active: bool = True,
    name: str = "Owner",
) -> User:
    return User(
        id=uuid4(),
        name=name,
        email=email,
        password_hash="preserved-argon2-hash",
        role=role,
        is_active=is_active,
    )


def test_config_normalizes_and_validates_bootstrap_admin_email() -> None:
    empty = Settings(_env_file=None, BOOTSTRAP_ADMIN_EMAIL="   ")  # type: ignore[call-arg]
    assert empty.BOOTSTRAP_ADMIN_EMAIL is None

    unset = Settings(_env_file=None)  # type: ignore[call-arg]
    assert unset.BOOTSTRAP_ADMIN_EMAIL is None

    valid = Settings(
        _env_file=None,  # type: ignore[call-arg]
        BOOTSTRAP_ADMIN_EMAIL="  Owner@Example.COM  ",
    )
    assert valid.BOOTSTRAP_ADMIN_EMAIL == "owner@example.com"

    for bad in ("not-an-email", "a@b", "a@b.com,c@d.com", "a b@c.com", "@example.com"):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, BOOTSTRAP_ADMIN_EMAIL=bad)  # type: ignore[call-arg]


def test_successful_promotion_writes_audit_log_and_preserves_fields() -> None:
    owner = _make_user(email="owner@example.com", role="member", is_active=True)
    other = _make_user(email="teammate@example.com", role="member", is_active=True)
    session = _FakeSession(active_admins=0, matched_users=[owner], dialect_name="postgresql")

    result = run_one_time_admin_bootstrap(
        session,  # type: ignore[arg-type]
        bootstrap_email="  Owner@Example.COM ",
    )

    assert result.status == "promoted"
    assert result.promoted is True
    assert result.user_id == str(owner.id)
    assert owner.role == "admin"
    assert owner.password_hash == "preserved-argon2-hash"
    assert other.role == "member"
    assert session.committed is True
    assert session.rolled_back is False
    assert session.flushed is True

    # PostgreSQL transaction-scoped advisory lock used (Neon PgBouncer-safe)
    assert any("pg_advisory_xact_lock" in sql for sql in session.executed_sql)
    assert session.last_user_stmt_sql is not None

    # No new User created; exactly one AuditLog entry recorded
    assert not any(isinstance(obj, User) for obj in session.added)
    audit_entries = [obj for obj in session.added if isinstance(obj, AuditLog)]
    assert len(audit_entries) == 1
    entry = audit_entries[0]
    assert entry.actor_user_id is None
    assert entry.action == BOOTSTRAP_AUDIT_ACTION
    assert entry.target_type == "user"
    assert entry.target_id == str(owner.id)
    assert entry.details_json == {
        "source": "BOOTSTRAP_ADMIN_EMAIL",
        "previous_role": "member",
        "new_role": "admin",
        "email": "owner@example.com",
    }

    # Idempotency: running a second time sees active_admins=1 and skips cleanly
    second_session = _FakeSession(active_admins=1, matched_users=[owner], dialect_name="postgresql")
    second = run_one_time_admin_bootstrap(
        second_session,  # type: ignore[arg-type]
        bootstrap_email="owner@example.com",
    )
    assert second.status == "skipped_admin_exists"
    assert second.promoted is False
    assert second_session.committed is False
    assert second_session.added == []


def test_no_matching_user_aborts_without_creating_account() -> None:
    session = _FakeSession(active_admins=0, matched_users=[])

    result = run_one_time_admin_bootstrap(
        session,  # type: ignore[arg-type]
        bootstrap_email="missing@example.com",
    )

    assert result.status == "skipped_user_not_found"
    assert result.promoted is False
    assert result.user_id is None
    assert session.committed is False
    assert session.rolled_back is True
    assert session.added == []


def test_multiple_matching_users_aborts_safely() -> None:
    u1 = _make_user(email="Owner@example.com", role="member", is_active=True)
    u2 = _make_user(email="owner@example.com", role="member", is_active=True)
    session = _FakeSession(active_admins=0, matched_users=[u1, u2])

    result = run_one_time_admin_bootstrap(
        session,  # type: ignore[arg-type]
        bootstrap_email="owner@example.com",
    )

    assert result.status == "skipped_multiple_matches"
    assert result.promoted is False
    assert u1.role == "member"
    assert u2.role == "member"
    assert session.committed is False
    assert session.rolled_back is True
    assert session.added == []


def test_existing_active_admin_prevents_promotion() -> None:
    member = _make_user(email="owner@example.com", role="member", is_active=True)
    session = _FakeSession(active_admins=1, matched_users=[member])

    result = run_one_time_admin_bootstrap(
        session,  # type: ignore[arg-type]
        bootstrap_email="owner@example.com",
    )

    assert result.status == "skipped_admin_exists"
    assert result.promoted is False
    assert member.role == "member"
    assert session.committed is False
    assert session.rolled_back is True
    assert session.added == []


def test_inactive_user_rejected() -> None:
    inactive_owner = _make_user(email="owner@example.com", role="member", is_active=False)
    session = _FakeSession(active_admins=0, matched_users=[inactive_owner])

    result = run_one_time_admin_bootstrap(
        session,  # type: ignore[arg-type]
        bootstrap_email="owner@example.com",
    )

    assert result.status == "skipped_user_inactive"
    assert result.promoted is False
    assert result.user_id == str(inactive_owner.id)
    assert inactive_owner.role == "member"
    assert inactive_owner.is_active is False
    assert session.committed is False
    assert session.rolled_back is True
    assert session.added == []


def test_non_member_role_rejected() -> None:
    viewer = _make_user(email="owner@example.com", role="viewer", is_active=True)
    session = _FakeSession(active_admins=0, matched_users=[viewer])

    result = run_one_time_admin_bootstrap(
        session,  # type: ignore[arg-type]
        bootstrap_email="owner@example.com",
    )

    assert result.status == "skipped_unexpected_role"
    assert result.promoted is False
    assert viewer.role == "viewer"
    assert session.committed is False
    assert session.rolled_back is True
    assert session.added == []


def test_database_error_rolls_back_without_leaking_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_url = "postgresql://neondb_owner:supersecretpassword@db.example/neondb"
    session = _FakeSession(
        active_admins=0,
        matched_users=[],
        raise_on_scalar=RuntimeError(f"Connection failed for {secret_url}"),
    )

    with caplog.at_level("ERROR"):
        result = run_one_time_admin_bootstrap(
            session,  # type: ignore[arg-type]
            bootstrap_email="owner@example.com",
        )

    assert result.status == "error"
    assert result.promoted is False
    assert session.committed is False
    assert session.rolled_back is True
    assert "supersecretpassword" not in result.reason
    assert secret_url not in caplog.text
    assert "supersecretpassword" not in caplog.text


def test_normal_startup_without_env_var_does_not_touch_database() -> None:
    settings = Settings(_env_file=None, APP_ENV="test", DATABASE_URL=None)  # type: ignore[call-arg]
    with patch("app.services.admin_bootstrap_service.get_session_factory") as mock_factory:
        result = bootstrap_admin_on_startup(settings)
        assert result.status == "skipped_not_configured"
        assert result.promoted is False
        mock_factory.assert_not_called()

    with patch("main.bootstrap_admin_on_startup") as mock_boot:
        app = create_app(settings_override=settings)
        with TestClient(app) as client:
            resp = client.get("/api/v1/health/cache")
            assert resp.status_code == 200
        mock_boot.assert_not_called()


def test_startup_with_env_var_invokes_bootstrap_and_handles_missing_db() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        DATABASE_URL=None,
        BOOTSTRAP_ADMIN_EMAIL="owner@example.com",
    )
    result = bootstrap_admin_on_startup(settings)
    assert result.status == "skipped_no_database"
    assert result.promoted is False

    with patch("main.bootstrap_admin_on_startup") as mock_boot:
        app = create_app(settings_override=settings)
        with TestClient(app) as client:
            assert client.get("/api/v1/health/cache").status_code == 200
        mock_boot.assert_called_once_with(settings)


def test_no_public_bootstrap_endpoint_added() -> None:
    settings = Settings(_env_file=None, APP_ENV="test", DATABASE_URL=None)  # type: ignore[call-arg]
    app = create_app(settings_override=settings)
    paths = [getattr(route, "path", "") for route in app.routes]
    assert not any("bootstrap" in p.lower() for p in paths)
