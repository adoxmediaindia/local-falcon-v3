"""Lazy SQLAlchemy 2.x engine/session management for PostgreSQL + Psycopg 3."""

from __future__ import annotations

from collections.abc import Generator
import logging
import threading

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.errors import DatabaseNotConfiguredError

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_bound_url: str | None = None


def get_engine(settings: Settings | None = None) -> Engine | None:
    """Return a lazily initialized SQLAlchemy engine, or None when unconfigured."""
    global _engine, _session_factory, _bound_url

    cfg = settings or get_settings()
    url = cfg.sqlalchemy_database_url
    if not url:
        return None

    with _lock:
        if _engine is not None and _bound_url == url:
            return _engine

        if _engine is not None:
            _engine.dispose()

        connect_args: dict[str, object] = {
            "connect_timeout": cfg.DB_CONNECT_TIMEOUT_SECONDS,
        }
        # Neon pooled URLs (-pooler.) run PgBouncer in transaction mode; disable
        # automatic server-side prepared statements in Psycopg 3 to prevent clashes.
        if "-pooler." in url.lower():
            connect_args["prepare_threshold"] = None

        _engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=cfg.DB_POOL_SIZE,
            max_overflow=cfg.DB_MAX_OVERFLOW,
            pool_timeout=cfg.DB_POOL_TIMEOUT_SECONDS,
            echo=cfg.DB_ECHO,
            connect_args=connect_args,
        )
        _session_factory = sessionmaker(
            bind=_engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        _bound_url = url
        logger.info(
            "SQLAlchemy engine initialized",
            extra=cfg.safe_database_target(),
        )
        return _engine


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session] | None:
    """Return the configured sessionmaker, or None when DATABASE_URL is unset."""
    engine = get_engine(settings)
    if engine is None:
        return None
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session or raising 503 if unconfigured."""
    factory = get_session_factory()
    if factory is None:
        raise DatabaseNotConfiguredError()

    session = factory()
    try:
        yield session
    finally:
        session.close()


def dispose_engine() -> None:
    """Cleanly dispose the active SQLAlchemy engine (used on shutdown and tests)."""
    global _engine, _session_factory, _bound_url
    with _lock:
        if _engine is not None:
            _engine.dispose()
            _engine = None
            _session_factory = None
            _bound_url = None
            logger.info("SQLAlchemy engine disposed")
