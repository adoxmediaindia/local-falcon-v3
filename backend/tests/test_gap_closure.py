"""Tests for gap-closure milestones: Redis cache, Hindi PDF, Celery, GIS, DataForSEO."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.cache import RedisOrMemoryCache
from app.core.config import Settings
from app.db.session import get_engine
from app.models.competitor import Competitor
from app.models.search_metric import SearchMetric
from app.models.search_query import SearchQuery
from app.models.user import User
from app.providers.dataforseo_provider import (
    INDIA_LOCATION_CODE,
    DataForSEOKeywordProvider,
)
from app.services.devanagari_text import contains_devanagari, shape_text
from app.services.report_service import generate_search_report_pdf
from app.services.search_service import run_search_analysis
from app.worker.celery_app import celery_app
from main import create_app


# ---------------------------------------------------------------------------
# Priority 1: Redis cache adapter & fallback behavior
# ---------------------------------------------------------------------------


class _FakeRedis:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.store: dict[str, tuple[int, str]] = {}

    def get(self, key: str):
        if self.fail:
            raise ConnectionError("Redis down")
        entry = self.store.get(key)
        return entry[1] if entry else None

    def setex(self, key: str, ttl: int, value: str):
        if self.fail:
            raise ConnectionError("Redis down")
        self.store[key] = (ttl, value)

    def delete(self, key: str):
        if self.fail:
            raise ConnectionError("Redis down")
        self.store.pop(key, None)

    def ping(self) -> bool:
        if self.fail:
            raise ConnectionError("Redis down")
        return True


def test_redis_cache_json_roundtrip_and_ttl() -> None:
    fake = _FakeRedis()
    cache = RedisOrMemoryCache(client_override=fake)
    cache.set("overpass:test", [{"name": "Clinic"}], ttl_seconds=600)
    assert cache.get("overpass:test") == [{"name": "Clinic"}]
    stored_ttl, raw = fake.store["lfv3:cache:overpass:test"]
    assert stored_ttl == 600
    assert json.loads(raw) == [{"name": "Clinic"}]
    health = cache.health()
    assert health["backend"] == "redis"
    assert health["connected"] is True
    assert health["status"] == "connected"


def test_redis_cache_outage_falls_back_gracefully_to_memory() -> None:
    failing = _FakeRedis(fail=True)
    cache = RedisOrMemoryCache(client_override=failing)
    cache.set("nominatim:delhi", [{"label": "Delhi"}], ttl_seconds=60)
    assert cache.get("nominatim:delhi") == [{"label": "Delhi"}]
    health = cache.health()
    assert health["configured"] is True
    assert health["connected"] is False
    assert health["backend"] == "memory"
    assert health["status"] == "degraded_fallback"


@pytest.mark.parametrize(
    "bad_key",
    ["user:123:leads", "session:abc", "auth:token", "cache:user:42:data"],
)
def test_shared_cache_rejects_private_user_keys(bad_key: str) -> None:
    cache = RedisOrMemoryCache()
    with pytest.raises(ValueError, match="private key"):
        cache.set(bad_key, {"secret": True})
    with pytest.raises(ValueError, match="private key"):
        cache.get(bad_key)


def test_health_cache_endpoint_honest_memory_status() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        REDIS_URL=None,
    )
    app = create_app(settings_override=settings)
    with TestClient(app) as client:
        resp = client.get("/api/v1/health/cache")
    assert resp.status_code == 200
    body = resp.json()
    assert body["backend"] in ("memory", "redis")
    assert "status" in body


# ---------------------------------------------------------------------------
# Priority 2: Hindi Devanagari HarfBuzz PDF shaping
# ---------------------------------------------------------------------------


def test_devanagari_shaping_and_hindi_pdf_generation() -> None:
    assert contains_devanagari("डेंटल क्लिनिक") is True
    assert contains_devanagari("Dental Clinic") is False

    shaped_glyphs, width_em = shape_text("क्लिनिक", bold=False)
    assert len(shaped_glyphs) >= 4
    assert width_em > 0.0

    search = SearchQuery(
        id=uuid4(),
        keyword="डेंटल क्लिनिक",
        category="स्वास्थ्य सेवा",
        normalized_keyword="डेंटल क्लिनिक",
        business_type="b2c",
        targeting_mode="radius",
        latitude=28.6315,
        longitude=77.2167,
        radius_km=10,
        language="hi",
        status="completed",
    )
    metric = SearchMetric(
        search_id=search.id,
        provider="dataforseo_keywords",
        source_period="monthly_avg_12m",
        search_volume_min=1000,
        search_volume_max=2000,
        website_demand_min=700,
        website_demand_max=1400,
        confidence="medium",
    )
    comp = Competitor(
        search_id=search.id,
        business_name="मुस्कान डेंटल क्लिनिक",
        category="dentist",
        source="osm_overpass",
        website_status="no_website",
        website_status_label="Website Not Found in Available Data",
        opportunity_classification="Website Missing in Available Data",
    )
    pdf_bytes = generate_search_report_pdf(
        search=search,
        metrics=[metric],
        competitors=[comp],
        branding={
            "agency_name": "AdoxMedia",
            "product_name": "LOCAL FALCON V3",
            "tagline": "Discover Local Demand. Win More Business.",
            "disclaimer": "यह अनुमान केवल उपलब्ध सत्यापित डेटा पर आधारित है।",
        },
        language="hi",
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 50_000
    assert b"0.70" not in pdf_bytes
    assert b"multiplier" not in pdf_bytes.lower()


# ---------------------------------------------------------------------------
# Priority 3: Celery configuration & honest failure status
# ---------------------------------------------------------------------------


def test_celery_uses_json_only_and_late_ack() -> None:
    import app.worker.tasks  # noqa: F401 - register task on lazy Celery app

    assert celery_app.conf.task_serializer == "json"
    assert celery_app.conf.result_serializer == "json"
    assert celery_app.conf.task_acks_late is True
    assert "local_falcon_v3.run_search_analysis" in celery_app.tasks


def test_search_marks_failed_when_discovery_errors_and_no_metrics() -> None:
    base = Settings()
    if not base.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")
    engine = get_engine(base)
    assert engine is not None

    uid = None
    sid = None
    try:
        with Session(engine) as db:
            u = User(
                name="Fail Check",
                email=f"failcheck-{uuid4().hex[:8]}@example.com",
                password_hash="non-login-test-hash",
                role="member",
                is_active=True,
            )
            db.add(u)
            db.flush()
            uid = u.id
            sq = SearchQuery(
                user_id=uid,
                keyword="dental",
                normalized_keyword="dental",
                business_type="b2c",
                targeting_mode="radius",
                latitude=28.63,
                longitude=77.21,
                radius_km=5,
                language="en",
                status="pending",
            )
            db.add(sq)
            db.commit()
            sid = sq.id

            fake_reg = MagicMock()
            fake_reg.keyword_provider.fetch_metrics.return_value = None
            fake_reg.discovery_provider.discover_radius.side_effect = RuntimeError("Overpass 503")

            res = run_search_analysis(
                db,
                search_id=sid,
                user_id=uid,
                settings=base,
                registry=fake_reg,
            )
            assert res.status == "failed"
            assert res.progress_stage is not None
            assert res.progress_stage.startswith("discovery_failed")
            assert "Overpass 503" in (res.discovery_provider_message or "")
    finally:
        with Session(engine) as db:
            if sid is not None:
                db.execute(delete(SearchQuery).where(SearchQuery.id == sid))
            if uid is not None:
                db.execute(delete(User).where(User.id == uid))
            db.commit()


# ---------------------------------------------------------------------------
# Priority 4: Administrative GIS GeoJSON importer (dry-run PostGIS validation)
# ---------------------------------------------------------------------------


def test_gis_importer_validates_polygon_in_postgis_dry_run(tmp_path: Path) -> None:
    base = Settings()
    if not base.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")

    from scripts.import_admin_boundaries import import_geojson_boundaries

    sample_geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"ST_NM": "__DryRunTestState__"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [77.1, 28.5],
                            [77.3, 28.5],
                            [77.3, 28.7],
                            [77.1, 28.7],
                            [77.1, 28.5],
                        ]
                    ],
                },
            },
            {
                "type": "Feature",
                "properties": {"ST_NM": "InvalidPoint"},
                "geometry": {"type": "Point", "coordinates": [77.2, 28.6]},
            },
        ],
    }
    path = tmp_path / "states.geojson"
    path.write_text(json.dumps(sample_geojson), encoding="utf-8")

    stats = import_geojson_boundaries(
        geojson_path=path,
        location_type="state",
        name_prop="ST_NM",
        data_source="Test DryRun",
        dry_run=True,
    )
    assert stats["processed"] == 1
    assert stats["inserted"] == 1
    assert stats["skipped_invalid"] == 1


# ---------------------------------------------------------------------------
# Priority 5: DataForSEO adapter (no real paid calls!)
# ---------------------------------------------------------------------------


def test_dataforseo_unconfigured_returns_none_without_http() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATAFORSEO_LOGIN=None,
        DATAFORSEO_PASSWORD=None,
    )
    provider = DataForSEOKeywordProvider(settings)
    assert provider.health().configured is False
    assert provider.fetch_metrics("dental clinic", location_name="India") is None


def test_dataforseo_parses_india_location_and_monthly_range() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATAFORSEO_LOGIN="mock-login",
        DATAFORSEO_PASSWORD="mock-password",  # type: ignore[arg-type]
        PROVIDER_MAX_RETRIES=0,
    )
    provider = DataForSEOKeywordProvider(settings)

    assert DataForSEOKeywordProvider._build_location_clause("India") == {
        "location_code": INDIA_LOCATION_CODE
    }
    assert DataForSEOKeywordProvider._build_location_clause("Jaipur") == {
        "location_name": "Jaipur,India"
    }

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.raise_for_status.return_value = None
    fake_resp.json.return_value = {
        "status_code": 20000,
        "tasks": [
            {
                "status_code": 20000,
                "result": [
                    {
                        "search_volume": 1200,
                        "monthly_searches": [
                            {"search_volume": 900},
                            {"search_volume": 1500},
                        ],
                    }
                ],
            }
        ],
    }

    with patch("app.providers.dataforseo_provider.provider_cache") as mock_cache, patch(
        "app.providers.dataforseo_provider.httpx.Client"
    ) as mock_client:
        mock_cache.get.return_value = None
        mock_client.return_value.__enter__.return_value.post.return_value = fake_resp
        metric = provider.fetch_metrics("dental clinic", location_name="India", language="en")

    assert metric is not None
    assert metric.search_volume_min == 900
    assert metric.search_volume_max == 1500
    assert metric.geographic_coverage["location_code"] == 2356
    mock_cache.set.assert_called_once()


def test_dataforseo_does_not_retry_on_http_401() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATAFORSEO_LOGIN="bad-login",
        DATAFORSEO_PASSWORD="bad-password",  # type: ignore[arg-type]
        PROVIDER_MAX_RETRIES=2,
    )
    provider = DataForSEOKeywordProvider(settings)
    fake_401 = MagicMock()
    fake_401.status_code = 401

    with patch("app.providers.dataforseo_provider.provider_cache") as mock_cache, patch(
        "app.providers.dataforseo_provider.httpx.Client"
    ) as mock_client:
        mock_cache.get.return_value = None
        post_fn = mock_client.return_value.__enter__.return_value.post
        post_fn.return_value = fake_401
        assert provider.fetch_metrics("dental", location_name="India") is None
        assert post_fn.call_count == 1


def test_admin_provider_test_endpoint_rbac_and_zero_cost() -> None:
    from app.core.security import create_access_token

    base = Settings()
    if not base.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")
    secret = "admin-provider-test-jwt-secret-key-at-least-32-chars-01"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        DATABASE_URL=base.DATABASE_URL,
        JWT_SECRET_KEY=secret,  # type: ignore[arg-type]
        DATAFORSEO_LOGIN=None,
        DATAFORSEO_PASSWORD=None,
    )
    engine = get_engine(settings)
    assert engine is not None
    uids = []
    try:
        with Session(engine) as db:
            m = User(
                name="M",
                email=f"ptest-m-{uuid4().hex[:8]}@example.com",
                password_hash="non-login-hash",
                role="member",
                is_active=True,
            )
            a = User(
                name="A",
                email=f"ptest-a-{uuid4().hex[:8]}@example.com",
                password_hash="non-login-hash",
                role="admin",
                is_active=True,
            )
            db.add_all([m, a])
            db.commit()
            db.refresh(m)
            db.refresh(a)
            uids.extend([m.id, a.id])
            m_tok, _ = create_access_token(user_id=m.id, role="member", settings=settings)
            a_tok, _ = create_access_token(user_id=a.id, role="admin", settings=settings)

        app = create_app(settings_override=settings)
        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/v1/admin/providers/dataforseo_keywords/test",
                    headers={"Authorization": f"Bearer {m_tok}"},
                ).status_code
                == 403
            )
            ok = client.post(
                "/api/v1/admin/providers/dataforseo_keywords/test",
                headers={"Authorization": f"Bearer {a_tok}"},
            )
            assert ok.status_code == 200
            assert ok.json()["status"] == "missing_credentials"
            assert (
                client.post(
                    "/api/v1/admin/providers/nonexistent/test",
                    headers={"Authorization": f"Bearer {a_tok}"},
                ).status_code
                == 404
            )
    finally:
        with Session(engine) as db:
            if uids:
                db.execute(delete(User).where(User.id.in_(uids)))
                db.commit()


def test_postgis_st_intersects_and_st_dwithin_queries() -> None:
    from geoalchemy2.elements import WKTElement
    from app.models.location import Location
    from app.services.geo_query_service import (
        find_competitors_within_boundary,
        find_competitors_within_radius,
    )

    base = Settings()
    if not base.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")
    engine = get_engine(base)
    assert engine is not None

    with engine.connect() as conn:
        tx = conn.begin()
        try:
            with Session(bind=conn) as db:
                loc = Location(
                    name="__SpatialTestDistrict__",
                    normalized_name=f"__spatialtestdistrict__{uuid4().hex[:6]}",
                    location_type="district",
                    boundary_geometry=WKTElement(
                        "MULTIPOLYGON(((77.15 28.55, 77.30 28.55, 77.30 28.70, 77.15 28.70, 77.15 28.55)))",
                        srid=4326,
                    ),
                    data_source="test-rollback",
                )
                sq = SearchQuery(
                    keyword="spatial",
                    normalized_keyword="spatial",
                    business_type="b2c",
                    targeting_mode="radius",
                    latitude=28.6315,
                    longitude=77.2167,
                    radius_km=5,
                    language="en",
                )
                db.add_all([loc, sq])
                db.flush()

                inside = Competitor(
                    search_id=sq.id,
                    business_name="Inside Point",
                    source="test",
                    location_point=WKTElement("POINT(77.2167 28.6315)", srid=4326),
                )
                outside = Competitor(
                    search_id=sq.id,
                    business_name="Outside Point",
                    source="test",
                    location_point=WKTElement("POINT(77.50 28.90)", srid=4326),
                )
                db.add_all([inside, outside])
                db.flush()

                in_radius = find_competitors_within_radius(
                    db, search_id=sq.id, latitude=28.6315, longitude=77.2167, radius_km=5
                )
                assert [c.business_name for c in in_radius] == ["Inside Point"]

                in_boundary = find_competitors_within_boundary(
                    db, search_id=sq.id, location_id=loc.id
                )
                assert [c.business_name for c in in_boundary] == ["Inside Point"]
        finally:
            tx.rollback()
