"""Shared pytest fixtures for LOCAL FALCON V3 backend tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, clear_settings_cache
from main import create_app


@pytest.fixture(autouse=True)
def _reset_settings_cache() -> None:
    clear_settings_cache()


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        DATABASE_URL=None,
        CORS_ORIGINS=["http://localhost:3000", "http://127.0.0.1:3000"],
        POSTGIS_REQUIRED=True,
    )


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    app = create_app(settings_override=test_settings)
    with TestClient(app) as test_client:
        yield test_client
