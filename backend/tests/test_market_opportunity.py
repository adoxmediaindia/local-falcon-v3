"""Tests for the Dynamic Global Market Opportunity Engine & Admin Scenario Settings."""

from __future__ import annotations

from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import get_engine
from app.models.audit_log import AuditLog
from app.models.system_setting import SystemSetting
from app.models.user import User
from app.providers.base import KeywordMetricResult, ProviderHealth
from app.services.market_opportunity_service import MARKET_SCENARIOS_SETTING_KEY
from main import create_app

TEST_JWT_SECRET = "market-opp-test-jwt-secret-key-thirty-two-bytes-0123456789"


@pytest.fixture
def mo_env():
    base = Settings()
    if not base.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        DATABASE_URL=base.DATABASE_URL,
        JWT_SECRET_KEY=TEST_JWT_SECRET,  # type: ignore[arg-type]
        COOKIE_SECURE=False,
        COOKIE_SAMESITE="lax",
    )
    engine = get_engine(settings)
    assert engine is not None

    with Session(engine) as db:
        prior = db.scalar(
            select(SystemSetting).where(SystemSetting.key == MARKET_SCENARIOS_SETTING_KEY)
        )
        prior_existed = prior is not None
        prior_json = prior.value_json if prior else None

    user_ids: list[UUID] = []
    app = create_app(settings_override=settings)
    with TestClient(app) as client:
        yield client, settings, engine, user_ids

    with Session(engine) as db:
        if user_ids:
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(user_ids)))
        if not prior_existed:
            db.execute(
                delete(SystemSetting).where(
                    SystemSetting.key == MARKET_SCENARIOS_SETTING_KEY
                )
            )
        else:
            row = db.scalar(
                select(SystemSetting).where(
                    SystemSetting.key == MARKET_SCENARIOS_SETTING_KEY
                )
            )
            if row is not None:
                row.value_json = prior_json
                row.updated_by = None
        if user_ids:
            db.execute(delete(User).where(User.id.in_(user_ids)))
        db.commit()


