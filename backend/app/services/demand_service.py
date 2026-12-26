"""Section 10 Market Demand Engine.

Security & Transparency Rule:
- Default demand estimation multiplier is 0.70, editable ONLY by authorized
  administrators via ``system_settings`` key ``demand_estimation_multiplier``.
- Normal users and PDF reports NEVER receive the multiplier value or formula.
- Never fabricates search volume when no real provider metric is supplied.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.system_setting import SystemSetting

DEMAND_MULTIPLIER_SETTING_KEY = "demand_estimation_multiplier"
GEO_OVERLAP_SETTING_KEY = "geographic_overlap_correction"
AGENCY_BRANDING_SETTING_KEY = "agency_report_branding"


@dataclass(frozen=True)
class DemandEstimate:
    search_volume_min: int | None
    search_volume_max: int | None
    website_demand_min: int | None
    website_demand_max: int | None
    estimation_method_version: str


def get_demand_multiplier(db: Session, settings: Settings | None = None) -> float:
    """Read the admin-configured multiplier from system_settings (default 0.70)."""
    cfg = settings or get_settings()
    row = db.scalar(
        select(SystemSetting).where(SystemSetting.key == DEMAND_MULTIPLIER_SETTING_KEY)
    )
    if row is None or not isinstance(row.value_json, dict):
        return float(cfg.DEFAULT_DEMAND_MULTIPLIER)
    raw = row.value_json.get("multiplier")
    if isinstance(raw, (int, float)) and 0.0 < float(raw) <= 1.0:
        return float(raw)
    return float(cfg.DEFAULT_DEMAND_MULTIPLIER)


def set_demand_multiplier(
    db: Session,
    *,
    multiplier: float,
    actor_user_id: UUID,
) -> SystemSetting:
    """Persist a validated multiplier (caller MUST enforce admin RBAC)."""
    if not (0.0 < multiplier <= 1.0):
        raise ValueError("Multiplier must be greater than 0 and at most 1.0.")
    row = db.scalar(
        select(SystemSetting).where(SystemSetting.key == DEMAND_MULTIPLIER_SETTING_KEY)
    )
    if row is None:
        row = SystemSetting(
            key=DEMAND_MULTIPLIER_SETTING_KEY,
            value_json={"multiplier": round(float(multiplier), 4)},
            description="Internal multiplier applied to compute estimated website demand.",
            updated_by=actor_user_id,
        )
        db.add(row)
    else:
        row.value_json = {"multiplier": round(float(multiplier), 4)}
        row.updated_by = actor_user_id
    db.flush()
    return row


def compute_website_demand(
    search_volume_min: int | None,
    search_volume_max: int | None,
    *,
    multiplier: float,
    method_version: str = "v1.0",
) -> DemandEstimate:
    """Compute Estimated Website Demand from verified search volume ranges.

    Formula:
        website_demand = round(search_volume * multiplier)
    Returns ``None`` bounds whenever input search volume is unavailable so no
    demand number is ever fabricated.
    """
    wd_min = (
        round(search_volume_min * multiplier)
        if search_volume_min is not None and search_volume_min >= 0
        else None
    )
    wd_max = (
        round(search_volume_max * multiplier)
        if search_volume_max is not None and search_volume_max >= 0
        else None
    )
    if wd_min is not None and wd_max is not None and wd_max < wd_min:
        wd_max = wd_min
    return DemandEstimate(
        search_volume_min=search_volume_min,
        search_volume_max=search_volume_max,
        website_demand_min=wd_min,
        website_demand_max=wd_max,
        estimation_method_version=method_version,
    )


def get_agency_branding(db: Session) -> dict[str, Any]:
    """Return configurable agency branding metadata for PDF reports."""
    row = db.scalar(
        select(SystemSetting).where(SystemSetting.key == AGENCY_BRANDING_SETTING_KEY)
    )
    defaults: dict[str, Any] = {
        "agency_name": "AdoxMedia",
        "product_name": "LOCAL FALCON V3",
        "tagline": "Discover Local Demand. Win More Business.",
        "contact_email": None,
        "website": None,
        "disclaimer": (
            "Search volume and website demand ranges are estimates derived only from "
            "available verified data sources. When provider data is unavailable, values "
            "are intentionally omitted rather than fabricated."
        ),
    }
    if row is not None and isinstance(row.value_json, dict):
        return {**defaults, **row.value_json}
    return defaults
