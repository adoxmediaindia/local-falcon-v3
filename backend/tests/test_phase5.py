"""Comprehensive tests for Phase 5 backend modules.

Covers:
- Keyword normalization, auto B2B/B2C classification (EN/HI), manual override, related keywords.
- Section 10 Market Demand Engine (0.70 default multiplier, custom multiplier, None safety, no leak).
- Geographic helpers (circle area, overlap correction).
- Website Opportunity Analyzer (SSRF guards, exact 4 statuses & 5 opportunity classifications).
- Search run/results with mocked ProviderRegistry (no external network dependency).
- Dashboard summary, Market Demand, and Business Opportunities endpoints.
- CRM Leads CRUD, exact 11 statuses, duplicate warning & 409 conflict, activities, CSV export safety.
- Branded PDF report generation, ownership-checked download, and multiplier-never-exposed check.
- Admin RBAC (403 for member, 200 for admin) and audited multiplier updates.
"""

from __future__ import annotations

from pathlib import Path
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
from app.models.competitor import Competitor
from app.models.constants import LEAD_STATUSES, OPPORTUNITY_CLASSIFICATIONS, WEBSITE_DISPLAY_STATUSES
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.report import Report
from app.models.search_metric import SearchMetric
from app.models.search_query import SearchQuery
from app.models.system_setting import SystemSetting
from app.models.user import User
from app.providers.base import (
    DiscoveredBusiness,
    KeywordMetricResult,
    WebsiteAnalysisResult,
)
from app.providers.website_analyzer import classify_website_outcome, is_safe_public_url
from app.schemas.search import SearchMetricPublic
from app.services.classification_service import (
    classify_business_type,
    normalize_keyword,
    suggest_related_keywords,
)
from app.services.demand_service import (
    DEMAND_MULTIPLIER_SETTING_KEY,
    compute_website_demand,
)
from app.services.geo_query_service import apply_overlap_correction, compute_circle_area_km2
from app.services.report_service import generate_search_report_pdf
from main import create_app

TEST_JWT_SECRET = "phase5-test-jwt-secret-key-at-least-thirty-two-bytes-012345"


# ---------------------------------------------------------------------------
# Pure Unit Tests (no database or network)
# ---------------------------------------------------------------------------


def test_classification_and_normalization_en_hi() -> None:
    assert normalize_keyword("  Dental   Clinics  ") == "dental clinics"
    assert normalize_keyword("  थोक   व्यापारी ") == "थोक व्यापारी"

    assert classify_business_type("industrial packaging supplier", "auto") == "b2b"
    assert classify_business_type("dental clinic", "auto") == "b2c"
    assert classify_business_type("थोक पैकेजिंग निर्माता", "auto") == "b2b"
    assert classify_business_type("डेंटल क्लिनिक", "auto") == "b2c"
    # Manual override must always win
    assert classify_business_type("dental clinic", "b2b") == "b2b"
    assert classify_business_type("industrial manufacturer", "b2c") == "b2c"
    # Ambiguous returns 'auto' honestly
    assert classify_business_type("alpha beta", "auto") == "auto"

    en_rel = suggest_related_keywords("Dental Clinics", "en")
    hi_rel = suggest_related_keywords("डेंटल क्लिनिक", "hi")
    assert len(en_rel) >= 3 and "dental clinics near me" in en_rel
    assert len(hi_rel) >= 3 and any("पास में" in item for item in hi_rel)


def test_section_10_demand_engine_calculations_and_no_leak() -> None:
    # Default 0.70 multiplier
    est = compute_website_demand(1000, 2000, multiplier=0.70, method_version="v1.0")
    assert est.search_volume_min == 1000
    assert est.search_volume_max == 2000
    assert est.website_demand_min == 700
    assert est.website_demand_max == 1400

    # Rounding & custom admin multiplier
    est_custom = compute_website_demand(100, 555, multiplier=0.55)
    assert est_custom.website_demand_min == 55
    assert est_custom.website_demand_max == 305

    # Missing search volume never fabricates website demand
    est_none = compute_website_demand(None, None, multiplier=0.70)
    assert est_none.website_demand_min is None
    assert est_none.website_demand_max is None

    # Public schema MUST NOT expose multiplier or formula
    field_names = set(SearchMetricPublic.model_fields.keys())
    assert not any("multiplier" in f.lower() or "formula" in f.lower() for f in field_names)


