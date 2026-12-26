"""Health endpoint, CORS, structured error, and DB probe tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.services.health_service import check_database_health


def test_health_endpoint_reports_unconfigured_database(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert "X-Request-ID" in response.headers

    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["api_prefix"] == "/api/v1"
    assert payload["database"]["configured"] is False
    assert payload["database"]["status"] == "unconfigured"
    assert payload["database"]["postgis_status"] == "unknown"


def test_health_db_endpoint_reports_unconfigured(client: TestClient) -> None:
    response = client.get("/api/v1/health/db")
    assert response.status_code == 503

    payload = response.json()
    assert payload["configured"] is False
    assert payload["status"] == "unconfigured"
    assert payload["driver"] == "psycopg"


def test_structured_404_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "req-123"})
    assert response.status_code == 404
    assert response.headers["X-Request-ID"] == "req-123"

    payload = response.json()
    assert payload["error"]["code"] == "HTTP_404"
    assert payload["error"]["request_id"] == "req-123"
    assert isinstance(payload["error"]["message"], str)


def test_cors_allows_nextjs_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_cors_blocks_disallowed_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in response.headers


def test_database_health_probe_unreachable_redacts_credentials() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgresql+psycopg://secret_user:secret_pass@127.0.0.1:5439/lf_v3",
    )
    fake_engine = MagicMock()
    fake_engine.connect.side_effect = OperationalError(
        "SELECT 1", {}, Exception("password authentication failed for secret_user")
    )

    with patch("app.services.health_service.get_engine", return_value=fake_engine):
        info = check_database_health(settings)

    assert info.configured is True
    assert info.status == "unreachable"
    assert info.error is not None
    assert "secret_pass" not in info.error
    assert "secret_user" not in info.error
    assert "OperationalError" in info.error


def test_database_health_probe_connected_with_postgis() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/lf_v3",
    )
    fake_conn = MagicMock()
    fake_conn.execute.side_effect = [
        MagicMock(),
        MagicMock(first=MagicMock(return_value=("3.5.1",))),
    ]
    fake_cm = MagicMock()
    fake_cm.__enter__.return_value = fake_conn
    fake_cm.__exit__.return_value = False
    fake_engine = MagicMock()
    fake_engine.connect.return_value = fake_cm

    with patch("app.services.health_service.get_engine", return_value=fake_engine):
        info = check_database_health(settings)

    assert info.configured is True
    assert info.status == "connected"
    assert info.postgis_status == "available"
    assert info.postgis_version == "3.5.1"
    assert info.latency_ms is not None
