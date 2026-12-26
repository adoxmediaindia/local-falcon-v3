"""ORM model registry.

All 10 SQLAlchemy 2.x models are imported here so Alembic autogenerate
discovers every table, constraint, and spatial index automatically via
``app.db.base.Base.metadata``.
"""

from app.db.base import Base
from app.models.audit_log import AuditLog
from app.models.auth_session import AuthSession
from app.models.business_category import BusinessCategory
from app.models.competitor import Competitor
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.location import Location
from app.models.report import Report
from app.models.search_metric import SearchMetric
from app.models.search_query import SearchQuery
from app.models.system_setting import SystemSetting
from app.models.user import User

__all__ = [
    "AuditLog",
    "AuthSession",
    "Base",
    "BusinessCategory",
    "Competitor",
    "Lead",
    "LeadActivity",
    "Location",
    "Report",
    "SearchMetric",
    "SearchQuery",
    "SystemSetting",
    "User",
]