def test_geo_query_helpers() -> None:
    area = compute_circle_area_km2(10.0)
    # Spherical cap for r=10 km is ~314.16 km²
    assert 313.5 < area < 314.5
    assert apply_overlap_correction(1000, 0.25) == 750
    assert apply_overlap_correction(1000, 0.0) == 1000
    # Clamped upper bound 0.9
    assert apply_overlap_correction(1000, 0.99) == 100


@pytest.mark.parametrize(
    "blocked_url",
    [
        "file:///etc/passwd",
        "http://127.0.0.1:8000/api/v1/health",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/",
        "ftp://example.com/",
    ],
)
def test_website_analyzer_ssrf_blocks_private_targets(blocked_url: str) -> None:
    safe, reason = is_safe_public_url(blocked_url)
    assert safe is False
    assert reason is not None


def test_website_analyzer_exact_statuses_and_classifications() -> None:
    # Missing website
    code, label, opp, _ = classify_website_outcome(
        website_url=None,
        reachable=None,
        has_ssl=False,
        mobile_viewport=False,
        load_time_ms=None,
        title=None,
        meta_description=None,
        has_contact_info=False,
        has_whatsapp_link=False,
        has_enquiry_form=False,
        has_product_or_service_info=False,
    )
    assert code == "no_website"
    assert label == "Website Not Found in Available Data"
    assert opp == "Website Missing in Available Data"
    assert label in WEBSITE_DISPLAY_STATUSES
    assert opp in OPPORTUNITY_CLASSIFICATIONS

    # Not Verified
    code, label, opp, _ = classify_website_outcome(
        website_url="https://example.com",
        reachable=None,
        has_ssl=True,
        mobile_viewport=False,
        load_time_ms=None,
        title=None,
        meta_description=None,
        has_contact_info=False,
        has_whatsapp_link=False,
        has_enquiry_form=False,
        has_product_or_service_info=False,
    )
    assert code == "unknown"
    assert label == "Not Verified"
    assert opp == "Not Verified"

    # Strong healthy website -> Website Found / Low
    code, label, opp, issues = classify_website_outcome(
        website_url="https://example.com",
        reachable=True,
        has_ssl=True,
        mobile_viewport=True,
        load_time_ms=500.0,
        title="Clinic",
        meta_description="Best clinic",
        has_contact_info=True,
        has_whatsapp_link=True,
        has_enquiry_form=True,
        has_product_or_service_info=True,
    )
    assert code == "has_website"
    assert label == "Website Found"
    assert opp == "Website Opportunity Low"
    assert issues == []

    # 2 minor issues with SSL & viewport -> Improvement Required
    code, label, opp, _ = classify_website_outcome(
        website_url="https://example.com",
        reachable=True,
        has_ssl=True,
        mobile_viewport=True,
        load_time_ms=800.0,
        title="Clinic",
        meta_description=None,
        has_contact_info=True,
        has_whatsapp_link=False,
        has_enquiry_form=True,
        has_product_or_service_info=True,
    )
    assert label == "Website Improvement Opportunity"
    assert opp == "Website Improvement Required"

    # Missing SSL -> Opportunity High
    code, label, opp, _ = classify_website_outcome(
        website_url="http://example.com",
        reachable=True,
        has_ssl=False,
        mobile_viewport=True,
        load_time_ms=800.0,
        title="Clinic",
        meta_description="Desc",
        has_contact_info=True,
        has_whatsapp_link=True,
        has_enquiry_form=True,
        has_product_or_service_info=True,
    )
    assert label == "Website Improvement Opportunity"
    assert opp == "Website Opportunity High"


