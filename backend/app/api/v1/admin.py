"""RBAC-protected Admin endpoints under /api/v1/admin (strictly require role='admin')."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles, verify_csrf_for_cookie_request
from app.core.audit import record_audit_event
from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.lead import Lead
from app.models.report import Report
from app.models.search_query import SearchQuery
from app.models.system_setting import SystemSetting
from app.models.user import User
from app.providers.registry import get_provider_registry
from app.services.demand_service import (
    AGENCY_BRANDING_SETTING_KEY,
    get_agency_branding,
    get_demand_multiplier,
    set_demand_multiplier,
)
from app.schemas.market_opportunity import (
    MarketScenarioSettings,
    MarketScenarioSettingsUpdate,
)
from app.services.market_opportunity_service import (
    MARKET_SCENARIOS_SETTING_KEY,
    get_market_scenario_settings,
    save_market_scenario_settings,
)

router = APIRouter(prefix="/admin", tags=["Admin"])


class UpdateUserRequest(BaseModel):
    role: Literal["admin", "manager", "member", "viewer"] | None = None
    is_active: bool | None = None


class UpdateDemandMultiplierRequest(BaseModel):
    multiplier: float = Field(..., gt=0.0, le=1.0)


class UpdateBrandingRequest(BaseModel):
    agency_name: str = Field(..., min_length=1, max_length=120)
    product_name: str = Field(default="LOCAL FALCON V3", min_length=1, max_length=120)
    tagline: str = Field(default="Discover Local Demand. Win More Business.", max_length=200)
    contact_email: str | None = Field(default=None, max_length=200)
    website: str | None = Field(default=None, max_length=240)
    disclaimer: str = Field(..., min_length=10, max_length=1000)


@router.get("/overview", summary="Admin platform summary metrics")
def admin_overview(
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    return {
        "users_total": int(db.scalar(select(func.count(User.id))) or 0),
        "searches_total": int(db.scalar(select(func.count(SearchQuery.id))) or 0),
        "leads_total": int(db.scalar(select(func.count(Lead.id))) or 0),
        "reports_total": int(db.scalar(select(func.count(Report.id))) or 0),
        "audit_events_total": int(db.scalar(select(func.count(AuditLog.id))) or 0),
        "demand_multiplier": get_demand_multiplier(db, settings),
    }


@router.get("/users", summary="List workspace users (admin only)")
def admin_list_users(
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = list(db.scalars(select(User).order_by(User.created_at.desc())).all())
    return {
        "items": [
            {
                "id": str(u.id),
                "name": u.name,
                "email": u.email,
                "role": u.role,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat(),
            }
            for u in rows
        ]
    }


@router.patch("/users/{user_id}", summary="Update user role or active status (admin only)")
def admin_update_user(
    user_id: UUID,
    payload: UpdateUserRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    verify_csrf_for_cookie_request(request, settings)
    target = db.get(User, user_id)
    if target is None:
        raise NotFoundError(code="USER_NOT_FOUND", message="User not found.")

    if payload.role is not None:
        target.role = payload.role
    if payload.is_active is not None:
        target.is_active = payload.is_active

    record_audit_event(
        db,
        actor_user_id=admin.id,
        action="admin.user_updated",
        target_type="user",
        target_id=str(target.id),
        details=payload.model_dump(exclude_none=True),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(target)
    return {
        "id": str(target.id),
        "name": target.name,
        "email": target.email,
        "role": target.role,
        "is_active": target.is_active,
    }


@router.get("/providers", summary="Inspect registered data providers (no secrets exposed)")
def admin_list_providers(
    _admin: User = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    registry = get_provider_registry(settings)
    return {
        "items": [
            {
                "provider_id": p.provider_id,
                "category": p.category,
                "configured": p.configured,
                "enabled": p.enabled,
                "attribution": p.attribution,
                "pricing_model": p.pricing_model,
                "india_coverage": p.india_coverage,
                "notes": p.notes,
            }
            for p in registry.all_health()
        ]
    }


@router.post(
    "/providers/{provider_id}/test",
    summary="Run a safe, zero-cost provider readiness/connection check (admin only)",
)
def admin_test_provider(
    provider_id: str,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Never calls paid DataForSEO endpoints; validates credentials presence only."""
    verify_csrf_for_cookie_request(request, settings)
    registry = get_provider_registry(settings)
    known = {p.provider_id: p for p in registry.all_health()}
    if provider_id not in known:
        raise NotFoundError(code="PROVIDER_NOT_FOUND", message="Unknown provider ID.")

    status_result = "unavailable"
    message = ""
    if provider_id == "dataforseo_keywords":
        if settings.is_dataforseo_configured:
            status_result = "credentials_present"
            message = (
                "Credentials configured in environment. Live paid API probe skipped "
                "to avoid unintended charges."
            )
        else:
            status_result = "missing_credentials"
            message = (
                "DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD are not set. "
                "Keyword demand metrics remain intentionally empty."
            )
    elif provider_id == "osm_nominatim":
        matches = registry.geocoding_provider.search("New Delhi, India", limit=1)
        if matches:
            status_result = "connected"
            message = f"Live geocoding reachable (sample: {matches[0].label[:80]})."
        else:
            status_result = "unreachable"
            message = "Nominatim returned no results or could not be reached."
    elif provider_id == "osm_overpass":
        import httpx

        try:
            with httpx.Client(
                timeout=6.0,
                headers={"User-Agent": settings.PROVIDER_USER_AGENT},
            ) as client:
                resp = client.get("https://overpass-api.de/api/status")
            if resp.status_code == 200:
                status_result = "connected"
                message = "Overpass public status endpoint returned HTTP 200."
            else:
                status_result = "degraded"
                message = f"Overpass status returned HTTP {resp.status_code}."
        except httpx.HTTPError as exc:
            status_result = "unreachable"
            message = f"Overpass unreachable ({type(exc).__name__})."
    elif provider_id == "http_website_analyzer":
        status_result = "ready"
        message = (
            "Internal HTTP website analyzer ready (SSRF IP guards and robots.txt "
            "compliance enabled)."
        )

    return {
        "provider_id": provider_id,
        "status": status_result,
        "message": message,
        "configured": known[provider_id].configured,
    }


