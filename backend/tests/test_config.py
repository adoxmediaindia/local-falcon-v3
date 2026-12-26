"""Configuration, validation, and PostGIS metadata tests."""

from __future__ import annotations

from pydantic import ValidationError
import pytest

from app.core.config import Settings
from app.db.base import Base, DEFAULT_WGS84_SRID, postgis_geometry


def test_default_settings_without_database() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.APP_NAME == "LOCAL FALCON V3 API"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.DATABASE_URL is None
    assert settings.is_database_configured is False
    assert settings.POSTGIS_SRID == DEFAULT_WGS84_SRID
    assert "http://localhost:3000" in settings.CORS_ORIGINS


def test_empty_database_url_treated_as_unconfigured() -> None:
    settings = Settings(_env_file=None, DATABASE_URL="   ")  # type: ignore[call-arg]
    assert settings.DATABASE_URL is None
    assert settings.is_database_configured is False
    assert settings.sqlalchemy_database_url is None


def test_invalid_database_scheme_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, DATABASE_URL="sqlite:///./local.db")  # type: ignore[call-arg]


def test_database_url_normalized_to_psycopg3_and_redacted() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgresql://app_user:super_secret_pw@db.internal:5432/lf_v3",
    )
    assert settings.sqlalchemy_database_url == (
        "postgresql+psycopg://app_user:super_secret_pw@db.internal:5432/lf_v3"
    )
    safe = settings.safe_database_target()
    assert safe == {
        "configured": True,
        "driver": "psycopg",
        "host": "db.internal",
        "port": 5432,
        "database": "lf_v3",
    }
    assert "super_secret_pw" not in str(safe)
    assert "app_user" not in str(safe)


def test_cors_origins_parses_csv_and_json() -> None:
    csv_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        CORS_ORIGINS="http://localhost:3000, https://app.example.com",  # type: ignore[arg-type]
    )
    assert csv_settings.CORS_ORIGINS == [
        "http://localhost:3000",
        "https://app.example.com",
    ]

    json_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        CORS_ORIGINS='["http://localhost:3000","https://staging.example.com"]',  # type: ignore[arg-type]
    )
    assert json_settings.CORS_ORIGINS == [
        "http://localhost:3000",
        "https://staging.example.com",
    ]


def test_cors_rejects_wildcard_with_credentials() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            CORS_ORIGINS=["*"],
            CORS_ALLOW_CREDENTIALS=True,
        )


def test_api_prefix_validation() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, API_V1_PREFIX="api/v1")  # type: ignore[call-arg]

    trimmed = Settings(_env_file=None, API_V1_PREFIX="/api/v1/")  # type: ignore[call-arg]
    assert trimmed.API_V1_PREFIX == "/api/v1"


def test_postgis_geometry_helper_and_metadata() -> None:
    col = postgis_geometry("POLYGON")
    assert col.geometry_type == "POLYGON"
    assert col.srid == 4326
    assert col.spatial_index is True
    assert "pk" in Base.metadata.naming_convention
