"""Automated tests for Phase 4 Step 1: Search Module Backend Foundation.

Exercises real PostgreSQL/PostGIS persistence, validation, ownership isolation,
CSRF enforcement, pagination, and honest pending provider status. Every record
created during a test is removed in fixture teardown by explicit UUID list so
pre-existing database rows are never touched.
"""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import get_engine
from app.models.location import Location
from app.models.search_query import SearchQuery
from app.models.user import User
from main import create_app

TEST_JWT_SECRET = "search-test-jwt-secret-key-at-least-thirty-two-bytes-012345"


@pytest.fixture
def search_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        DATABASE_URL=Settings().DATABASE_URL,
        JWT_SECRET_KEY=TEST_JWT_SECRET,  # type: ignore[arg-type]
        COOKIE_SECURE=False,
        COOKIE_SAMESITE="lax",
    )


@pytest.fixture
def cleanup_ids() -> dict[str, list[UUID]]:
    return {"users": [], "searches": [], "locations": []}


@pytest.fixture
def search_client(
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
) -> TestClient:
    if not search_settings.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")

    app = create_app(settings_override=search_settings)
    with TestClient(app) as client:
        yield client

    engine = get_engine(search_settings)
    if engine is not None:
        with Session(engine) as db:
            if cleanup_ids["searches"]:
                db.execute(
                    delete(SearchQuery).where(
                        SearchQuery.id.in_(cleanup_ids["searches"])
                    )
                )
            if cleanup_ids["users"]:
                db.execute(
                    delete(SearchQuery).where(
                        SearchQuery.user_id.in_(cleanup_ids["users"])
                    )
                )
            if cleanup_ids["locations"]:
                db.execute(
                    delete(Location).where(Location.id.in_(cleanup_ids["locations"]))
                )
            if cleanup_ids["users"]:
                db.execute(delete(User).where(User.id.in_(cleanup_ids["users"])))
            db.commit()


