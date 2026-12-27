"""Tests for free-tier deployment compatibility fixes (Supabase, Upstash, Render, Vercel)."""

from __future__ import annotations

import json
from pathlib import Path
import ssl
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import get_engine
from app.models.audit_log import AuditLog
from app.models.report import Report
from app.models.search_query import SearchQuery
from app.models.user import User
from app.worker.celery_app import build_broker_ssl_options, build_transport_options
from main import create_app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_postgres_scheme_normalized_for_psycopg3() -> None:
    s = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgres://user:pass@db.example.supabase.co:5432/postgres",
    )
    assert s.sqlalchemy_database_url == (
        "postgresql+psycopg://user:pass@db.example.supabase.co:5432/postgres"
    )
    s2 = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgresql://user:pass@db.example.supabase.co:5432/postgres",
    )
    assert s2.sqlalchemy_database_url == (
        "postgresql+psycopg://user:pass@db.example.supabase.co:5432/postgres"
    )
    neon_pooled = (
        "postgresql://neondb_owner:pass@ep-cool-12345-pooler.ap-southeast-1.aws.neon.tech/"
        "neondb?sslmode=require&channel_binding=require"
    )
    s3 = Settings(_env_file=None, DATABASE_URL=neon_pooled)  # type: ignore[call-arg]
    assert s3.sqlalchemy_database_url == neon_pooled.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )


def test_neon_pooler_disables_psycopg_prepared_statements() -> None:
    from unittest.mock import patch
    from app.db.session import dispose_engine, get_engine

    neon_url = (
        "postgresql://user:pass@ep-demo-pooler.ap-southeast-1.aws.neon.tech/"
        "neondb?sslmode=require&channel_binding=require"
    )
    s = Settings(_env_file=None, DATABASE_URL=neon_url)  # type: ignore[call-arg]
    with patch("app.db.session.create_engine") as mock_ce:
        dispose_engine()
        get_engine(s)
        _, kwargs = mock_ce.call_args
        assert kwargs["connect_args"]["prepare_threshold"] is None
        assert kwargs["pool_pre_ping"] is True
        dispose_engine()


def test_upstash_rediss_ssl_and_reduced_chatter_options() -> None:
    assert build_broker_ssl_options("redis://127.0.0.1:6380/0") is None
    assert "heartbeat" not in build_transport_options("redis://127.0.0.1:6380/0")

    ssl_opts = build_broker_ssl_options("rediss://default:token@example.upstash.io:6379")
    assert ssl_opts == {"ssl_cert_reqs": ssl.CERT_REQUIRED}
    transport_opts = build_transport_options("rediss://default:token@example.upstash.io:6379")
    assert transport_opts["heartbeat"] == 120
    assert transport_opts["visibility_timeout"] == 3600


def test_vercel_and_render_configs_present_and_safe() -> None:
    vercel_path = REPO_ROOT / "vercel.json"
    render_path = REPO_ROOT / "render.yaml"
    assert vercel_path.is_file()
    assert render_path.is_file()

    vercel_cfg = json.loads(vercel_path.read_text(encoding="utf-8"))
    assert vercel_cfg["framework"] == "nextjs"
    rewrites = vercel_cfg.get("rewrites") or []
    assert any(r.get("source") == "/api/:path*" for r in rewrites)

    render_text = render_path.read_text(encoding="utf-8")
    assert "plan: free" in render_text
    assert "start_prod.sh" in render_text
    assert "UVICORN_WORKERS" in render_text
    assert "AUTO_MIGRATE" in render_text
    assert "healthCheckPath: /api/v1/health" in render_text
    # Confirm we did NOT provision expiring Render Free PostgreSQL
    assert "databases:" not in render_text
    assert "COOKIE_SECURE" in render_text

    start_script = REPO_ROOT / "backend" / "scripts" / "start_prod.sh"
    raw_bytes = start_script.read_bytes()
    assert b"\r\n" not in raw_bytes, "start_prod.sh must use LF line endings for Linux Docker"
    script_text = raw_bytes.decode("utf-8")
    assert "alembic upgrade head" in script_text
    assert "echo \"$DATABASE_URL\"" not in script_text
    assert "echo \"$DIRECT_DATABASE_URL\"" not in script_text


def test_health_schema_endpoint_reports_unconfigured_or_ready() -> None:
    unconf = Settings(_env_file=None, APP_ENV="test", LOG_LEVEL="WARNING", DATABASE_URL=None)  # type: ignore[call-arg]
    app = create_app(settings_override=unconf)
    with TestClient(app) as client:
        resp = client.get("/api/v1/health/schema")
    assert resp.status_code == 503
    assert resp.json()["ready"] is False
    assert resp.json()["tables"] == {"users": False, "auth_sessions": False}


def test_ephemeral_disk_pdf_regeneration_and_ownership(tmp_path: Path) -> None:
    base = Settings()
    if not base.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")

    reports_dir = tmp_path / "ephemeral_reports"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        DATABASE_URL=base.DATABASE_URL,
        JWT_SECRET_KEY="free-tier-pdf-regen-secret-key-at-least-32-chars-0123",  # type: ignore[arg-type]
        REPORTS_DIR=str(reports_dir),
    )
    engine = get_engine(settings)
    assert engine is not None
    uids = []
    try:
        with Session(engine) as db:
            owner = User(
                name="PDF Owner",
                email=f"pdf-owner-{uuid4().hex[:8]}@example.com",
                password_hash="non-login-hash",
                role="member",
                is_active=True,
            )
            other = User(
                name="PDF Other",
                email=f"pdf-other-{uuid4().hex[:8]}@example.com",
                password_hash="non-login-hash",
                role="member",
                is_active=True,
            )
            db.add_all([owner, other])
            db.flush()
            uids.extend([owner.id, other.id])
            sq = SearchQuery(
                user_id=owner.id,
                keyword="dental clinic",
                normalized_keyword="dental clinic",
                business_type="b2c",
                targeting_mode="radius",
                latitude=28.63,
                longitude=77.21,
                radius_km=5,
                language="hi",
                status="completed",
            )
            db.add(sq)
            db.commit()
            db.refresh(sq)
            sid = sq.id
            owner_tok, _ = create_access_token(user_id=owner.id, role="member", settings=settings)
            other_tok, _ = create_access_token(user_id=other.id, role="member", settings=settings)

        app = create_app(settings_override=settings)
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/reports",
                json={"search_id": str(sid), "language": "hi"},
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert created.status_code == 201
            report_id = created.json()["id"]
            pdf_file = reports_dir / f"{report_id}.pdf"
            assert pdf_file.is_file()

            # Simulate Render Free ephemeral disk wipe!
            pdf_file.unlink()
            assert not pdf_file.exists()

            # Other user MUST still receive 404
            assert (
                client.get(
                    f"/api/v1/reports/{report_id}/download",
                    headers={"Authorization": f"Bearer {other_tok}"},
                ).status_code
                == 404
            )

            # Owner download transparently regenerates valid PDF from persisted DB data
            dl = client.get(
                f"/api/v1/reports/{report_id}/download",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert dl.status_code == 200
            assert dl.content.startswith(b"%PDF-")
            assert b"0.70" not in dl.content
            assert b"multiplier" not in dl.content.lower()
    finally:
        with Session(engine) as db:
            if uids:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(uids)))
                db.execute(delete(Report).where(Report.user_id.in_(uids)))
                db.execute(delete(SearchQuery).where(SearchQuery.user_id.in_(uids)))
                db.execute(delete(User).where(User.id.in_(uids)))
                db.commit()