def test_pdf_generator_produces_valid_pdf_without_multiplier() -> None:
    dummy_search = SearchQuery(
        id=uuid4(),
        keyword="dental clinic",
        normalized_keyword="dental clinic",
        business_type="b2c",
        targeting_mode="radius",
        latitude=28.6315,
        longitude=77.2167,
        radius_km=10,
        language="en",
        status="completed",
    )
    metric = SearchMetric(
        search_id=dummy_search.id,
        provider="dataforseo",
        source_period="2026-11",
        search_volume_min=1000,
        search_volume_max=2000,
        website_demand_min=700,
        website_demand_max=1400,
        confidence="medium",
    )
    comp = Competitor(
        search_id=dummy_search.id,
        business_name="Smile Dental",
        category="dental",
        source="osm_overpass",
        website_status="no_website",
        website_status_label="Website Not Found in Available Data",
        opportunity_classification="Website Missing in Available Data",
    )
    pdf_bytes = generate_search_report_pdf(
        search=dummy_search,
        metrics=[metric],
        competitors=[comp],
        branding={
            "agency_name": "AdoxMedia",
            "product_name": "LOCAL FALCON V3",
            "tagline": "Discover Local Demand. Win More Business.",
            "disclaimer": "Estimates only.",
        },
        language="en",
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert b"0.70" not in pdf_bytes
    assert b"multiplier" not in pdf_bytes.lower()


# ---------------------------------------------------------------------------
# Integration Tests against isolated PostgreSQL/PostGIS DB (cleaned up!)
# ---------------------------------------------------------------------------


@pytest.fixture
def phase5_env(tmp_path: Path):
    base = Settings()
    if not base.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")

    reports_dir = tmp_path / "reports"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        LOG_LEVEL="WARNING",
        DATABASE_URL=base.DATABASE_URL,
        JWT_SECRET_KEY=TEST_JWT_SECRET,  # type: ignore[arg-type]
        COOKIE_SECURE=False,
        COOKIE_SAMESITE="lax",
        REPORTS_DIR=str(reports_dir),
    )
    engine = get_engine(settings)
    assert engine is not None

    # Save prior multiplier setting if any so we can restore verbatim
    with Session(engine) as db:
        prior_setting = db.scalar(
            select(SystemSetting).where(SystemSetting.key == DEMAND_MULTIPLIER_SETTING_KEY)
        )
        prior_multiplier_json = prior_setting.value_json if prior_setting else None
        prior_multiplier_existed = prior_setting is not None

    cleanup_user_ids: list[UUID] = []
    app = create_app(settings_override=settings)
    with TestClient(app) as client:
        yield client, settings, engine, cleanup_user_ids, reports_dir

    # Clean up strictly the records owned by users created during this test
    with Session(engine) as db:
        if cleanup_user_ids:
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(cleanup_user_ids)))
            db.execute(delete(Report).where(Report.user_id.in_(cleanup_user_ids)))
            lead_ids = list(
                db.scalars(select(Lead.id).where(Lead.user_id.in_(cleanup_user_ids))).all()
            )
            if lead_ids:
                db.execute(delete(LeadActivity).where(LeadActivity.lead_id.in_(lead_ids)))
            db.execute(delete(Lead).where(Lead.user_id.in_(cleanup_user_ids)))
            search_ids = list(
                db.scalars(
                    select(SearchQuery.id).where(SearchQuery.user_id.in_(cleanup_user_ids))
                ).all()
            )
            if search_ids:
                db.execute(delete(Competitor).where(Competitor.search_id.in_(search_ids)))
                db.execute(delete(SearchMetric).where(SearchMetric.search_id.in_(search_ids)))
                db.execute(delete(SearchQuery).where(SearchQuery.id.in_(search_ids)))
            # Restore multiplier setting before deleting admin user (FK updated_by)
            if not prior_multiplier_existed:
                db.execute(
                    delete(SystemSetting).where(
                        SystemSetting.key == DEMAND_MULTIPLIER_SETTING_KEY
                    )
                )
            else:
                existing = db.scalar(
                    select(SystemSetting).where(
                        SystemSetting.key == DEMAND_MULTIPLIER_SETTING_KEY
                    )
                )
                if existing is not None:
                    existing.value_json = prior_multiplier_json
                    existing.updated_by = None
            db.execute(delete(User).where(User.id.in_(cleanup_user_ids)))
        db.commit()


