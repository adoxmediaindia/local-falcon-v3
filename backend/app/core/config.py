"""Environment-based application settings powered by Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
import json
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from typing_extensions import Annotated

AppEnv = Literal["development", "staging", "production", "test"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LogFormat = Literal["console", "json"]
SameSitePolicy = Literal["lax", "strict", "none"]

_ALLOWED_DB_SCHEMES = ("postgresql+psycopg://", "postgresql://", "postgres://")


class Settings(BaseSettings):
    """Validated runtime configuration loaded from environment and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    APP_NAME: str = Field(default="LOCAL FALCON V3 API", min_length=1)
    APP_VERSION: str = Field(default="0.1.0", min_length=1)
    APP_ENV: AppEnv = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Server
    HOST: str = "127.0.0.1"
    PORT: int = Field(default=8000, ge=1, le=65535)

    # Logging
    LOG_LEVEL: LogLevel = "INFO"
    LOG_FORMAT: LogFormat = "console"

    # CORS (supports comma-separated string or JSON array in env vars)
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )
    CORS_ALLOW_CREDENTIALS: bool = True

    # Database (PostgreSQL + PostGIS via Psycopg 3)
    DATABASE_URL: str | None = None
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=200)
    DB_POOL_TIMEOUT_SECONDS: int = Field(default=30, ge=1, le=300)
    DB_CONNECT_TIMEOUT_SECONDS: int = Field(default=5, ge=1, le=60)
    DB_ECHO: bool = False

    # PostGIS
    POSTGIS_REQUIRED: bool = True
    POSTGIS_SRID: int = Field(default=4326, ge=1)

    # Authentication & JWT (keep JWT_SECRET_KEY strictly in environment / .env)
    JWT_SECRET_KEY: SecretStr | None = None
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=120)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)

    # Secure cookies & CSRF protection
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: SameSitePolicy = "lax"
    COOKIE_DOMAIN: str | None = None
    ACCESS_COOKIE_NAME: str = "lf_access_token"
    REFRESH_COOKIE_NAME: str = "lf_refresh_token"
    CSRF_COOKIE_NAME: str = "lf_csrf_token"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"

    # Rate limiting (sliding-window per IP and IP+email)
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=100)
    LOGIN_RATE_LIMIT_IP_MAX_ATTEMPTS: int = Field(default=20, ge=1, le=500)
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=10, le=3600)

    # Optional external providers (never hardcoded; leave empty until configured)
    DATAFORSEO_LOGIN: str | None = None
    DATAFORSEO_PASSWORD: SecretStr | None = None
    DATAFORSEO_BASE_URL: str = "https://api.dataforseo.com"
    OVERPASS_API_URL: str = "https://overpass-api.de/api/interpreter"
    NOMINATIM_API_URL: str = "https://nominatim.openstreetmap.org"
    PROVIDER_TIMEOUT_SECONDS: float = Field(default=15.0, ge=2.0, le=60.0)
    PROVIDER_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    PROVIDER_USER_AGENT: str = "LocalFalconV3/0.1 (AdoxMedia)"

    # Optional Redis cache URL (falls back to process memory TTL cache in local dev)
    REDIS_URL: str | None = None

    # Optional one-time admin bootstrap (startup-only; no HTTP endpoint exposed)
    BOOTSTRAP_ADMIN_EMAIL: str | None = None

    # Demand engine defaults (admin-editable at runtime in system_settings)
    DEFAULT_DEMAND_MULTIPLIER: float = Field(default=0.70, gt=0.0, le=1.0)
    ESTIMATION_METHOD_VERSION: str = "v1.0"

    # Reports output directory (safe local/volume directory; never public web root)
    REPORTS_DIR: str = "storage/reports"

    @field_validator("API_V1_PREFIX")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")
        if len(cleaned) > 1:
            cleaned = cleaned.rstrip("/")
        return cleaned

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, list):
            origins = [str(item).strip() for item in value if str(item).strip()]
        elif isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON value must be a list of strings.")
                origins = [str(item).strip() for item in parsed if str(item).strip()]
            else:
                origins = [item.strip() for item in raw.split(",") if item.strip()]
        else:
            raise ValueError("CORS_ORIGINS must be a comma-separated string or list.")

        for origin in origins:
            if origin == "*":
                continue
            parsed_url = urlsplit(origin)
            if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
                raise ValueError(
                    f"Invalid CORS origin '{origin}'. Expected http(s)://host[:port]."
                )
        return origins

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def validate_database_url(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("DATABASE_URL must be a string.")
        cleaned = value.strip()
        if not cleaned:
            return None
        if not cleaned.startswith(_ALLOWED_DB_SCHEMES):
            raise ValueError(
                "DATABASE_URL must use a PostgreSQL URI scheme "
                "('postgresql+psycopg://', 'postgresql://', or 'postgres://')."
            )
        parsed = urlsplit(cleaned)
        if not parsed.hostname:
            raise ValueError("DATABASE_URL must include a database hostname.")
        return cleaned

    @field_validator("JWT_SECRET_KEY", mode="before")
    @classmethod
    def validate_jwt_secret(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, SecretStr):
            raw = value.get_secret_value().strip()
        elif isinstance(value, str):
            raw = value.strip()
        else:
            raise ValueError("JWT_SECRET_KEY must be a string.")
        if not raw:
            return None
        if len(raw) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long.")
        return raw

    @field_validator("COOKIE_DOMAIN", mode="before")
    @classmethod
    def normalize_cookie_domain(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("BOOTSTRAP_ADMIN_EMAIL", mode="before")
    @classmethod
    def normalize_bootstrap_admin_email(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("BOOTSTRAP_ADMIN_EMAIL must be a string.")
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        if any(ch.isspace() or ch in ",;" for ch in cleaned):
            raise ValueError("BOOTSTRAP_ADMIN_EMAIL must be a single valid email address.")
        local, sep, domain = cleaned.partition("@")
        if not sep or not local or "@" in domain or "." not in domain or domain.startswith(".") or domain.endswith("."):
            raise ValueError("BOOTSTRAP_ADMIN_EMAIL must be a single valid email address.")
        return cleaned

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if self.CORS_ALLOW_CREDENTIALS and "*" in self.CORS_ORIGINS:
            raise ValueError(
                "Wildcard '*' in CORS_ORIGINS is not allowed when "
                "CORS_ALLOW_CREDENTIALS=true."
            )
        if self.COOKIE_SAMESITE == "none" and not self.COOKIE_SECURE:
            raise ValueError("COOKIE_SECURE must be true when COOKIE_SAMESITE='none'.")
        if self.APP_ENV == "production":
            if self.JWT_SECRET_KEY is None:
                raise ValueError("JWT_SECRET_KEY is required in production.")
            if not self.COOKIE_SECURE:
                raise ValueError("COOKIE_SECURE must be true in production.")
        return self

    @property
    def is_dataforseo_configured(self) -> bool:
        return bool(
            self.DATAFORSEO_LOGIN
            and self.DATAFORSEO_PASSWORD is not None
            and self.DATAFORSEO_PASSWORD.get_secret_value().strip()
        )

    @property
    def is_jwt_configured(self) -> bool:
        return self.JWT_SECRET_KEY is not None

    def require_jwt_secret(self) -> str:
        if self.JWT_SECRET_KEY is None:
            raise RuntimeError(
                "JWT_SECRET_KEY is not configured. Set a >=32 character secret in backend/.env."
            )
        return self.JWT_SECRET_KEY.get_secret_value()

    @property
    def is_database_configured(self) -> bool:
        return self.DATABASE_URL is not None

    @property
    def sqlalchemy_database_url(self) -> str | None:
        """Return a SQLAlchemy URL guaranteed to target Psycopg 3 when configured."""
        if self.DATABASE_URL is None:
            return None
        if self.DATABASE_URL.startswith("postgres://"):
            return self.DATABASE_URL.replace(
                "postgres://", "postgresql+psycopg://", 1
            )
        if self.DATABASE_URL.startswith("postgresql://"):
            return self.DATABASE_URL.replace(
                "postgresql://", "postgresql+psycopg://", 1
            )
        return self.DATABASE_URL

    def safe_database_target(self) -> dict[str, object]:
        """Return non-secret connection metadata safe for logging and diagnostics."""
        if not self.DATABASE_URL:
            return {"configured": False, "driver": "psycopg", "host": None, "database": None}
        parsed = urlsplit(self.DATABASE_URL)
        return {
            "configured": True,
            "driver": "psycopg",
            "host": parsed.hostname,
            "port": parsed.port or 5432,
            "database": parsed.path.lstrip("/") or None,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated application settings."""
    return Settings()


def clear_settings_cache() -> None:
    """Clear the cached Settings instance (primarily for tests)."""
    get_settings.cache_clear()