def _create_user_and_bearer(
    settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
    *,
    role: str = "member",
) -> tuple[UUID, dict[str, str]]:
    engine = get_engine(settings)
    assert engine is not None
    with Session(engine) as db:
        user = User(
            name="Search Test User",
            email=f"search-{uuid4().hex[:10]}@example.com",
            password_hash="non-login-test-hash",
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        user_id = user.id

    cleanup_ids["users"].append(user_id)
    token, _ = create_access_token(user_id=user_id, role=role, settings=settings)
    return user_id, {"Authorization": f"Bearer {token}"}


def test_search_endpoints_require_authentication(search_client: TestClient) -> None:
    assert (
        search_client.post(
            "/api/v1/search",
            json={
                "keyword": "dental clinics",
                "targeting_mode": "radius",
                "latitude": 28.63,
                "longitude": 77.21,
                "radius_km": 10,
            },
        ).status_code
        == 401
    )
    assert search_client.get("/api/v1/search/history").status_code == 401
    assert search_client.get(f"/api/v1/search/{uuid4()}").status_code == 401


def test_cookie_authenticated_search_requires_csrf(
    search_client: TestClient,
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
) -> None:
    user_id, _ = _create_user_and_bearer(search_settings, cleanup_ids)
    token, _ = create_access_token(
        user_id=user_id, role="member", settings=search_settings
    )
    search_client.cookies.set(search_settings.ACCESS_COOKIE_NAME, token)
    search_client.cookies.set(search_settings.CSRF_COOKIE_NAME, "csrf-abc")

    no_csrf = search_client.post(
        "/api/v1/search",
        json={
            "keyword": "dental clinics",
            "targeting_mode": "radius",
            "latitude": 28.63,
            "longitude": 77.21,
            "radius_km": 10,
        },
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_TOKEN_INVALID"

    with_csrf = search_client.post(
        "/api/v1/search",
        headers={search_settings.CSRF_HEADER_NAME: "csrf-abc"},
        json={
            "keyword": "dental clinics",
            "targeting_mode": "radius",
            "latitude": 28.63,
            "longitude": 77.21,
            "radius_km": 10,
        },
    )
    assert with_csrf.status_code == 201
    cleanup_ids["searches"].append(UUID(with_csrf.json()["id"]))


def test_create_radius_search_persists_honest_pending_status(
    search_client: TestClient,
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
) -> None:
    user_id, headers = _create_user_and_bearer(search_settings, cleanup_ids)

    response = search_client.post(
        "/api/v1/search",
        headers=headers,
        json={
            "keyword": "  Dental   Clinics ",
            "category": "Healthcare",
            "business_type": "b2c",
            "targeting_mode": "radius",
            "latitude": 28.6315,
            "longitude": 77.2167,
            "radius_km": 10,
            "language": "en",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    search_id = UUID(body["id"])
    cleanup_ids["searches"].append(search_id)

    assert body["user_id"] == str(user_id)
    assert body["keyword"] == "Dental Clinics"
    assert body["normalized_keyword"] == "dental clinics"
    assert body["business_type"] == "b2c"
    assert body["targeting_mode"] == "radius"
    assert body["radius_km"] == 10
    assert body["status"] == "pending"
    assert body["provider_status"] == "unavailable"
    assert body["metrics_available"] is False
    assert body["competitors_count"] == 0
    assert "search_volume" not in body

    # Verify persisted directly in PostgreSQL
    engine = get_engine(search_settings)
    assert engine is not None
    with Session(engine) as db:
        row = db.get(SearchQuery, search_id)
        assert row is not None
        assert row.status == "pending"
        assert row.radius_km == 10
        assert row.user_id == user_id

    # Retrieve via GET /api/v1/search/{search_id}
    fetched = search_client.get(f"/api/v1/search/{search_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == str(search_id)


def test_create_administrative_search_without_circular_radius(
    search_client: TestClient,
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
) -> None:
    _, headers = _create_user_and_bearer(search_settings, cleanup_ids)
    district_name = f"Test District {uuid4().hex[:6]}"

    res = search_client.post(
        "/api/v1/search",
        headers=headers,
        json={
            "keyword": "industrial packaging",
            "business_type": "b2b",
            "targeting_mode": "administrative",
            "location_name": district_name,
            "location_type": "district",
            "language": "hi",
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    cleanup_ids["searches"].append(UUID(body["id"]))
    cleanup_ids["locations"].append(UUID(body["location_id"]))

    assert body["targeting_mode"] == "administrative"
    assert body["radius_km"] is None
    assert body["location"]["name"] == district_name
    assert body["location"]["location_type"] == "district"
    assert body["location"]["has_boundary_geometry"] is False
    assert body["location"]["data_source"] == "user_input_pending_gis"
    assert body["status"] == "pending"
    assert body["provider_status"] == "unavailable"


def test_administrative_search_reuses_existing_location_id(
    search_client: TestClient,
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
) -> None:
    _, headers = _create_user_and_bearer(search_settings, cleanup_ids)
    engine = get_engine(search_settings)
    assert engine is not None
    with Session(engine) as db:
        loc = Location(
            name=f"State {uuid4().hex[:6]}",
            normalized_name=f"state-{uuid4().hex[:6]}",
            location_type="state",
            data_source="test-fixture",
        )
        db.add(loc)
        db.commit()
        loc_id = loc.id
    cleanup_ids["locations"].append(loc_id)

    res = search_client.post(
        "/api/v1/search",
        headers=headers,
        json={
            "keyword": "solar installers",
            "business_type": "auto",
            "targeting_mode": "administrative",
            "location_id": str(loc_id),
        },
    )
    assert res.status_code == 201
    body = res.json()
    cleanup_ids["searches"].append(UUID(body["id"]))
    assert body["location_id"] == str(loc_id)
    assert body["radius_km"] is None

    missing = search_client.post(
        "/api/v1/search",
        headers=headers,
        json={
            "keyword": "solar installers",
            "targeting_mode": "administrative",
            "location_id": str(uuid4()),
        },
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "LOCATION_NOT_FOUND"


@pytest.mark.parametrize(
    "payload",
    [
        # Short keyword
        {"keyword": "a", "targeting_mode": "radius", "latitude": 28.6, "longitude": 77.2, "radius_km": 10},
        # Invalid business_type
        {"keyword": "cafes", "business_type": "b2g", "targeting_mode": "radius", "latitude": 28.6, "longitude": 77.2, "radius_km": 10},
        # Invalid targeting_mode
        {"keyword": "cafes", "targeting_mode": "polygon", "latitude": 28.6, "longitude": 77.2, "radius_km": 10},
        # Radius out of bounds (0 and 101)
        {"keyword": "cafes", "targeting_mode": "radius", "latitude": 28.6, "longitude": 77.2, "radius_km": 0},
        {"keyword": "cafes", "targeting_mode": "radius", "latitude": 28.6, "longitude": 77.2, "radius_km": 101},
        # Invalid coordinates
        {"keyword": "cafes", "targeting_mode": "radius", "latitude": 95.0, "longitude": 77.2, "radius_km": 10},
        {"keyword": "cafes", "targeting_mode": "radius", "latitude": 28.6, "longitude": -185.0, "radius_km": 10},
        # Radius mode missing coordinates or radius
        {"keyword": "cafes", "targeting_mode": "radius", "radius_km": 10},
        {"keyword": "cafes", "targeting_mode": "radius", "latitude": 28.6, "longitude": 77.2},
        # Administrative mode with circular radius rejected
        {"keyword": "cafes", "targeting_mode": "administrative", "location_name": "Jaipur", "location_type": "district", "radius_km": 20},
        # Administrative mode missing location info rejected
        {"keyword": "cafes", "targeting_mode": "administrative"},
    ],
)
def test_search_validation_rejects_invalid_inputs(
    search_client: TestClient,
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
    payload: dict[str, object],
) -> None:
    _, headers = _create_user_and_bearer(search_settings, cleanup_ids)
    res = search_client.post("/api/v1/search", headers=headers, json=payload)
    assert res.status_code == 422, f"Expected 422 for {payload}, got {res.status_code}: {res.text}"
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_radius_boundary_values_accepted(
    search_client: TestClient,
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
) -> None:
    _, headers = _create_user_and_bearer(search_settings, cleanup_ids)
    for km in (1, 100):
        res = search_client.post(
            "/api/v1/search",
            headers=headers,
            json={
                "keyword": f"boundary-{km}",
                "targeting_mode": "radius",
                "latitude": 28.63,
                "longitude": 77.21,
                "radius_km": km,
            },
        )
        assert res.status_code == 201
        cleanup_ids["searches"].append(UUID(res.json()["id"]))
        assert res.json()["radius_km"] == km


def test_ownership_isolation_and_history_pagination(
    search_client: TestClient,
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
) -> None:
    _, headers_a = _create_user_and_bearer(search_settings, cleanup_ids)
    _, headers_b = _create_user_and_bearer(search_settings, cleanup_ids)

    # Create 5 searches for User A and 1 for User B
    created_a: list[str] = []
    for i in range(5):
        res = search_client.post(
            "/api/v1/search",
            headers=headers_a,
            json={
                "keyword": f"query-a-{i}",
                "targeting_mode": "radius",
                "latitude": 28.63,
                "longitude": 77.21,
                "radius_km": 5 + i,
            },
        )
        assert res.status_code == 201
        sid = res.json()["id"]
        created_a.append(sid)
        cleanup_ids["searches"].append(UUID(sid))

    res_b = search_client.post(
        "/api/v1/search",
        headers=headers_b,
        json={
            "keyword": "query-b-only",
            "targeting_mode": "radius",
            "latitude": 19.07,
            "longitude": 72.87,
            "radius_km": 12,
        },
    )
    assert res_b.status_code == 201
    sid_b = res_b.json()["id"]
    cleanup_ids["searches"].append(UUID(sid_b))

    # User B cannot read User A's search (404 avoids leaking existence)
    cross = search_client.get(f"/api/v1/search/{created_a[0]}", headers=headers_b)
    assert cross.status_code == 404
    assert cross.json()["error"]["code"] == "SEARCH_NOT_FOUND"

    # Pagination for User A: page_size=2 -> 3 total pages (2, 2, 1)
    p1 = search_client.get("/api/v1/search/history?page=1&page_size=2", headers=headers_a)
    p2 = search_client.get("/api/v1/search/history?page=2&page_size=2", headers=headers_a)
    p3 = search_client.get("/api/v1/search/history?page=3&page_size=2", headers=headers_a)
    assert p1.status_code == 200 and p2.status_code == 200 and p3.status_code == 200

    b1, b2, b3 = p1.json(), p2.json(), p3.json()
    assert b1["total"] == 5 and b1["total_pages"] == 3
    assert len(b1["items"]) == 2 and len(b2["items"]) == 2 and len(b3["items"]) == 1
    assert b1["items"][0]["keyword"] == "query-a-4"  # newest first

    # User B only sees their own 1 search
    hb = search_client.get("/api/v1/search/history", headers=headers_b).json()
    assert hb["total"] == 1
    assert hb["items"][0]["id"] == sid_b

    # Invalid pagination bounds rejected
    assert (
        search_client.get("/api/v1/search/history?page=0", headers=headers_a).status_code
        == 422
    )
    assert (
        search_client.get(
            "/api/v1/search/history?page_size=101", headers=headers_a
        ).status_code
        == 422
    )


def test_overpass_falls_back_to_nominatim_when_mirrors_fail(monkeypatch) -> None:
    """When Overpass mirrors return HTTP 429, Nominatim bounded POI fallback succeeds honestly."""
    from unittest.mock import MagicMock
    from app.core.cache import provider_cache
    from app.providers.overpass_provider import OverpassBusinessDiscoveryProvider

    provider_cache.clear()
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        OVERPASS_API_URL="https://overpass-primary.invalid/api/interpreter",
        NOMINATIM_API_URL="https://nominatim.invalid",
        PROVIDER_TIMEOUT_SECONDS=5.0,
    )
    provider = OverpassBusinessDiscoveryProvider(settings)

    overpass_429 = MagicMock(status_code=429)
    nominatim_ok = MagicMock(
        status_code=200,
        json=lambda: [
            {
                "osm_type": "node",
                "osm_id": 123456,
                "name": "Jaipur Smile Clinic",
                "display_name": "Jaipur Smile Clinic, MI Road, Jaipur, Rajasthan, India",
                "lat": "26.9150",
                "lon": "75.7900",
                "category": "amenity",
                "type": "dentist",
                "address": {"road": "MI Road", "city": "Jaipur", "state": "Rajasthan"},
                "extratags": {"phone": "+91-141-2222222"},
            }
        ],
    )

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, data=None):
            return overpass_429

        def get(self, url, params=None):
            return nominatim_ok

    monkeypatch.setattr("app.providers.overpass_provider.httpx.Client", _FakeClient)
    monkeypatch.setattr("app.providers.overpass_provider.time.sleep", lambda _s: None)

    results = provider.discover_radius(
        f"dental-{uuid4().hex[:6]}",
        latitude=26.9124,
        longitude=75.7873,
        radius_km=5,
        limit=10,
    )
    assert len(results) == 1
    assert results[0].business_name == "Jaipur Smile Clinic"
    assert results[0].source == "osm_nominatim"
    assert results[0].source_record_id == "node/123456"
    assert results[0].phone == "+91-141-2222222"


def test_search_reports_keyword_provider_not_configured_and_admin_gis_gap(
    search_client: TestClient,
    search_settings: Settings,
    cleanup_ids: dict[str, list[UUID]],
) -> None:
    from unittest.mock import patch
    from app.providers.base import DiscoveredBusiness, ProviderHealth

    _, headers = _create_user_and_bearer(search_settings, cleanup_ids)

    # 1. Radius search succeeds independently even when keyword volume provider is unconfigured
    cr = search_client.post(
        "/api/v1/search",
        headers=headers,
        json={
            "keyword": "dental",
            "targeting_mode": "radius",
            "latitude": 26.9124,
            "longitude": 75.7873,
            "radius_km": 5,
            "language": "en",
        },
    )
    assert cr.status_code == 201
    sid = cr.json()["id"]
    cleanup_ids["searches"].append(UUID(sid))

    class _UnconfiguredKw:
        def health(self):
            return ProviderHealth(
                provider_id="dataforseo_keywords",
                category="keyword_data",
                configured=False,
                enabled=False,
                attribution="DataForSEO",
                pricing_model="paid",
                india_coverage="yes",
            )

        def fetch_metrics(self, *args, **kwargs):
            raise AssertionError("Must not call unconfigured keyword provider")

    class _OsmOk:
        def discover_radius(self, *args, **kwargs):
            return [
                DiscoveredBusiness(
                    business_name="Real OSM Clinic",
                    category="dentist",
                    address="MI Road, Jaipur",
                    city="Jaipur",
                    district=None,
                    state="Rajasthan",
                    latitude=26.913,
                    longitude=75.788,
                    phone=None,
                    email=None,
                    website_url=None,
                    source="osm_nominatim",
                    source_record_id=f"node/{uuid4().hex[:8]}",
                )
            ]

    class _Reg:
        keyword_provider = _UnconfiguredKw()
        discovery_provider = _OsmOk()
        website_analyzer = None

    with patch("app.services.search_service.get_provider_registry", return_value=_Reg()):
        rr = search_client.post(f"/api/v1/search/{sid}/run", headers=headers, json={})
    assert rr.status_code == 200
    body = rr.json()
    assert body["status"] == "completed"
    assert body["competitors_count"] == 1
    assert body["metrics_available"] is False
    assert body["keyword_provider_status"] == "not_configured"
    assert body["keyword_provider_message"] == "Keyword volume provider not configured"
    assert "Keyword volume provider not configured" in body["status_message"]

    # 2. Administrative search without polygon GIS reports boundary_gis_unavailable honestly
    adm = search_client.post(
        "/api/v1/search",
        headers=headers,
        json={
            "keyword": "dental",
            "targeting_mode": "administrative",
            "location_name": f"TestAdmin-{uuid4().hex[:6]}",
            "location_type": "district",
            "language": "en",
        },
    )
    assert adm.status_code == 201
    adm_id = adm.json()["id"]
    cleanup_ids["searches"].append(UUID(adm_id))
    cleanup_ids["locations"].append(UUID(adm.json()["location_id"]))

    with patch("app.services.search_service.get_provider_registry", return_value=_Reg()):
        adm_run = search_client.post(f"/api/v1/search/{adm_id}/run", headers=headers, json={})
    assert adm_run.status_code == 200
    adm_body = adm_run.json()
    assert adm_body["progress_stage"] == "boundary_gis_unavailable"
    assert adm_body["competitors_count"] == 0
    assert adm_body["keyword_provider_message"] == "Keyword volume provider not configured"
    assert "Administrative boundary polygon" in adm_body["discovery_provider_message"]

    # 3. Failed discovery surfaces honest diagnostic error
    cr_fail = search_client.post(
        "/api/v1/search",
        headers=headers,
        json={
            "keyword": "dental",
            "targeting_mode": "radius",
            "latitude": 26.9124,
            "longitude": 75.7873,
            "radius_km": 5,
        },
    )
    fail_id = cr_fail.json()["id"]
    cleanup_ids["searches"].append(UUID(fail_id))

    class _FailOsm:
        def discover_radius(self, *args, **kwargs):
            raise RuntimeError("OSM business discovery unavailable (overpass_http_429).")

    class _FailReg:
        keyword_provider = _UnconfiguredKw()
        discovery_provider = _FailOsm()
        website_analyzer = None

    with patch("app.services.search_service.get_provider_registry", return_value=_FailReg()):
        fail_run = search_client.post(f"/api/v1/search/{fail_id}/run", headers=headers, json={})
    assert fail_run.status_code == 200
    fb = fail_run.json()
    assert fb["status"] == "failed"
    assert fb["progress_stage"].startswith("discovery_failed:")
    assert "overpass" in (fb["discovery_provider_message"] or "").lower()
    assert fb["keyword_provider_message"] == "Keyword volume provider not configured"

