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

    # 1. India B2C keywords -> exact baseline: 12,000–20,000 searches; 8,000–15,000 intent; 4,400–11,250 lost
    for b2c_kw, expected_cat in (
        ("dental clinic", "Healthcare & Dental"),
        ("restaurant", "Hospitality & Food"),
        ("gym", "Fitness & Wellness"),
        ("hospital", "Healthcare & Dental"),
        ("coaching institute", "Education & Training"),
    ):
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
        assert g["keyword"] == b2c_kw
        assert g["classified_business_type"] == "b2c", f"Expected B2C for {b2c_kw}"
        assert g["keyword_category"] == expected_cat
        assert g["data_source_mode"] == "illustrative_scenario"
        assert g["is_illustrative"] is True
        assert g["provider_citation"] is None
        assert g["coverage"]["country_scaling_factor"] == 1.0
        assert g["metrics"]["estimated_monthly_search_volume_min"] == 12000
        assert g["metrics"]["estimated_monthly_search_volume_max"] == 20000
        assert g["metrics"]["estimated_website_opening_intent_min"] == 8000
        assert g["metrics"]["estimated_website_opening_intent_max"] == 15000
        assert g["metrics"]["illustrative_intent_pct_min"] == 67
        assert g["metrics"]["illustrative_intent_pct_max"] == 75
        assert g["metrics"]["potential_lost_opportunity_min"] == 4400
        assert g["metrics"]["potential_lost_opportunity_max"] == 11250
        assert g["metrics"]["illustrative_lost_share_pct_min"] == 55
        assert g["metrics"]["illustrative_lost_share_pct_max"] == 75
        assert g["metrics"]["verified_owner_buying_intent"] == "Not verified"
        # Location comparison must be monotonically ordered: Jaipur < Rajasthan < India
        comp_map = {c["label"]: c["search_volume_max"] for c in g["location_comparison"]}
        assert comp_map["Jaipur"] < comp_map["Rajasthan"] < comp_map["India"]

    # 2. India B2B keywords -> exact baseline: 6,000–10,000 searches; 4,500–7,500 intent; 2,475–5,625 lost
    for b2b_kw in ("manufacturer", "wholesaler", "distributor", "supplier", "exporter", "importer"):
        res = client.post(
            "/api/v1/market-opportunity/analyse",
            headers=member_hdrs,
            json={"keyword": b2b_kw, "country_code": "IN", "business_type": "auto"},
        )
        assert res.status_code == 200
        b = res.json()
        assert b["classified_business_type"] == "b2b", f"Expected B2B for {b2b_kw}"
        assert b["coverage"]["country_scaling_factor"] == 1.0
        assert b["metrics"]["estimated_monthly_search_volume_min"] == 6000
        assert b["metrics"]["estimated_monthly_search_volume_max"] == 10000
        assert b["metrics"]["estimated_website_opening_intent_min"] == 4500
        assert b["metrics"]["estimated_website_opening_intent_max"] == 7500
        assert b["metrics"]["illustrative_intent_pct_min"] == 75
        assert b["metrics"]["illustrative_intent_pct_max"] == 75
        assert b["metrics"]["potential_lost_opportunity_min"] == 2475
        assert b["metrics"]["potential_lost_opportunity_max"] == 5625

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
    assert ov_b2b["metrics"]["estimated_monthly_search_volume_min"] == 6000
    assert ov_b2b["metrics"]["estimated_website_opening_intent_min"] == 4500

    ov_b2c = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "manufacturer", "country_code": "IN", "business_type": "b2c"},
    ).json()
    assert ov_b2c["classified_business_type"] == "b2c"
    assert ov_b2c["metrics"]["estimated_monthly_search_volume_min"] == 12000
    assert ov_b2c["metrics"]["estimated_website_opening_intent_min"] == 8000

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

    # 3. Foreign B2C: Dental clinic — USA & Restaurant — UAE (exact proportional scaling!)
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
    f_us_b2c = us_b2c["coverage"]["country_scaling_factor"]
    assert us_b2c["classified_business_type"] == "b2c"
    assert f_us_b2c > 1.0
    assert us_b2c["metrics"]["estimated_monthly_search_volume_min"] == round(12000 * f_us_b2c)
    assert us_b2c["metrics"]["estimated_monthly_search_volume_max"] == round(20000 * f_us_b2c)
    assert us_b2c["metrics"]["estimated_website_opening_intent_min"] == round(8000 * f_us_b2c)
    assert us_b2c["metrics"]["estimated_website_opening_intent_max"] == round(15000 * f_us_b2c)
    us_comp = {c["label"]: c["search_volume_max"] for c in us_b2c["location_comparison"]}
    assert us_comp["Austin"] < us_comp["Texas"] < us_comp["United States"]

    uae_b2c = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "restaurant", "country_code": "AE", "city_area": "Dubai", "business_type": "auto"},
    ).json()
    f_uae_b2c = uae_b2c["coverage"]["country_scaling_factor"]
    assert uae_b2c["classified_business_type"] == "b2c"
    assert f_uae_b2c != 1.0
    assert uae_b2c["metrics"]["estimated_monthly_search_volume_max"] == round(20000 * f_uae_b2c)
    assert uae_b2c["metrics"]["estimated_website_opening_intent_max"] == round(15000 * f_uae_b2c)

    # 4. Foreign B2B: Manufacturer — USA & Supplier — UAE (exact proportional scaling!)
    us_b2b = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "manufacturer", "country_code": "US", "state_region": "California", "business_type": "auto"},
    ).json()
    f_us_b2b = us_b2b["coverage"]["country_scaling_factor"]
    assert us_b2b["classified_business_type"] == "b2b"
    assert f_us_b2b == 2.08
    assert us_b2b["metrics"]["estimated_monthly_search_volume_min"] == 12480
    assert us_b2b["metrics"]["estimated_monthly_search_volume_max"] == 20800
    assert us_b2b["metrics"]["estimated_website_opening_intent_min"] == 9360
    assert us_b2b["metrics"]["estimated_website_opening_intent_max"] == 15600
    assert us_b2b["metrics"]["illustrative_intent_pct_min"] == 75
    assert us_b2b["metrics"]["illustrative_intent_pct_max"] == 75
    assert us_b2b["metrics"]["potential_lost_opportunity_min"] == 5148
    assert us_b2b["metrics"]["potential_lost_opportunity_max"] == 11700

    uae_b2b = client.post(
        "/api/v1/market-opportunity/analyse",
        headers=member_hdrs,
        json={"keyword": "supplier", "country_code": "AE", "city_area": "Dubai", "business_type": "auto"},
    ).json()
    f_uae_b2b = uae_b2b["coverage"]["country_scaling_factor"]
    assert uae_b2b["classified_business_type"] == "b2b"
    assert 0.18 <= f_uae_b2b != 1.0
    assert uae_b2b["metrics"]["estimated_monthly_search_volume_min"] == round(6000 * f_uae_b2b)
    assert uae_b2b["metrics"]["estimated_website_opening_intent_max"] == round(7500 * f_uae_b2b)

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
    assert s1["metrics"]["estimated_monthly_search_volume_max"] == 20000
    assert s2["metrics"]["estimated_monthly_search_volume_max"] == 10000
    assert s1["metrics"]["estimated_website_opening_intent_max"] == 15000
    assert s2["metrics"]["estimated_website_opening_intent_max"] == 7500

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
    assert check_new["metrics"]["estimated_monthly_search_volume_min"] == 15000
    assert check_new["metrics"]["estimated_monthly_search_volume_max"] == 25000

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
