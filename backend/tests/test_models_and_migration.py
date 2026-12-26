"""ORM model, constraint, PostGIS, and live migration verification tests.

All database write checks execute inside a transaction that is ALWAYS rolled
back at teardown so zero test/fake records persist in ``local_falcon_v3``.
"""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.models import (
    Base,
    BusinessCategory,
    Competitor,
    Lead,
    LeadActivity,
    Location,
    Report,
    SearchMetric,
    SearchQuery,
    SystemSetting,
    User,
)
from app.models.constants import BUSINESS_TYPES, LEAD_STATUSES, LOCATION_TYPES

EXPECTED_TABLES = {
    "users",
    "locations",
    "search_queries",
    "search_metrics",
    "business_categories",
    "competitors",
    "leads",
    "lead_activities",
    "reports",
    "system_settings",
}


@pytest.fixture
def db_session() -> Session:
    """Provide an isolated transactional session that always rolls back."""
    settings = get_settings()
    if not settings.is_database_configured:
        pytest.skip("DATABASE_URL is not configured.")
    engine = get_engine(settings)
    assert engine is not None
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def _make_user(suffix: str | None = None) -> User:
    token = suffix or uuid4().hex[:8]
    return User(
        name="Test User",
        email=f"test-{token}@example.invalid",
        password_hash="non-login-test-hash",
        role="member",
    )


def test_all_ten_orm_models_registered() -> None:
    assert EXPECTED_TABLES.issubset(set(Base.metadata.tables.keys()))
    metric_cols = set(Base.metadata.tables["search_metrics"].columns.keys())
    assert not any("multiplier" in col for col in metric_cols)


def test_required_and_optional_columns_metadata() -> None:
    users_table = Base.metadata.tables["users"]
    assert users_table.c.email.nullable is False
    assert users_table.c.password_hash.nullable is False
    assert users_table.c.name.nullable is False

    search_table = Base.metadata.tables["search_queries"]
    assert search_table.c.keyword.nullable is False
    assert search_table.c.radius_km.nullable is True
    assert search_table.c.location_id.nullable is True

    leads_table = Base.metadata.tables["leads"]
    assert leads_table.c.business_name.nullable is False
    assert leads_table.c.competitor_id.nullable is True
    assert leads_table.c.contact_name.nullable is True


def test_migration_applied_and_tables_exist(db_session: Session) -> None:
    config = Config("alembic.ini")
    scripts = ScriptDirectory.from_config(config)
    expected_head = scripts.get_current_head()
    assert expected_head is not None

    current_rev = db_session.execute(
        text("SELECT version_num FROM alembic_version LIMIT 1")
    ).scalar_one()
    assert current_rev == expected_head

    inspector = inspect(db_session.bind)
    public_tables = set(inspector.get_table_names(schema="public"))
    assert EXPECTED_TABLES.issubset(public_tables)


def test_postgis_geometry_columns_and_gist_indexes(db_session: Session) -> None:
    geom_rows = {
        (row[0], row[1]): (row[2], row[3])
        for row in db_session.execute(
            text(
                "SELECT f_table_name, f_geometry_column, srid, type "
                "FROM geometry_columns WHERE f_table_schema = 'public'"
            )
        )
    }
    assert geom_rows[("locations", "boundary_geometry")] == (4326, "GEOMETRY")
    assert geom_rows[("competitors", "location_point")] == (4326, "POINT")

    gist_indexes = {
        (row[0], row[1])
        for row in db_session.execute(
            text(
                "SELECT tablename, indexname FROM pg_indexes "
                "WHERE schemaname = 'public' AND indexdef ILIKE '%USING gist%'"
            )
        )
    }
    assert ("locations", "idx_locations_boundary_geometry") in gist_indexes
    assert ("competitors", "idx_competitors_location_point") in gist_indexes


def test_user_email_unique_constraint(db_session: Session) -> None:
    email = f"dup-{uuid4().hex[:8]}@example.invalid"
    u1 = User(name="A", email=email, password_hash="h1")
    u2 = User(name="B", email=email, password_hash="h2")
    db_session.add(u1)
    db_session.flush()

    db_session.add(u2)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_location_types_and_hierarchy(db_session: Session) -> None:
    parent: Location | None = None
    for loc_type in reversed(LOCATION_TYPES):
        loc = Location(
            name=f"Test {loc_type}",
            normalized_name=f"test-{loc_type}-{uuid4().hex[:6]}",
            location_type=loc_type,
            parent_location_id=parent.id if parent else None,
            data_source="test-rollback",
        )
        db_session.add(loc)
        db_session.flush()
        parent = loc

    invalid = Location(
        name="Bad",
        normalized_name=f"bad-{uuid4().hex[:6]}",
        location_type="planet",
    )
    db_session.add(invalid)
    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize("bad_radius", [0, -5, 101])