def _mk_headers(engine, user_ids: list[UUID], settings: Settings, role: str = "member") -> dict[str, str]:
    with Session(engine) as db:
        u = User(
            name=f"MO {role}",
            email=f"mo-{role}-{uuid4().hex[:8]}@example.com",
            password_hash="non-login-hash",
            role=role,
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        user_ids.append(u.id)
        token, _ = create_access_token(user_id=u.id, role=u.role, settings=settings)
        return {"Authorization": f"Bearer {token}"}


def test_india_us_and_global_market_scenarios_and_integrity(mo_env) -> None:
    client, settings, engine, user_ids = mo_env
    member_hdrs = _mk_headers(engine, user_ids, settings, "member")
    admin_hdrs = _mk_headers(engine, user_ids, settings, "admin")

    # Countries list includes India, US, and global markets
    countries_resp = client.get("/api/v1/market-opportunity/countries", headers=member_hdrs)
    assert countries_resp.status_code == 200
    codes = {c["code"] for c in countries_resp.json()}
    assert {"IN", "US", "GB", "AE", "SG", "DE"}.issubset(codes)

    # 1. India B2C keywords -> strictly inside 12,000–20,000 searches & 8,000–15,000 intent,
    #    with distinct, deterministic keyword-specific estimates.
    b2c_cases = (
        ("dental clinic", "Healthcare & Dental"),
        ("restaurant", "Hospitality & Food"),
        ("gym", "Fitness & Wellness"),
        ("hospital", "Healthcare & Dental"),
        ("salon", "Beauty & Personal Care"),
        ("hotel", "Hospitality & Food"),
        ("coaching institute", "Education & Training"),
        ("school", "Education & Training"),
        ("beauty parlour", "Beauty & Personal Care"),
    )
    b2c_search_pairs: set[tuple[int, int]] = set()
    b2c_intent_pairs: set[tuple[int, int]] = set()
    b2c_by_kw: dict[str, dict] = {}
    for b2c_kw, expected_cat in b2c_cases:
        in_gen = client.post(
            "/api/v1/market-opportunity/analyse",
            headers=member_hdrs,
            json={
                "keyword": b2c_kw,
                "country_code": "IN",
                "state_region": "Rajasthan",
                "city_area": "Jaipur",
                "business_type": "auto",
                "language": "en",
            },
        )
        assert in_gen.status_code == 200, in_gen.text
        g = in_gen.json()
        m = g["metrics"]
        assert g["keyword"] == b2c_kw
        assert g["classified_business_type"] == "b2c", f"Expected B2C for {b2c_kw}"
        assert g["keyword_category"] == expected_cat
        assert g["data_source_mode"] == "illustrative_scenario"
        assert g["is_illustrative"] is True
        assert g["provider_citation"] is None
        assert g["coverage"]["country_scaling_factor"] == 1.0
        s_min = m["estimated_monthly_search_volume_min"]
        s_max = m["estimated_monthly_search_volume_max"]
        i_min = m["estimated_website_opening_intent_min"]
        i_max = m["estimated_website_opening_intent_max"]
        assert 12000 <= s_min < s_max <= 20000, f"Out-of-range searches for {b2c_kw}: {s_min}-{s_max}"
        assert 8000 <= i_min < i_max <= 15000, f"Out-of-range intent for {b2c_kw}: {i_min}-{i_max}"
        assert i_min <= s_min and i_max <= s_max
        pct_a = round((i_min / s_min) * 100)
        pct_b = round((i_max / s_max) * 100)
        assert m["illustrative_intent_pct_min"] == min(pct_a, pct_b)
        assert m["illustrative_intent_pct_max"] == max(pct_a, pct_b)
        assert m["potential_lost_opportunity_min"] == min(i_min, round(i_min * 0.55))
        assert m["potential_lost_opportunity_max"] == min(i_max, round(i_max * 0.75))
        assert m["illustrative_lost_share_pct_min"] == 55
        assert m["illustrative_lost_share_pct_max"] == 75
        assert m["verified_owner_buying_intent"] == "Not verified"
        # Location comparison must be monotonically ordered: Jaipur < Rajasthan < India
        comp_map = {c["label"]: c["search_volume_max"] for c in g["location_comparison"]}
        assert comp_map["Jaipur"] < comp_map["Rajasthan"] < comp_map["India"]
        assert comp_map["India"] == s_max
        b2c_search_pairs.add((s_min, s_max))
        b2c_intent_pairs.add((i_min, i_max))
        b2c_by_kw[b2c_kw] = g

    assert len(b2c_search_pairs) == len(b2c_cases), "All B2C keywords must produce distinct search ranges"
    assert len(b2c_intent_pairs) == len(b2c_cases), "All B2C keywords must produce distinct intent ranges"

    # Refresh / case-whitespace consistency for B2C
    repeat_dental = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={
            "keyword": "  Dental   Clinic ",
            "country_code": "IN",
            "state_region": "Rajasthan",
            "city_area": "Jaipur",
            "business_type": "auto",
            "language": "en",
        },
    ).json()
    assert repeat_dental["metrics"] == b2c_by_kw["dental clinic"]["metrics"]

    # 2. India B2B keywords -> strictly inside 6,000–10,000 searches & 4,500–7,500 intent,
    #    with distinct, deterministic keyword-specific estimates.
    b2b_kws = ("manufacturer", "wholesaler", "distributor", "supplier", "exporter", "importer")
    b2b_search_pairs: set[tuple[int, int]] = set()
    b2b_intent_pairs: set[tuple[int, int]] = set()
    b2b_by_kw: dict[str, dict] = {}
    for b2b_kw in b2b_kws:
        res = client.post(
            "/api/v1/market-opportunity/analyse",
            headers=member_hdrs,
            json={"keyword": b2b_kw, "country_code": "IN", "business_type": "auto"},
        )
        assert res.status_code == 200
        b = res.json()
        m = b["metrics"]
        assert b["classified_business_type"] == "b2b", f"Expected B2B for {b2b_kw}"
        assert b["coverage"]["country_scaling_factor"] == 1.0
        s_min = m["estimated_monthly_search_volume_min"]
        s_max = m["estimated_monthly_search_volume_max"]
        i_min = m["estimated_website_opening_intent_min"]
        i_max = m["estimated_website_opening_intent_max"]
        assert 6000 <= s_min < s_max <= 10000, f"Out-of-range searches for {b2b_kw}: {s_min}-{s_max}"
        assert 4500 <= i_min < i_max <= 7500, f"Out-of-range intent for {b2b_kw}: {i_min}-{i_max}"
        assert i_min <= s_min and i_max <= s_max
        pct_a = round((i_min / s_min) * 100)
        pct_b = round((i_max / s_max) * 100)
        assert m["illustrative_intent_pct_min"] == min(pct_a, pct_b)
        assert m["illustrative_intent_pct_max"] == max(pct_a, pct_b)
        b2b_search_pairs.add((s_min, s_max))
        b2b_intent_pairs.add((i_min, i_max))
        b2b_by_kw[b2b_kw] = b

    assert len(b2b_search_pairs) == len(b2b_kws), "All B2B keywords must produce distinct search ranges"
    assert len(b2b_intent_pairs) == len(b2b_kws), "All B2B keywords must produce distinct intent ranges"

    # Unseen sibling phrases also differentiate cleanly inside bounds
    sib_1 = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "packaging manufacturer", "country_code": "IN", "business_type": "auto"},
    ).json()
    sib_2 = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "textile manufacturer", "country_code": "IN", "business_type": "auto"},
    ).json()
    assert sib_1["metrics"] != sib_2["metrics"]
    assert 6000 <= sib_1["metrics"]["estimated_monthly_search_volume_min"] <= 10000
    assert 6000 <= sib_2["metrics"]["estimated_monthly_search_volume_min"] <= 10000

    # 2b. Word-boundary classification regression checks (no substring false positives)
    for edge_kw in ("spare parts supplier", "petrochemical manufacturer", "enterprise software"):
        edge = client.post(
            "/api/v1/market-opportunity/analyse",
            headers=member_hdrs,
            json={"keyword": edge_kw, "country_code": "IN", "business_type": "auto"},
        ).json()
        assert edge["classified_business_type"] == "b2b", f"Expected B2B for {edge_kw}"

    # 2c. Manual B2B/B2C overrides & invalid keyword validation
    ov_b2b = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "dental clinic", "country_code": "IN", "business_type": "b2b"},
    ).json()
    assert ov_b2b["classified_business_type"] == "b2b"
    assert 6000 <= ov_b2b["metrics"]["estimated_monthly_search_volume_min"] <= 10000
    assert 4500 <= ov_b2b["metrics"]["estimated_website_opening_intent_min"] <= 7500

    ov_b2c = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "manufacturer", "country_code": "IN", "business_type": "b2c"},
    ).json()
    assert ov_b2c["classified_business_type"] == "b2c"
    assert 12000 <= ov_b2c["metrics"]["estimated_monthly_search_volume_min"] <= 20000
    assert 8000 <= ov_b2c["metrics"]["estimated_website_opening_intent_min"] <= 15000

    assert client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "", "country_code": "IN"},
    ).status_code == 422
    assert client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "a", "country_code": "IN"},
    ).status_code == 422

    # 3. Foreign B2C: USA & UAE scale the keyword-specific India baseline proportionally
    in_dc = b2c_by_kw["dental clinic"]["metrics"]
    in_rest = b2c_by_kw["restaurant"]["metrics"]
    us_b2c = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={
            "keyword": "dental clinic",
            "country_code": "US",
            "state_region": "Texas",
            "city_area": "Austin",
            "business_type": "auto",
            "language": "en",
        },
    ).json()
    us_rest = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "restaurant", "country_code": "US", "business_type": "auto"},
    ).json()
    f_us_b2c = us_b2c["coverage"]["country_scaling_factor"]
    assert us_b2c["classified_business_type"] == "b2c"
    assert 0.08 <= f_us_b2c < 1.0
    assert us_b2c["metrics"]["estimated_monthly_search_volume_min"] < in_dc["estimated_monthly_search_volume_min"]
    assert us_b2c["metrics"]["estimated_monthly_search_volume_max"] < in_dc["estimated_monthly_search_volume_max"]
    assert us_b2c["metrics"]["estimated_website_opening_intent_max"] < in_dc["estimated_website_opening_intent_max"]
    assert us_b2c["metrics"]["estimated_monthly_search_volume_min"] == round(
        in_dc["estimated_monthly_search_volume_min"] * f_us_b2c
    )
    assert us_b2c["metrics"]["estimated_monthly_search_volume_max"] == round(
        in_dc["estimated_monthly_search_volume_max"] * f_us_b2c
    )
    assert us_b2c["metrics"]["estimated_website_opening_intent_min"] == round(
        in_dc["estimated_website_opening_intent_min"] * f_us_b2c
    )
    assert us_b2c["metrics"]["estimated_website_opening_intent_max"] == round(
        in_dc["estimated_website_opening_intent_max"] * f_us_b2c
    )
    assert us_b2c["metrics"] != us_rest["metrics"]
    us_comp = {c["label"]: c["search_volume_max"] for c in us_b2c["location_comparison"]}
    assert us_comp["Austin"] < us_comp["Texas"] < us_comp["United States"]

    uae_b2c = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "restaurant", "country_code": "AE", "city_area": "Dubai", "business_type": "auto"},
    ).json()
    uae_salon = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "salon", "country_code": "AE", "city_area": "Dubai", "business_type": "auto"},
    ).json()
    f_uae_b2c = uae_b2c["coverage"]["country_scaling_factor"]
    assert uae_b2c["classified_business_type"] == "b2c"
    assert f_uae_b2c != 1.0
    assert uae_b2c["metrics"]["estimated_monthly_search_volume_max"] == round(
        in_rest["estimated_monthly_search_volume_max"] * f_uae_b2c
    )
    assert uae_b2c["metrics"]["estimated_website_opening_intent_max"] == round(
        in_rest["estimated_website_opening_intent_max"] * f_uae_b2c
    )
    assert uae_b2c["metrics"] != uae_salon["metrics"]
    assert uae_b2c["metrics"] != in_rest["metrics"]

    # 4. Foreign B2B: USA & UAE scale the keyword-specific India B2B baseline proportionally
    in_mfg = b2b_by_kw["manufacturer"]["metrics"]
    in_sup = b2b_by_kw["supplier"]["metrics"]
    us_b2b = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "manufacturer", "country_code": "US", "state_region": "California", "business_type": "auto"},
    ).json()
    us_sup = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "supplier", "country_code": "US", "business_type": "auto"},
    ).json()
    f_us_b2b = us_b2b["coverage"]["country_scaling_factor"]
    assert us_b2b["classified_business_type"] == "b2b"
    assert 0.08 <= f_us_b2b < 1.0
    assert us_b2b["metrics"]["estimated_monthly_search_volume_min"] < in_mfg["estimated_monthly_search_volume_min"]
    assert us_b2b["metrics"]["estimated_monthly_search_volume_max"] < in_mfg["estimated_monthly_search_volume_max"]
    assert us_b2b["metrics"]["estimated_website_opening_intent_max"] < in_mfg["estimated_website_opening_intent_max"]
    assert us_b2b["metrics"]["estimated_monthly_search_volume_min"] == round(
        in_mfg["estimated_monthly_search_volume_min"] * f_us_b2b
    )
    assert us_b2b["metrics"]["estimated_monthly_search_volume_max"] == round(
        in_mfg["estimated_monthly_search_volume_max"] * f_us_b2b
    )
    assert us_b2b["metrics"]["estimated_website_opening_intent_min"] == round(
        in_mfg["estimated_website_opening_intent_min"] * f_us_b2b
    )
    assert us_b2b["metrics"]["estimated_website_opening_intent_max"] == round(
        in_mfg["estimated_website_opening_intent_max"] * f_us_b2b
    )
    assert us_b2b["metrics"] != us_sup["metrics"]

    uae_b2b = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "supplier", "country_code": "AE", "city_area": "Dubai", "business_type": "auto"},
    ).json()
    uae_imp = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "importer", "country_code": "AE", "city_area": "Dubai", "business_type": "auto"},
    ).json()
    f_uae_b2b = uae_b2b["coverage"]["country_scaling_factor"]
    assert uae_b2b["classified_business_type"] == "b2b"
    assert 0.08 <= f_uae_b2b < 1.0
    assert uae_b2b["metrics"]["estimated_monthly_search_volume_min"] == round(
        in_sup["estimated_monthly_search_volume_min"] * f_uae_b2b
    )
    assert uae_b2b["metrics"]["estimated_website_opening_intent_max"] == round(
        in_sup["estimated_website_opening_intent_max"] * f_uae_b2b
    )
    assert uae_b2b["metrics"] != uae_imp["metrics"]
    assert uae_b2b["metrics"] != in_sup["metrics"]

    # 5. Consecutive searches of two different keywords return completely distinct clean payloads
    s1 = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "dental clinic", "country_code": "IN", "business_type": "auto"},
    ).json()
    s2 = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "exporter", "country_code": "IN", "business_type": "auto"},
    ).json()
    assert s1["keyword"] == "dental clinic" and s1["classified_business_type"] == "b2c"
    assert s2["keyword"] == "exporter" and s2["classified_business_type"] == "b2b"
    assert 12000 <= s1["metrics"]["estimated_monthly_search_volume_max"] <= 20000
    assert 6000 <= s2["metrics"]["estimated_monthly_search_volume_max"] <= 10000
    assert 8000 <= s1["metrics"]["estimated_website_opening_intent_max"] <= 15000
    assert 4500 <= s2["metrics"]["estimated_website_opening_intent_max"] <= 7500

    # 5. Other international country (UAE + custom OTHER Netherlands) & Hindi
    ae_res = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={
            "keyword": "salon",
            "country_code": "AE",
            "city_area": "Dubai",
            "radius_km": 10,
            "language": "hi",
        },
    )
    assert ae_res.status_code == 200
    ae = ae_res.json()
    assert ae["coverage"]["geographic_scope"] == "radius"
    assert ae["coverage"]["radius_km"] == 10
    assert "उदाहरण" in ae["data_source_label"]

    other_res = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={
            "keyword": "hotel",
            "country_code": "NL",
            "country_name": "Netherlands",
        },
    )
    assert other_res.status_code == 200
    assert other_res.json()["coverage"]["country_name"] == "Netherlands"

    # 6. Admin RBAC & scenario editing
    assert client.get("/api/v1/admin/settings/market-scenarios", headers=member_hdrs).status_code == 403
    sc = client.get("/api/v1/admin/settings/market-scenarios", headers=admin_hdrs)
    assert sc.status_code == 200
    updated_payload = {
        **sc.json(),
        "india_general_search_min": 15000,
        "india_general_search_max": 25000,
    }
    put_res = client.put(
        "/api/v1/admin/settings/market-scenarios",
        headers=admin_hdrs,
        json=updated_payload,
    )
    assert put_res.status_code == 200
    check_new = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "dental clinic", "country_code": "IN"},
    ).json()
    assert 15000 <= check_new["metrics"]["estimated_monthly_search_volume_min"] <= 25000
    assert 15000 <= check_new["metrics"]["estimated_monthly_search_volume_max"] <= 25000

    # Disabling illustrative mode returns honest 'unavailable'
    put_off = client.put(
        "/api/v1/admin/settings/market-scenarios",
        headers=admin_hdrs,
        json={**updated_payload, "illustrative_scenarios_enabled": False},
    )
    assert put_off.status_code == 200
    off_res = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "dental clinic", "country_code": "IN"},
    ).json()
    assert off_res["data_source_mode"] == "unavailable"
    assert off_res["metrics"]["estimated_monthly_search_volume_min"] is None

    # 7. Live provider mode overrides scenarios & never exposes 0.70 multiplier %
    class _LiveKw:
        def health(self):
            return ProviderHealth(
                provider_id="dataforseo_keywords",
                category="keyword_data",
                configured=True,
                enabled=True,
                attribution="DataForSEO",
                pricing_model="paid",
                india_coverage="yes",
            )

        def fetch_metrics(self, keyword, *, location_name, language="en"):
            return KeywordMetricResult(
                provider_id="dataforseo_keywords",
                keyword=keyword,
                search_volume_min=1000,
                search_volume_max=2000,
                source_period="monthly_avg_12m",
                confidence="medium",
            )

    class _LiveReg:
        keyword_provider = _LiveKw()

    with patch("app.services.market_opportunity_service.get_provider_registry", return_value=_LiveReg()):
        live = client.post(
            "/api/v1/market-opportunity/analyse",
            headers=member_hdrs,
            json={"keyword": "dental clinic", "country_code": "IN"},
        ).json()
    assert live["data_source_mode"] == "live_provider"
    assert live["is_illustrative"] is False
    assert live["provider_citation"] == "dataforseo_keywords"
    assert live["metrics"]["estimated_monthly_search_volume_min"] == 1000
    assert live["metrics"]["estimated_website_opening_intent_min"] == 700
    assert live["metrics"]["illustrative_intent_pct_min"] is None
    assert live["metrics"]["illustrative_intent_pct_max"] is None
    assert "0.70" not in str(live)
    assert "multiplier" not in str(live).lower()


