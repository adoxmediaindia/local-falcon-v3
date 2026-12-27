"""Alembic migration environment configured for SQLAlchemy 2.x and PostGIS."""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.models import Base  # noqa: F401 — imports all 10 registered ORM models

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

_POSTGIS_SYSTEM_TABLES = frozenset(
    {
        "spatial_ref_sys",
        "geography_columns",
        "geometry_columns",
        "raster_columns",
        "raster_overviews",
    }
)


def _get_database_url() -> str:
    # Prefer direct (non-pooler) URL for DDL migrations when provided (e.g., Neon).
    direct = (os.getenv("DIRECT_DATABASE_URL") or "").strip()
    if direct:
        if direct.startswith("postgres://"):
            return direct.replace("postgres://", "postgresql+psycopg://", 1)
        if direct.startswith("postgresql://"):
            return direct.replace("postgresql://", "postgresql+psycopg://", 1)
        return direct
    settings = get_settings()
    url = settings.sqlalchemy_database_url
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set it in backend/.env before running Alembic."
        )
    return url


def _include_object(
    obj: object,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: object,
) -> bool:
    """Exclude PostGIS extension system tables and defer to GeoAlchemy2 helpers."""
    if type_ == "table" and name in _POSTGIS_SYSTEM_TABLES:
        return False
    return bool(alembic_helpers.include_object(obj, name, type_, reflected, compare_to))


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without opening a live DB connection."""
    url = _get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=_include_object,
        process_revision_directives=alembic_helpers.writer,
        render_item=alembic_helpers.render_item,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode scoped to public schema (never tiger/topology)."""
    url = _get_database_url()
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = url

    connect_args: dict[str, object] = {}
    if "-pooler." in url.lower():
        # Neon PgBouncer transaction pooler rejects startup 'options' params and
        # requires disabling Psycopg 3 automatic prepared statements.
        connect_args["prepare_threshold"] = None
    else:
        connect_args["options"] = "-csearch_path=public"

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=_include_object,
            process_revision_directives=alembic_helpers.writer,
            render_item=alembic_helpers.render_item,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