def _mk_user(engine, cleanup_user_ids: list[UUID], settings: Settings, role: str = "member"):
    with Session(engine) as db:
        u = User(
            name=f"P5 {role}",
            email=f"p5-{role}-{uuid4().hex[:8]}@example.com",
            password_hash="non-login-test-hash",
            role=role,
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        cleanup_user_ids.append(u.id)
        token, _ = create_access_token(
            user_id=u.id,
            role=u.role,
            settings=settings,
        )
        return u.id, {"Authorization": f"Bearer {token}"}


class _FakeKeywordProvider:
    provider_id = "mock_dataforseo"

    def health(self):
        return None

    def fetch_metrics(self, keyword: str, *, location_name: str, language: str = "en"):
        return KeywordMetricResult(
            provider_id="mock_dataforseo",
            keyword=keyword,
            search_volume_min=1000,
            search_volume_max=2000,
            source_period="2026-11",
            confidence="medium",
            geographic_coverage={"location": location_name, "language": language},
        )


class _FakeDiscoveryProvider:
    provider_id = "mock_osm"

    def health(self):
        return None

    def discover_radius(
        self, keyword: str, *, latitude: float, longitude: float, radius_km: int, limit: int = 50
    ):
        return [
            DiscoveredBusiness(
                business_name="No Site Clinic",
                category="dental",
                address="Connaught Place",
                city="New Delhi",
                district="New Delhi",
                state="Delhi",
                latitude=latitude + 0.001,
                longitude=longitude + 0.001,
                phone="+91-9800000001",
                email=None,
                website_url=None,
                source="osm_overpass",
                source_record_id=f"node/{uuid4().hex[:8]}",
            ),
            DiscoveredBusiness(
                business_name="Has Site Clinic",
                category="dental",
                address="Janpath",
                city="New Delhi",
                district="New Delhi",
                state="Delhi",
                latitude=latitude + 0.002,
                longitude=longitude + 0.002,
                phone="+91-9800000002",
                email="hello@hassite.example.com",
                website_url="https://hassite.example.com",
                source="osm_overpass",
                source_record_id=f"node/{uuid4().hex[:8]}",
            ),
        ]


class _FakeWebsiteAnalyzer:
    provider_id = "mock_analyzer"

    def health(self):
        return None

    def analyze(self, website_url: str | None):
        return WebsiteAnalysisResult(
            website_url=website_url,
            reachable=True,
            http_status=200,
            has_ssl=True,
            mobile_viewport=False,
            load_time_ms=420.0,
            title="Has Site Clinic",
            meta_description=None,
            has_contact_info=True,
            has_whatsapp_link=False,
            has_enquiry_form=False,
            has_product_or_service_info=True,
            website_status_code="needs_redesign",
            website_status_label="Website Improvement Opportunity",
            opportunity_classification="Website Opportunity High",
            issues=["Missing responsive mobile viewport meta tag"],
            robots_allowed=True,
        )


class _FakeRegistry:
    keyword_provider = _FakeKeywordProvider()
    discovery_provider = _FakeDiscoveryProvider()
    website_analyzer = _FakeWebsiteAnalyzer()


def test_end_to_end_search_run_dashboard_crm_reports_and_admin(phase5_env) -> None:
    client, settings, engine, cleanup_user_ids, reports_dir = phase5_env
    _, member_hdrs = _mk_user(engine, cleanup_user_ids, settings, role="member")
    _, other_hdrs = _mk_user(engine, cleanup_user_ids, settings, role="member")
    _, admin_hdrs = _mk_user(engine, cleanup_user_ids, settings, role="admin")

    # 1. Admin RBAC: member blocked (403), admin allowed (200)
    assert client.get("/api/v1/admin/overview", headers=member_hdrs).status_code == 403
    assert client.get("/api/v1/admin/settings/demand", headers=member_hdrs).status_code == 403
    admin_ov = client.get("/api/v1/admin/overview", headers=admin_hdrs)
    assert admin_ov.status_code == 200
    assert admin_ov.json()["demand_multiplier"] == 0.7

    # Update multiplier to 0.60 and verify audit log
    upd = client.put(
        "/api/v1/admin/settings/demand",
        json={"multiplier": 0.6},
        headers=admin_hdrs,
    )
    assert upd.status_code == 200
    assert upd.json()["multiplier"] == 0.6
    logs_resp = client.get("/api/v1/admin/audit-logs", headers=admin_hdrs)
    assert logs_resp.status_code == 200
    assert any(
        ev["action"] == "admin.demand_multiplier_updated"
        for ev in logs_resp.json()["items"]
    )

    # 2. Create search and execute mocked providers
    create_resp = client.post(
        "/api/v1/search",
        json={
            "keyword": "dental clinics",
            "business_type": "auto",
            "targeting_mode": "radius",
            "latitude": 28.6315,
            "longitude": 77.2167,
            "radius_km": 10,
            "language": "en",
        },
        headers=member_hdrs,
    )
    assert create_resp.status_code == 201
    search_data = create_resp.json()
    search_id = search_data["id"]
    assert search_data["classified_business_type"] == "b2c"
    assert len(search_data["related_keywords"]) >= 3

    with patch(
        "app.services.search_service.get_provider_registry",
        return_value=_FakeRegistry(),
    ):
        run_resp = client.post(
            f"/api/v1/search/{search_id}/run",
            json={"analyze_websites": True, "max_businesses": 10, "max_website_checks": 5},
            headers=member_hdrs,
        )
    assert run_resp.status_code == 200
    assert run_resp.json()["status"] == "completed"
    assert run_resp.json()["progress_percent"] == 100
    assert run_resp.json()["competitors_count"] == 2
    assert run_resp.json()["metrics_available"] is True

    # 3. Verify results respect admin multiplier (0.60) WITHOUT exposing multiplier
    results_resp = client.get(f"/api/v1/search/{search_id}/results", headers=member_hdrs)
    assert results_resp.status_code == 200
    results_json = results_resp.json()
    metric = results_json["metrics"][0]
    assert metric["search_volume_min"] == 1000
    assert metric["search_volume_max"] == 2000
    assert metric["website_demand_min"] == 600
    assert metric["website_demand_max"] == 1200
    assert "multiplier" not in str(results_json).lower()

    # Ownership isolation: other user cannot view results
    assert client.get(f"/api/v1/search/{search_id}/results", headers=other_hdrs).status_code == 404

    # Filter opportunities
    missing_only = client.get(
        f"/api/v1/search/{search_id}/results",
        params={"opportunity": "Website Missing in Available Data"},
        headers=member_hdrs,
    )
    assert missing_only.status_code == 200
    assert missing_only.json()["competitors_total"] == 1
    comp_id = missing_only.json()["competitors"][0]["id"]

    # 4. Dashboard summary, Market Demand, Opportunities
    dash = client.get("/api/v1/dashboard/summary", headers=member_hdrs)
    assert dash.status_code == 200
    assert dash.json()["kpis"]["totalSearches"] == 1
    assert dash.json()["kpis"]["businessesDiscovered"] == 2
    assert dash.json()["kpis"]["websiteOpportunities"] == 2

    md = client.get("/api/v1/market-demand", headers=member_hdrs)
    assert md.status_code == 200
    assert md.json()["total"] == 1
    assert "multiplier" not in str(md.json()).lower()

    opps = client.get("/api/v1/opportunities", headers=member_hdrs)
    assert opps.status_code == 200
    assert opps.json()["total"] == 2

    # 5. CRM Leads CRUD, exact 11 statuses, duplicate detection, activities, CSV export
    statuses_resp = client.get("/api/v1/leads/statuses")
    assert statuses_resp.status_code == 200
    assert len(statuses_resp.json()["statuses"]) == 11
    assert [s["value"] for s in statuses_resp.json()["statuses"]] == list(LEAD_STATUSES)

    lead_resp = client.post(
        "/api/v1/leads",
        json={
            "competitor_id": comp_id,
            "business_name": "=Formula Clinic",  # Tests CSV injection escaping
            "phone": "+91-9800000001",
            "status": "new_lead",
            "deal_amount": 25000,
        },
        headers=member_hdrs,
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    # Same competitor_id -> 409 conflict
    dup_resp = client.post(
        "/api/v1/leads",
        json={"competitor_id": comp_id, "business_name": "Duplicate"},
        headers=member_hdrs,
    )
    assert dup_resp.status_code == 409

    # Other user cannot read or mutate
    assert client.get(f"/api/v1/leads/{lead_id}", headers=other_hdrs).status_code == 404

    # Update status across pipeline & verify activity log
    patch_resp = client.patch(
        f"/api/v1/leads/{lead_id}",
        json={"status": "demo_required", "follow_up_date": "2026-12-30T10:00:00Z"},
        headers=member_hdrs,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status_label"] == "Demo Required"

    act_resp = client.post(
        f"/api/v1/leads/{lead_id}/activities",
        json={"activity_type": "call", "note": "Discussed website redesign scope."},
        headers=member_hdrs,
    )
    assert act_resp.status_code == 201
    acts = client.get(f"/api/v1/leads/{lead_id}/activities", headers=member_hdrs)
    assert len(acts.json()["items"]) == 3  # created + status_change + call

    csv_resp = client.get("/api/v1/leads/export", headers=member_hdrs)
    assert csv_resp.status_code == 200
    assert "'=Formula Clinic" in csv_resp.text

    # 6. Reports generation, secure download & ownership
    rep_resp = client.post(
        "/api/v1/reports",
        json={"search_id": search_id, "language": "en"},
        headers=member_hdrs,
    )
    assert rep_resp.status_code == 201
    report_id = rep_resp.json()["id"]
    dl_resp = client.get(f"/api/v1/reports/{report_id}/download", headers=member_hdrs)
    assert dl_resp.status_code == 200
    assert dl_resp.content.startswith(b"%PDF-")
    assert b"0.6" not in dl_resp.content
    assert client.get(f"/api/v1/reports/{report_id}/download", headers=other_hdrs).status_code == 404
    assert (reports_dir / f"{report_id}.pdf").exists()

    # Delete lead
    del_resp = client.delete(f"/api/v1/leads/{lead_id}", headers=member_hdrs)
    assert del_resp.status_code == 200