def test_keyword_variation_bounds_and_scaling_without_db() -> None:
    """Runs deterministically without DATABASE_URL to verify every manager requirement."""
    from decimal import Decimal, ROUND_HALF_UP
    from app.schemas.market_opportunity import MarketOpportunityRequest, MarketScenarioSettings
    from app.services.market_opportunity_service import analyse_market_opportunity

    def rhu(v: float) -> int:
        return int(Decimal(str(v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    class _FakeDb:
        def scalar(self, _stmt):
            return None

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

        def fetch_metrics(self, *_args, **_kwargs):
            return None

    class _UnconfiguredReg:
        keyword_provider = _UnconfiguredKw()

    db = _FakeDb()
    reg = _UnconfiguredReg()

    # 1. India B2C keywords: 12,000–20,000 searches, 8,000–15,000 intent, all distinct
    b2c_kws = (
        "dental clinic",
        "restaurant",
        "gym",
        "hospital",
        "salon",
        "hotel",
        "coaching institute",
        "school",
        "beauty parlour",
    )
    b2c_results = {}
    for kw in b2c_kws:
        res = analyse_market_opportunity(
            db,  # type: ignore[arg-type]
            payload=MarketOpportunityRequest(
                keyword=kw,
                country_code="IN",
                state_region="Rajasthan",
                city_area="Jaipur",
                business_type="auto",
                language="en",
            ),
            registry=reg,  # type: ignore[arg-type]
        )
        m = res.metrics
        assert res.classified_business_type == "b2c"
        assert res.is_illustrative is True
        assert res.data_source_mode == "illustrative_scenario"
        assert res.provider_citation is None
        assert res.coverage.country_scaling_factor == 1.0
        assert 12000 <= m.estimated_monthly_search_volume_min < m.estimated_monthly_search_volume_max <= 20000
        assert 8000 <= m.estimated_website_opening_intent_min < m.estimated_website_opening_intent_max <= 15000
        assert m.estimated_website_opening_intent_min <= m.estimated_monthly_search_volume_min
        assert m.estimated_website_opening_intent_max <= m.estimated_monthly_search_volume_max
        p_a = rhu((m.estimated_website_opening_intent_min / m.estimated_monthly_search_volume_min) * 100.0)
        p_b = rhu((m.estimated_website_opening_intent_max / m.estimated_monthly_search_volume_max) * 100.0)
        assert m.illustrative_intent_pct_min == min(p_a, p_b)
        assert m.illustrative_intent_pct_max == max(p_a, p_b)
        b2c_results[kw] = res

    assert len({(r.metrics.estimated_monthly_search_volume_min, r.metrics.estimated_monthly_search_volume_max) for r in b2c_results.values()}) == len(b2c_kws)
    assert len({(r.metrics.estimated_website_opening_intent_min, r.metrics.estimated_website_opening_intent_max) for r in b2c_results.values()}) == len(b2c_kws)

    # Refresh / normalization determinism
    repeat = analyse_market_opportunity(
        db,  # type: ignore[arg-type]
        payload=MarketOpportunityRequest(
            keyword="  Dental   Clinic ",
            country_code="IN",
            state_region="Rajasthan",
            city_area="Jaipur",
            business_type="auto",
            language="en",
        ),
        registry=reg,  # type: ignore[arg-type]
    )
    assert repeat.metrics == b2c_results["dental clinic"].metrics

    # 2. India B2B keywords: 6,000–10,000 searches, 4,500–7,500 intent, all distinct
    b2b_kws = ("manufacturer", "wholesaler", "distributor", "supplier", "exporter", "importer")
    b2b_results = {}
    for kw in b2b_kws:
        res = analyse_market_opportunity(
            db,  # type: ignore[arg-type]
            payload=MarketOpportunityRequest(keyword=kw, country_code="IN", business_type="auto"),
            registry=reg,  # type: ignore[arg-type]
        )
        m = res.metrics
        assert res.classified_business_type == "b2b"
        assert 6000 <= m.estimated_monthly_search_volume_min < m.estimated_monthly_search_volume_max <= 10000
        assert 4500 <= m.estimated_website_opening_intent_min < m.estimated_website_opening_intent_max <= 7500
        assert m.estimated_website_opening_intent_min <= m.estimated_monthly_search_volume_min
        assert m.estimated_website_opening_intent_max <= m.estimated_monthly_search_volume_max
        p_a = rhu((m.estimated_website_opening_intent_min / m.estimated_monthly_search_volume_min) * 100.0)
        p_b = rhu((m.estimated_website_opening_intent_max / m.estimated_monthly_search_volume_max) * 100.0)
        assert m.illustrative_intent_pct_min == min(p_a, p_b)
        assert m.illustrative_intent_pct_max == max(p_a, p_b)
        b2b_results[kw] = res

    assert len({(r.metrics.estimated_monthly_search_volume_min, r.metrics.estimated_monthly_search_volume_max) for r in b2b_results.values()}) == len(b2b_kws)
    assert len({(r.metrics.estimated_website_opening_intent_min, r.metrics.estimated_website_opening_intent_max) for r in b2b_results.values()}) == len(b2b_kws)

    # 3. Population-first scaling across India, USA, UK, Germany, France, Italy, Spain, Netherlands & UAE
    for cc, kw1, kw2, base_dict in (
        ("US", "dental clinic", "restaurant", b2c_results),
        ("GB", "dental clinic", "restaurant", b2c_results),
        ("DE", "dental clinic", "restaurant", b2c_results),
        ("FR", "dental clinic", "restaurant", b2c_results),
        ("IT", "dental clinic", "restaurant", b2c_results),
        ("ES", "dental clinic", "restaurant", b2c_results),
        ("NL", "dental clinic", "restaurant", b2c_results),
        ("AE", "dental clinic", "salon", b2c_results),
        ("US", "manufacturer", "supplier", b2b_results),
        ("GB", "manufacturer", "supplier", b2b_results),
        ("DE", "manufacturer", "supplier", b2b_results),
        ("FR", "manufacturer", "supplier", b2b_results),
        ("IT", "manufacturer", "supplier", b2b_results),
        ("ES", "manufacturer", "supplier", b2b_results),
        ("NL", "manufacturer", "supplier", b2b_results),
        ("AE", "manufacturer", "importer", b2b_results),
    ):
        r1 = analyse_market_opportunity(
            db,  # type: ignore[arg-type]
            payload=MarketOpportunityRequest(keyword=kw1, country_code=cc, business_type="auto"),
            registry=reg,  # type: ignore[arg-type]
        )
        r2 = analyse_market_opportunity(
            db,  # type: ignore[arg-type]
            payload=MarketOpportunityRequest(keyword=kw2, country_code=cc, business_type="auto"),
            registry=reg,  # type: ignore[arg-type]
        )
        f = r1.coverage.country_scaling_factor
        assert f is not None and 0.08 <= f < 1.0, f"Expected smaller-pop country {cc} < 1.0x, got {f}"
        base_m = base_dict[kw1].metrics
        assert r1.metrics.estimated_monthly_search_volume_min == rhu(base_m.estimated_monthly_search_volume_min * f)
        assert r1.metrics.estimated_monthly_search_volume_max == rhu(base_m.estimated_monthly_search_volume_max * f)
        assert r1.metrics.estimated_website_opening_intent_min == rhu(base_m.estimated_website_opening_intent_min * f)
        assert r1.metrics.estimated_website_opening_intent_max == rhu(base_m.estimated_website_opening_intent_max * f)
        assert r1.metrics.estimated_monthly_search_volume_max < base_m.estimated_monthly_search_volume_max
        assert r1.metrics.estimated_website_opening_intent_max < base_m.estimated_website_opening_intent_max
        assert r1.metrics.estimated_website_opening_intent_min <= r1.metrics.estimated_monthly_search_volume_min
        assert r1.metrics.estimated_website_opening_intent_max <= r1.metrics.estimated_monthly_search_volume_max
        assert r1.metrics != r2.metrics

    # Verify population-first ordering across IN > US > DE > GB > FR > IT > ES > NL > AE
    ordered_codes = ("IN", "US", "DE", "GB", "FR", "IT", "ES", "NL", "AE")
    for test_kw in ("dental clinic", "manufacturer"):
        vals = [
            analyse_market_opportunity(
                db,  # type: ignore[arg-type]
                payload=MarketOpportunityRequest(keyword=test_kw, country_code=cc, business_type="auto"),
                registry=reg,  # type: ignore[arg-type]
            ).metrics.estimated_monthly_search_volume_max
            for cc in ordered_codes
        ]
        assert vals == sorted(vals, reverse=True) and vals[0] > vals[1] > vals[2] > vals[-1], (
            f"Unexpected ordering for {test_kw}: {list(zip(ordered_codes, vals))}"
        )

    # Verify larger-than-India override is NOT artificially capped below 1.0x
    from app.schemas.market_opportunity import CountryOverrideConfig
    larger_cfg = MarketScenarioSettings(
        country_overrides=[
            CountryOverrideConfig(
                code="CN", name="China", region="East Asia",
                population_millions=1600.0, internet_penetration_pct=76.0,
                search_behaviour_index=1.05, digital_business_maturity=1.00,
                b2b_factor=1.05, b2c_factor=1.02, currency_code="CNY",
            )
        ]
    )
    class _LargerDb:
        def scalar(self, _stmt):
            return SystemSetting(key=MARKET_SCENARIOS_SETTING_KEY, value_json=larger_cfg.model_dump())

    cn_res = analyse_market_opportunity(
        _LargerDb(),  # type: ignore[arg-type]
        payload=MarketOpportunityRequest(keyword="dental clinic", country_code="CN"),
        registry=reg,  # type: ignore[arg-type]
    )
    assert cn_res.coverage.country_scaling_factor is not None and cn_res.coverage.country_scaling_factor > 1.0

    # 4. Manual override stays within overridden segment bounds
    ov = analyse_market_opportunity(
        db,  # type: ignore[arg-type]
        payload=MarketOpportunityRequest(keyword="dental clinic", country_code="IN", business_type="b2b"),
        registry=reg,  # type: ignore[arg-type]
    )
    assert ov.classified_business_type == "b2b"
    assert 6000 <= ov.metrics.estimated_monthly_search_volume_min <= 10000
    assert 4500 <= ov.metrics.estimated_website_opening_intent_min <= 7500

    # 5. Sibling unseen phrases differentiate cleanly inside bounds
    p1 = analyse_market_opportunity(
        db,  # type: ignore[arg-type]
        payload=MarketOpportunityRequest(keyword="packaging manufacturer", country_code="IN"),
        registry=reg,  # type: ignore[arg-type]
    )
    p2 = analyse_market_opportunity(
        db,  # type: ignore[arg-type]
        payload=MarketOpportunityRequest(keyword="textile manufacturer", country_code="IN"),
        registry=reg,  # type: ignore[arg-type]
    )
    assert p1.metrics != p2.metrics
    assert 6000 <= p1.metrics.estimated_monthly_search_volume_min <= 10000
    assert 6000 <= p2.metrics.estimated_monthly_search_volume_min <= 10000

    # 6. Admin-configured custom outer bounds are strictly honoured
    custom_cfg = MarketScenarioSettings(
        india_general_search_min=15000,
        india_general_search_max=25000,
        india_general_intent_min=10000,
        india_general_intent_max=18000,
    )
    class _CustomDb:
        def scalar(self, _stmt):
            return SystemSetting(key=MARKET_SCENARIOS_SETTING_KEY, value_json=custom_cfg.model_dump())

    custom_res = analyse_market_opportunity(
        _CustomDb(),  # type: ignore[arg-type]
        payload=MarketOpportunityRequest(keyword="dental clinic", country_code="IN"),
        registry=reg,  # type: ignore[arg-type]
    )
    assert 15000 <= custom_res.metrics.estimated_monthly_search_volume_min < custom_res.metrics.estimated_monthly_search_volume_max <= 25000
    assert 10000 <= custom_res.metrics.estimated_website_opening_intent_min < custom_res.metrics.estimated_website_opening_intent_max <= 18000


def test_dynamic_india_baseline_updates_recalculate_all_countries_and_validate() -> None:
    """Verify dynamic India B2C/B2B updates, persistence, validation, foreign scaling,
    keyword differentiation, country_overrides preservation, and live provider independence
    without requiring a live PostgreSQL instance."""
    from decimal import Decimal, ROUND_HALF_UP
    from pydantic import ValidationError

    from app.schemas.market_opportunity import (
        CountryOverrideConfig,
        MarketOpportunityRequest,
        MarketScenarioSettings,
        MarketScenarioSettingsUpdate,
    )
    from app.services.market_opportunity_service import (
        analyse_market_opportunity,
        get_market_scenario_settings,
        save_market_scenario_settings,
    )

    def rhu(v: float) -> int:
        return int(Decimal(str(v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    class _InMemorySettingsDb:
        def __init__(self, initial: dict | None = None):
            self.row: SystemSetting | None = (
                SystemSetting(key=MARKET_SCENARIOS_SETTING_KEY, value_json=initial)
                if initial is not None
                else None
            )
            self.flushed = 0

        def scalar(self, _stmt):
            return self.row

        def add(self, obj):
            self.row = obj

        def flush(self):
            self.flushed += 1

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

        def fetch_metrics(self, *_args, **_kwargs):
            return None

    class _UnconfiguredReg:
        keyword_provider = _UnconfiguredKw()

    reg = _UnconfiguredReg()
    actor = uuid4()

    # 1. Missing setting safely returns exact defaults
    db = _InMemorySettingsDb()
    defaults = get_market_scenario_settings(db)  # type: ignore[arg-type]
    assert defaults.india_general_search_min == 12000
    assert defaults.india_general_search_max == 20000
    assert defaults.india_general_intent_min == 8000
    assert defaults.india_general_intent_max == 15000
    assert defaults.india_b2b_search_min == 6000
    assert defaults.india_b2b_search_max == 10000
    assert defaults.india_b2b_intent_min == 4500
    assert defaults.india_b2b_intent_max == 7500

    # 2. Seed existing country_overrides and ensure omitted updates preserve them
    seed_override = CountryOverrideConfig(
        code="NZ",
        name="New Zealand",
        region="Oceania",
        population_millions=5.2,
        internet_penetration_pct=96.0,
        search_behaviour_index=1.22,
        digital_business_maturity=1.18,
        b2b_factor=1.15,
        b2c_factor=1.15,
        currency_code="NZD",
    )
    save_market_scenario_settings(
        db,  # type: ignore[arg-type]
        payload=MarketScenarioSettingsUpdate(country_overrides=[seed_override]),
        actor_user_id=actor,
    )

    # 3. Admin updates BOTH India B2C and India B2B baselines (omitting country_overrides)
    updated_payload = MarketScenarioSettingsUpdate(
        india_general_search_min=20000,
        india_general_search_max=32000,
        india_general_intent_min=14000,
        india_general_intent_max=24000,
        india_b2b_search_min=9000,
        india_b2b_search_max=15000,
        india_b2b_intent_min=6500,
        india_b2b_intent_max=11000,
    )
    saved = save_market_scenario_settings(
        db,  # type: ignore[arg-type]
        payload=updated_payload,
        actor_user_id=actor,
    )
    assert db.flushed >= 2
    assert len(saved.country_overrides) == 1
    assert saved.country_overrides[0].code == "NZ"

    # Simulate server restart by reading straight back from stored value_json in a fresh DB wrapper
    restarted_db = _InMemorySettingsDb(initial=dict(db.row.value_json))  # type: ignore[union-attr]
    persisted = get_market_scenario_settings(restarted_db)  # type: ignore[arg-type]
    assert persisted.india_general_search_min == 20000
    assert persisted.india_general_search_max == 32000
    assert persisted.india_general_intent_min == 14000
    assert persisted.india_general_intent_max == 24000
    assert persisted.india_b2b_search_min == 9000
    assert persisted.india_b2b_search_max == 15000
    assert persisted.india_b2b_intent_min == 6500
    assert persisted.india_b2b_intent_max == 11000

    # 4. Keyword-specific differentiation stays intact for BOTH B2C & B2B after update
    b2c_kws = ("restaurant", "hotel", "hospital", "dental clinic", "gym")
    b2c_in = {
        kw: analyse_market_opportunity(
            restarted_db,  # type: ignore[arg-type]
            payload=MarketOpportunityRequest(keyword=kw, country_code="IN"),
            registry=reg,  # type: ignore[arg-type]
        )
        for kw in b2c_kws
    }
    assert len({(r.metrics.estimated_monthly_search_volume_min, r.metrics.estimated_monthly_search_volume_max) for r in b2c_in.values()}) == len(b2c_kws)
    for kw, r in b2c_in.items():
        assert 20000 <= r.metrics.estimated_monthly_search_volume_min < r.metrics.estimated_monthly_search_volume_max <= 32000
        assert 14000 <= r.metrics.estimated_website_opening_intent_min < r.metrics.estimated_website_opening_intent_max <= 24000

    b2b_kws = ("manufacturer", "supplier", "wholesaler", "exporter")
    b2b_in = {
        kw: analyse_market_opportunity(
            restarted_db,  # type: ignore[arg-type]
            payload=MarketOpportunityRequest(keyword=kw, country_code="IN"),
            registry=reg,  # type: ignore[arg-type]
        )
        for kw in b2b_kws
    }
    assert len({(r.metrics.estimated_monthly_search_volume_min, r.metrics.estimated_monthly_search_volume_max) for r in b2b_in.values()}) == len(b2b_kws)
    for kw, r in b2b_in.items():
        assert 9000 <= r.metrics.estimated_monthly_search_volume_min < r.metrics.estimated_monthly_search_volume_max <= 15000
        assert 6500 <= r.metrics.estimated_website_opening_intent_min < r.metrics.estimated_website_opening_intent_max <= 11000

    # 5. ALL supported foreign countries recalculate strictly from updated India baseline × factor
    foreign_codes = ("US", "AE", "GB", "DE", "FR", "IT", "ES", "NL", "CA", "AU", "SG")
    for cc in foreign_codes:
        r_b2c = analyse_market_opportunity(
            restarted_db,  # type: ignore[arg-type]
            payload=MarketOpportunityRequest(keyword="dental clinic", country_code=cc),
            registry=reg,  # type: ignore[arg-type]
        )
        f_c = r_b2c.coverage.country_scaling_factor
        assert f_c is not None and 0.08 <= f_c < 1.0
        base_c = b2c_in["dental clinic"].metrics
        assert r_b2c.metrics.estimated_monthly_search_volume_min == rhu(base_c.estimated_monthly_search_volume_min * f_c)
        assert r_b2c.metrics.estimated_monthly_search_volume_max == rhu(base_c.estimated_monthly_search_volume_max * f_c)
        assert r_b2c.metrics.estimated_website_opening_intent_min == rhu(base_c.estimated_website_opening_intent_min * f_c)
        assert r_b2c.metrics.estimated_website_opening_intent_max == rhu(base_c.estimated_website_opening_intent_max * f_c)

        r_b2b = analyse_market_opportunity(
            restarted_db,  # type: ignore[arg-type]
            payload=MarketOpportunityRequest(keyword="manufacturer", country_code=cc),
            registry=reg,  # type: ignore[arg-type]
        )
        f_b = r_b2b.coverage.country_scaling_factor
        assert f_b is not None and 0.08 <= f_b < 1.0
        base_b = b2b_in["manufacturer"].metrics
        assert r_b2b.metrics.estimated_monthly_search_volume_min == rhu(base_b.estimated_monthly_search_volume_min * f_b)
        assert r_b2b.metrics.estimated_monthly_search_volume_max == rhu(base_b.estimated_monthly_search_volume_max * f_b)
        assert r_b2b.metrics.estimated_website_opening_intent_min == rhu(base_b.estimated_website_opening_intent_min * f_b)
        assert r_b2b.metrics.estimated_website_opening_intent_max == rhu(base_b.estimated_website_opening_intent_max * f_b)

    # 6. Strict validation rejects negative values, min >= max, and intent > search
    invalid_cases = [
        {"india_general_search_min": -100},
        {"india_general_search_min": 20000, "india_general_search_max": 20000},
        {"india_general_search_min": 25000, "india_general_search_max": 20000},
        {"india_general_intent_min": 15000, "india_general_intent_max": 12000},
        {"india_general_intent_min": 13000},  # > default search min 12000
        {"india_general_intent_max": 21000},  # > default search max 20000
        {"india_b2b_search_min": -50},
        {"india_b2b_search_min": 10000, "india_b2b_search_max": 9000},
        {"india_b2b_intent_min": 7000},  # > default b2b search min 6000
        {"india_b2b_intent_max": 11000},  # > default b2b search max 10000
        {"lost_opportunity_share_pct_min": 75, "lost_opportunity_share_pct_max": 75},
    ]
    for bad in invalid_cases:
        with pytest.raises(ValidationError):
            save_market_scenario_settings(
                restarted_db,  # type: ignore[arg-type]
                payload=MarketScenarioSettings(**bad),
                actor_user_id=actor,
            )

    # 7. DataForSEO live mode remains completely unaffected by updated India baseline
    class _LiveKw:
        def health(self):
            return ProviderHealth(
                provider_id="dataforseo_keywords",
                category="keyword_data",
                configured=True,
                enabled=True,
                attribution="DataForSEO",
                pricing_model="paid",
                india_coverage="yes",
            )

        def fetch_metrics(self, keyword, *, location_name, language="en"):
            return KeywordMetricResult(
                provider_id="dataforseo_keywords",
                keyword=keyword,
                search_volume_min=1000,
                search_volume_max=2000,
                source_period="monthly_avg_12m",
                confidence="medium",
            )

    class _LiveReg:
        keyword_provider = _LiveKw()

    live = analyse_market_opportunity(
        restarted_db,  # type: ignore[arg-type]
        payload=MarketOpportunityRequest(keyword="dental clinic", country_code="IN"),
        registry=_LiveReg(),  # type: ignore[arg-type]
    )
    assert live.data_source_mode == "live_provider"
    assert live.is_illustrative is False
    assert live.metrics.estimated_monthly_search_volume_min == 1000
    assert live.metrics.estimated_monthly_search_volume_max == 2000
    assert live.metrics.estimated_website_opening_intent_min == 700
    assert live.metrics.illustrative_intent_pct_min is None


def test_market_scenarios_admin_rbac_and_validation_http_without_db() -> None:
    """Verify non-admin roles are blocked (403), unauthenticated blocked (401),
    and invalid PUT payloads return HTTP 422 via FastAPI without requiring DATABASE_URL."""
    from datetime import datetime, timezone
    from app.api.deps import get_current_user
    from app.db.session import get_db

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        DATABASE_URL="",
        JWT_SECRET_KEY=TEST_JWT_SECRET,  # type: ignore[arg-type]
    )
    app = create_app(settings_override=settings)

    class _FakeDb:
        def __init__(self):
            self.row = None
            self.audits = []

        def scalar(self, _stmt):
            return self.row

        def add(self, obj):
            if isinstance(obj, SystemSetting):
                self.row = obj
            else:
                self.audits.append(obj)

        def flush(self):
            pass

        def commit(self):
            pass

    fake_db = _FakeDb()
    app.dependency_overrides[get_db] = lambda: fake_db

    def _mk_user(role: str) -> User:
        now = datetime.now(timezone.utc)
        return User(
            id=uuid4(),
            name=f"User {role}",
            email=f"{role}@example.com",
            password_hash="x",
            role=role,
            is_active=True,
            created_at=now,
            updated_at=now,
        )

    with TestClient(app) as client:
        # Unauthenticated -> 401
        assert client.get("/api/v1/admin/settings/market-scenarios").status_code == 401
        assert client.put("/api/v1/admin/settings/market-scenarios", json={}).status_code == 401

        # Non-admin roles -> 403
        for role in ("viewer", "member", "manager"):
            app.dependency_overrides[get_current_user] = lambda r=role: _mk_user(r)
            assert client.get("/api/v1/admin/settings/market-scenarios").status_code == 403
            assert client.put("/api/v1/admin/settings/market-scenarios", json={}).status_code == 403

        # Admin -> valid GET/PUT succeeds and audit-logs
        app.dependency_overrides[get_current_user] = lambda: _mk_user("admin")
        get_res = client.get("/api/v1/admin/settings/market-scenarios")
        assert get_res.status_code == 200
        assert get_res.json()["india_general_search_min"] == 12000

        bad_put = client.put(
            "/api/v1/admin/settings/market-scenarios",
            json={**get_res.json(), "india_b2b_intent_max": 12000},
        )
        assert bad_put.status_code == 422

        ok_put = client.put(
            "/api/v1/admin/settings/market-scenarios",
            json={
                **get_res.json(),
                "india_general_search_min": 18000,
                "india_general_search_max": 28000,
                "india_general_intent_min": 12000,
                "india_general_intent_max": 21000,
            },
        )
        assert ok_put.status_code == 200
        assert ok_put.json()["india_general_search_min"] == 18000
        assert len(fake_db.audits) == 1
        assert fake_db.audits[0].action == "admin.market_scenarios_updated"
        assert fake_db.audits[0].details_json["india_general_intent"] == [12000, 21000]