@router.get("/settings/demand", summary="Read internal demand estimation multiplier (admin only)")
def admin_get_demand_settings(
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    return {
        "multiplier": get_demand_multiplier(db, settings),
        "estimation_method_version": settings.ESTIMATION_METHOD_VERSION,
        "branding": get_agency_branding(db),
    }


@router.put("/settings/demand", summary="Update demand estimation multiplier (admin only)")
def admin_update_demand_settings(
    payload: UpdateDemandMultiplierRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    verify_csrf_for_cookie_request(request, settings)
    previous = get_demand_multiplier(db, settings)
    set_demand_multiplier(db, multiplier=payload.multiplier, actor_user_id=admin.id)
    record_audit_event(
        db,
        actor_user_id=admin.id,
        action="admin.demand_multiplier_updated",
        target_type="system_setting",
        target_id="demand_estimation_multiplier",
        details={"previous": previous, "new": round(payload.multiplier, 4)},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"multiplier": get_demand_multiplier(db, settings)}


@router.put("/settings/branding", summary="Update agency report branding (admin only)")
def admin_update_branding(
    payload: UpdateBrandingRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    verify_csrf_for_cookie_request(request, settings)
    row = db.scalar(
        select(SystemSetting).where(SystemSetting.key == AGENCY_BRANDING_SETTING_KEY)
    )
    if row is None:
        row = SystemSetting(
            key=AGENCY_BRANDING_SETTING_KEY,
            value_json=payload.model_dump(),
            description="Configurable agency branding metadata for PDF reports.",
            updated_by=admin.id,
        )
        db.add(row)
    else:
        row.value_json = payload.model_dump()
        row.updated_by = admin.id

    record_audit_event(
        db,
        actor_user_id=admin.id,
        action="admin.branding_updated",
        target_type="system_setting",
        target_id=AGENCY_BRANDING_SETTING_KEY,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"branding": get_agency_branding(db)}


@router.get("/settings/market-scenarios", summary="Read global market illustrative scenario settings (admin only)")
def admin_get_market_scenarios(
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> MarketScenarioSettings:
    return get_market_scenario_settings(db)


@router.put("/settings/market-scenarios", summary="Update India baseline volume & market scenario settings (admin only)")
def admin_update_market_scenarios(
    payload: MarketScenarioSettingsUpdate,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MarketScenarioSettings:
    verify_csrf_for_cookie_request(request, settings)
    updated = save_market_scenario_settings(
        db,
        payload=payload,
        actor_user_id=admin.id,
    )
    record_audit_event(
        db,
        actor_user_id=admin.id,
        action="admin.market_scenarios_updated",
        target_type="system_setting",
        target_id=MARKET_SCENARIOS_SETTING_KEY,
        details={
            "illustrative_scenarios_enabled": updated.illustrative_scenarios_enabled,
            "india_general_search": [
                updated.india_general_search_min,
                updated.india_general_search_max,
            ],
            "india_general_intent": [
                updated.india_general_intent_min,
                updated.india_general_intent_max,
            ],
            "india_b2b_search": [
                updated.india_b2b_search_min,
                updated.india_b2b_search_max,
            ],
            "india_b2b_intent": [
                updated.india_b2b_intent_min,
                updated.india_b2b_intent_max,
            ],
            "lost_opportunity_share_pct": [
                updated.lost_opportunity_share_pct_min,
                updated.lost_opportunity_share_pct_max,
            ],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return updated


@router.get("/audit-logs", summary="View recent security and admin audit events (admin only)")
def admin_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = list(
        db.scalars(
            select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
        ).all()
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "actor_user_id": str(r.actor_user_id) if r.actor_user_id else None,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "details": r.details_json,
                "ip_address": r.ip_address,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
