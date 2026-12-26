"""Canonical string constants for CHECK-constrained domain columns.

String columns with SQL CHECK constraints are used intentionally instead of
PostgreSQL ENUM types so future workflow changes do not require disruptive
ALTER TYPE migrations.
"""

from __future__ import annotations

USER_ROLES: tuple[str, ...] = ("admin", "manager", "member", "viewer")

LOCATION_TYPES: tuple[str, ...] = (
    "village",
    "locality",
    "town",
    "city",
    "district",
    "state",
    "country",
)

BUSINESS_TYPES: tuple[str, ...] = ("auto", "b2b", "b2c")

TARGETING_MODES: tuple[str, ...] = ("radius", "administrative")

SEARCH_STATUSES: tuple[str, ...] = (
    "pending",
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
)

SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "hi")

METRIC_CONFIDENCE_LEVELS: tuple[str, ...] = (
    "low",
    "medium",
    "high",
    "insufficient_data",
)

WEBSITE_STATUSES: tuple[str, ...] = (
    "unknown",
    "has_website",
    "no_website",
    "unreachable",
    "needs_redesign",
    "social_only",
)

# 11 exact CRM lead statuses from the LOCAL FALCON V3 product specification.
# Enforced via CHECK constraint rather than a rigid Postgres ENUM.
LEAD_STATUSES: tuple[str, ...] = (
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

# Exact documented CRM display labels mapped from canonical DB status keys.
LEAD_STATUS_LABELS: dict[str, str] = {
    "new_lead": "New Lead",
    "not_contacted": "Not Contacted",
    "contacted": "Contacted",
    "interested": "Interested",
    "demo_required": "Demo Required",
    "demo_given": "Demo Given",
    "follow_up": "Follow-up",
    "negotiation": "Negotiation",
    "advance_received": "Advance Received",
    "closed_won": "Closed Won",
    "closed_lost": "Closed Lost",
}

# Exact documented Website Status labels (Section 7 / Website Opportunity Analyzer).
WEBSITE_DISPLAY_STATUSES: tuple[str, ...] = (
    "Website Found",
    "Website Not Found in Available Data",
    "Website Improvement Opportunity",
    "Not Verified",
)

# Exact documented Opportunity Classification labels.
OPPORTUNITY_CLASSIFICATIONS: tuple[str, ...] = (
    "Website Missing in Available Data",
    "Website Improvement Required",
    "Website Opportunity High",
    "Website Opportunity Low",
    "Not Verified",
)

LEAD_ACTIVITY_TYPES: tuple[str, ...] = (
    "status_change",
    "note",
    "call",
    "email",
    "meeting",
    "follow_up",
    "whatsapp",
    "system",
)

REPORT_FORMATS: tuple[str, ...] = ("pdf", "csv", "xlsx", "json")

REPORT_STATUSES: tuple[str, ...] = ("pending", "generating", "ready", "failed")


def sql_in_list(values: tuple[str, ...]) -> str:
    """Render a tuple of trusted string literals as a SQL IN (...) list."""
    return ", ".join(f"'{value}'" for value in values)