def test_search_radius_bounds_rejected(db_session: Session, bad_radius: int) -> None:
    query = SearchQuery(
        keyword="test",
        normalized_keyword="test",
        business_type="b2b",
        targeting_mode="radius",
        latitude=28.63,
        longitude=77.21,
        radius_km=bad_radius,
    )
    db_session.add(query)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_search_radius_and_administrative_rules(db_session: Session) -> None:
    loc = Location(
        name="Test District",
        normalized_name=f"test-dist-{uuid4().hex[:6]}",
        location_type="district",
    )
    db_session.add(loc)
    db_session.flush()

    valid_radius = SearchQuery(
        keyword="test-r",
        normalized_keyword="test-r",
        business_type="b2c",
        targeting_mode="radius",
        latitude=28.6315,
        longitude=77.2167,
        radius_km=1,
    )
    valid_radius_max = SearchQuery(
        keyword="test-r2",
        normalized_keyword="test-r2",
        business_type="auto",
        targeting_mode="radius",
        latitude=28.6315,
        longitude=77.2167,
        radius_km=100,
    )
    valid_admin = SearchQuery(
        keyword="test-a",
        normalized_keyword="test-a",
        business_type="b2b",
        targeting_mode="administrative",
        location_id=loc.id,
        radius_km=None,
    )
    db_session.add_all([valid_radius, valid_radius_max, valid_admin])
    db_session.flush()

    # Administrative targeting must not carry a circular radius
    invalid_admin = SearchQuery(
        keyword="test-bad-a",
        normalized_keyword="test-bad-a",
        business_type="b2b",
        targeting_mode="administrative",
        location_id=loc.id,
        radius_km=10,
    )
    db_session.add(invalid_admin)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_business_type_validation(db_session: Session) -> None:
    for btype in BUSINESS_TYPES:
        cat = BusinessCategory(
            category_name=f"Cat-{btype}-{uuid4().hex[:6]}",
            business_type=btype,
            keywords=["sample"],
        )
        db_session.add(cat)
    db_session.flush()

    bad = BusinessCategory(
        category_name=f"Cat-bad-{uuid4().hex[:6]}",
        business_type="b2g",
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_all_eleven_crm_statuses_and_invalid_rejected(db_session: Session) -> None:
    expected_statuses = (
        "new_lead",
        "not_contacted",
        "contacted",
        "interested",
        "demo_required",
        "demo_given",
        "follow_up",
        "negotiation",
        "advance_received",
        "closed_won",
        "closed_lost",
    )
    assert LEAD_STATUSES == expected_statuses
    user = _make_user()
    db_session.add(user)
    db_session.flush()

    default_lead = Lead(
        user_id=user.id,
        business_name="Default Status Lead",
    )
    db_session.add(default_lead)
    db_session.flush()
    assert default_lead.status == "new_lead"

    for status_value in expected_statuses:
        lead = Lead(
            user_id=user.id,
            business_name=f"Lead {status_value}",
            status=status_value,
            deal_amount=Decimal("0.00"),
        )
        db_session.add(lead)
    db_session.flush()

    # Legacy status names must now be rejected
    for bad_status in ("unknown_stage", "new", "won", "lost"):
        bad = Lead(
            user_id=user.id,
            business_name=f"Invalid Status {bad_status}",
            status=bad_status,
        )
        db_session.add(bad)
        with pytest.raises(IntegrityError):
            db_session.flush()
        db_session.rollback()
        db_session.begin()


def test_relationships_and_duplicate_lead_prevention(db_session: Session) -> None:
    user = _make_user()
    db_session.add(user)
    db_session.flush()

    query = SearchQuery(
        user_id=user.id,
        keyword="test-rel",
        normalized_keyword="test-rel",
        business_type="auto",
        targeting_mode="radius",
        latitude=28.63,
        longitude=77.21,
        radius_km=10,
    )
    db_session.add(query)
    db_session.flush()

    metric = SearchMetric(
        search_id=query.id,
        provider="test-provider",
        confidence="insufficient_data",
    )
    competitor = Competitor(
        search_id=query.id,
        business_name="Test Entity",
        source="osm",
        source_record_id=f"node/{uuid4().hex[:8]}",
    )
    report = Report(
        user_id=user.id,
        search_id=query.id,
        title="Test Metadata Report",
        language="en",
    )
    setting = SystemSetting(
        key=f"test.setting.{uuid4().hex[:6]}",
        value_json={"enabled": True},
        updated_by=user.id,
    )
    db_session.add_all([metric, competitor, report, setting])
    db_session.flush()

    lead = Lead(
        user_id=user.id,
        competitor_id=competitor.id,
        business_name="Test Entity",
        status="new_lead",
    )
    db_session.add(lead)
    db_session.flush()

    activity = LeadActivity(
        lead_id=lead.id,
        user_id=user.id,
        activity_type="status_change",
        previous_status="new_lead",
        new_status="contacted",
    )
    db_session.add(activity)
    db_session.flush()

    assert lead.activities[0].new_status == "contacted"
    assert query.metrics[0].confidence == "insufficient_data"

    # Duplicate lead for the same (user_id, competitor_id) must be blocked
    dup_lead = Lead(
        user_id=user.id,
        competitor_id=competitor.id,
        business_name="Test Entity Duplicate",
        status="new_lead",
    )
    db_session.add(dup_lead)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_foreign_key_constraint_enforced(db_session: Session) -> None:
    orphan = SearchMetric(
        search_id=uuid4(),
        provider="test-provider",
        confidence="insufficient_data",
    )
    db_session.add(orphan)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_database_contains_no_fake_records(db_session: Session) -> None:
    # Auth and live search persistence are active, so `users`, `search_queries`,
    # and user-entered `locations` may contain legitimate E2E records. Verify that
    # no fabricated metrics, competitors, CRM leads, or reports are seeded.
    seeded_empty_tables = (
        EXPECTED_TABLES - {"users", "search_queries", "locations"}
    )
    for table_name in sorted(seeded_empty_tables):
        count = db_session.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one()
        assert count == 0, f"Expected empty table '{table_name}', found {count} rows"
