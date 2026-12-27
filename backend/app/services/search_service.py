"""Search request persistence, real provider execution, and ownership-scoped queries."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import math
from uuid import UUID

from geoalchemy2.elements import WKTElement
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError
from app.db.base import DEFAULT_WGS84_SRID
from app.models.competitor import Competitor
from app.models.location import Location
from app.models.search_metric import SearchMetric
from app.models.search_query import SearchQuery
from app.providers.registry import ProviderRegistry, get_provider_registry
from app.schemas.search import (
    CompetitorResponse,
    CreateSearchRequest,
    LocationSummary,
    SearchHistoryResponse,
    SearchMetricPublic,
    SearchResponse,
    SearchResultsResponse,
)
from app.services.classification_service import (
    classify_business_type,
    normalize_keyword,
    suggest_related_keywords,
)
from app.services.demand_service import compute_website_demand, get_demand_multiplier

logger = logging.getLogger(__name__)

PENDING_PROVIDER_MESSAGE = (
    "Search request created. Ready to run local business discovery."
)

KEYWORD_PROVIDER_NOT_CONFIGURED_MESSAGE = "Keyword volume provider not configured"

ADMIN_BOUNDARY_UNAVAILABLE_MESSAGE = (
    "Administrative boundary polygon data is not loaded for this area yet. "
    "Use Radius targeting (1–100 km) to discover local businesses without circular approximation."
)


def _compact_stage(prefix: str, detail: str | None) -> str:
    if not detail:
        return prefix[:80]
    sanitized = "".join(
        ch if ch.isalnum() or ch in ("_", "-", ".", ",", " ") else "_" for ch in detail
    )
    sanitized = "_".join(sanitized.split())
    return f"{prefix}:{sanitized}"[:80]


def _extract_stage_detail(stage: str | None, prefix: str) -> str | None:
    if not stage or not stage.startswith(f"{prefix}:"):
        return None
    detail = stage.split(":", 1)[1].strip()
    return detail.replace("_", " ") if detail else None


def _to_location_summary(location: Location | None) -> LocationSummary | None:
    if location is None:
        return None
    return LocationSummary(
        id=location.id,
        name=location.name,
        location_type=location.location_type,
        latitude=location.latitude,
        longitude=location.longitude,
        has_boundary_geometry=location.boundary_geometry is not None,
        data_source=location.data_source,
    )


def serialize_metric_public(metric: SearchMetric) -> SearchMetricPublic:
    return SearchMetricPublic(
        id=metric.id,
        search_id=metric.search_id,
        provider=metric.provider,
        source_period=metric.source_period,
        search_volume_min=metric.search_volume_min,
        search_volume_max=metric.search_volume_max,
        website_demand_min=metric.website_demand_min,
        website_demand_max=metric.website_demand_max,
        confidence=metric.confidence,
        estimation_method_version=metric.estimation_method_version,
        geographic_coverage=metric.geographic_coverage,
        fetched_at=metric.fetched_at,
    )


def serialize_competitor(comp: Competitor) -> CompetitorResponse:
    return CompetitorResponse(
        id=comp.id,
        search_id=comp.search_id,
        business_name=comp.business_name,
        category=comp.category,
        address=comp.address,
        city=comp.city,
        district=comp.district,
        state=comp.state,
        phone=comp.phone,
        email=comp.email,
        website_url=comp.website_url,
        latitude=comp.latitude,
        longitude=comp.longitude,
        source=comp.source,
        source_record_id=comp.source_record_id,
        website_status=comp.website_status,
        website_status_label=comp.website_status_label,
        opportunity_classification=comp.opportunity_classification,
        website_analysis=comp.website_analysis,
        last_verified_at=comp.last_verified_at,
        created_at=comp.created_at,
    )


def serialize_search(
    record: SearchQuery,
    *,
    competitors_count: int = 0,
    metrics_available: bool = False,
    keyword_provider_configured: bool | None = None,
    keyword_provider_error: str | None = None,
    discovery_error: str | None = None,
) -> SearchResponse:
    if keyword_provider_configured is None:
        keyword_provider_configured = get_settings().is_dataforseo_configured

    if metrics_available:
        kw_status = "configured"
        kw_msg: str | None = None
    elif not keyword_provider_configured:
        kw_status = "not_configured"
        kw_msg = KEYWORD_PROVIDER_NOT_CONFIGURED_MESSAGE
    elif keyword_provider_error:
        kw_status = "error"
        kw_msg = keyword_provider_error
    else:
        kw_status = "configured"
        kw_msg = "Keyword volume provider returned no metrics for this keyword and location."

    stage_failure_detail = _extract_stage_detail(record.progress_stage, "discovery_failed")
    effective_discovery_err = discovery_error or stage_failure_detail
    discovery_msg: str | None = None

    if record.status in ("pending", "queued", "running"):
        provider_status = "unavailable"
        msg = (
            "Search analysis is currently running."
            if record.status == "running"
            else "Search queued for analysis."
            if record.status == "queued"
            else PENDING_PROVIDER_MESSAGE
        )
    elif record.status == "failed":
        provider_status = "unavailable"
        if effective_discovery_err:
            discovery_msg = f"Business discovery failed: {effective_discovery_err}."
        else:
            discovery_msg = "Business discovery failed. Please retry in a moment."
        msg = (
            f"{discovery_msg} {kw_msg}."
            if kw_msg and kw_status == "not_configured"
            else discovery_msg
        )
    elif record.progress_stage == "boundary_gis_unavailable":
        provider_status = "partial" if metrics_available else "unavailable"
        discovery_msg = ADMIN_BOUNDARY_UNAVAILABLE_MESSAGE
        msg = (
            f"{ADMIN_BOUNDARY_UNAVAILABLE_MESSAGE} {kw_msg}."
            if kw_msg and kw_status == "not_configured"
            else ADMIN_BOUNDARY_UNAVAILABLE_MESSAGE
        )
    elif metrics_available and competitors_count > 0:
        provider_status = "available"
        msg = f"Found {competitors_count} businesses and keyword demand metrics."
    elif competitors_count > 0:
        provider_status = "partial"
        if kw_status == "not_configured":
            msg = (
                f"Found {competitors_count} real businesses from OpenStreetMap. "
                f"{KEYWORD_PROVIDER_NOT_CONFIGURED_MESSAGE}."
            )
        else:
            msg = (
                f"Found {competitors_count} real businesses from OpenStreetMap. "
                f"{kw_msg or 'Keyword volume data unavailable for this query.'}"
            )
    elif metrics_available:
        provider_status = "partial"
        discovery_msg = "No matching businesses found in OpenStreetMap for this query and area."
        msg = f"Demand metrics retrieved. {discovery_msg}"
    elif record.status == "completed":
        provider_status = "partial"
        discovery_msg = "No matching businesses found in OpenStreetMap for this keyword and area."
        msg = (
            f"{discovery_msg} {KEYWORD_PROVIDER_NOT_CONFIGURED_MESSAGE}."
            if kw_status == "not_configured"
            else f"{discovery_msg} {kw_msg or ''}".strip()
        )
    else:
        provider_status = "unavailable"
        msg = PENDING_PROVIDER_MESSAGE

    return SearchResponse(
        id=record.id,
        user_id=record.user_id,
        keyword=record.keyword,
        normalized_keyword=record.normalized_keyword,
        related_keywords=list(record.related_keywords or []),
        category=record.category,
        business_type=record.business_type,
        classified_business_type=record.classified_business_type,
        targeting_mode=record.targeting_mode,
        location_id=record.location_id,
        location=_to_location_summary(record.location),
        latitude=record.latitude,
        longitude=record.longitude,
        radius_km=record.radius_km,
        language=record.language,
        status=record.status,
        progress_percent=record.progress_percent,
        progress_stage=record.progress_stage,
        provider_status=provider_status,
        status_message=msg,
        keyword_provider_status=kw_status,
        keyword_provider_message=kw_msg,
        discovery_provider_message=discovery_msg,
        metrics_available=metrics_available,
        competitors_count=competitors_count,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _counts_for_search(db: Session, search_id: UUID) -> tuple[int, bool]:
    comp_count = int(
        db.scalar(
            select(func.count(Competitor.id)).where(Competitor.search_id == search_id)
        )
        or 0
    )
    has_metrics = bool(
        db.scalar(
            select(func.count(SearchMetric.id)).where(
                SearchMetric.search_id == search_id,
                SearchMetric.search_volume_min.is_not(None),
            )
        )
    )
    return comp_count, has_metrics


def _resolve_administrative_location(
    db: Session,
    *,
    payload: CreateSearchRequest,
) -> Location:
    if payload.location_id is not None:
        location = db.get(Location, payload.location_id)
        if location is None:
            raise NotFoundError(
                code="LOCATION_NOT_FOUND",
                message="Referenced administrative location was not found.",
            )
        return location

    assert payload.location_name is not None and payload.location_type is not None
    normalized = normalize_keyword(payload.location_name)

    existing = db.scalar(
        select(Location)
        .where(
            Location.normalized_name == normalized,
            Location.location_type == payload.location_type,
        )
        .order_by(
            Location.boundary_geometry.is_(None).asc(),
            Location.parent_location_id.is_(None).asc(),
        )
        .limit(1)
    )
    if existing is not None:
        return existing

    location = Location(
        name=payload.location_name,
        normalized_name=normalized,
        location_type=payload.location_type,
        latitude=payload.latitude,
        longitude=payload.longitude,
        boundary_geometry=None,
        data_source="user_input_pending_gis",
    )
    db.add(location)
    db.flush()
    return location


def create_search(
    db: Session,
    *,
    user_id: UUID,
    payload: CreateSearchRequest,
) -> SearchResponse:
    """Persist a validated search request with keyword normalization and B2B/B2C classification."""
    location: Location | None = None
    location_id: UUID | None = None

    if payload.targeting_mode == "administrative":
        location = _resolve_administrative_location(db, payload=payload)
        location_id = location.id
    elif payload.location_id is not None:
        location = db.get(Location, payload.location_id)
        if location is None:
            raise NotFoundError(
                code="LOCATION_NOT_FOUND",
                message="Referenced location was not found.",
            )
        location_id = location.id

    classified = classify_business_type(payload.keyword, payload.business_type)
    related = suggest_related_keywords(payload.keyword, payload.language)

    record = SearchQuery(
        user_id=user_id,
        keyword=payload.keyword,
        normalized_keyword=normalize_keyword(payload.keyword),
        related_keywords=related,
        category=payload.category,
        business_type=payload.business_type,
        classified_business_type=classified,
        targeting_mode=payload.targeting_mode,
        location_id=location_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        radius_km=payload.radius_km if payload.targeting_mode == "radius" else None,
        language=payload.language,
        status="pending",
        progress_percent=0,
        progress_stage="awaiting_analysis",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    if location is not None:
        record.location = location

    logger.info(
        "Created search request",
        extra={
            "search_id": str(record.id),
            "user_id": str(user_id),
            "targeting_mode": record.targeting_mode,
            "classified_business_type": classified,
        },
    )
    return serialize_search(record, competitors_count=0, metrics_available=False)


def run_search_analysis(
    db: Session,
    *,
    search_id: UUID,
    user_id: UUID,
    analyze_websites: bool = True,
    max_businesses: int = 30,
    max_website_checks: int = 8,
    settings: Settings | None = None,
    registry: ProviderRegistry | None = None,
) -> SearchResponse:
    """Execute real configured providers for an owned search request.

    - Uses DataForSEO ONLY if credentials are configured (never fabricates volume).
    - Uses OSM Overpass for real radius business discovery (ODbL attributed).
    - Runs robots.txt-compliant, SSRF-guarded website analysis on up to
      ``max_website_checks`` discovered listings.
    """
    cfg = settings or get_settings()
    providers = registry or get_provider_registry(cfg)

    record = db.scalar(
        select(SearchQuery)
        .options(joinedload(SearchQuery.location))
        .where(SearchQuery.id == search_id, SearchQuery.user_id == user_id)
    )
    if record is None:
        raise NotFoundError(code="SEARCH_NOT_FOUND", message="Search request not found.")

    record.status = "running"
    record.progress_percent = 15
    record.progress_stage = "querying_providers"
    db.commit()

    # 1. Keyword Demand (DataForSEO if configured — never fabricated)
    has_metrics = False
    keyword_error: str | None = None
    kw_health = providers.keyword_provider.health()
    kw_configured = (
        bool(kw_health.configured) if kw_health is not None else cfg.is_dataforseo_configured
    )
    should_query_kw = True if kw_health is None else kw_configured

    loc_name = (
        record.location.name
        if record.location is not None
        else "India"
    )
    if should_query_kw:
        try:
            metric_result = providers.keyword_provider.fetch_metrics(
                record.keyword,
                location_name=loc_name,
                language=record.language,
            )
            if kw_health is None and metric_result is not None:
                kw_configured = True
        except Exception as exc:
            metric_result = None
            keyword_error = f"Keyword volume provider error ({type(exc).__name__})."
            logger.warning("Keyword provider error for search %s: %s", record.id, type(exc).__name__)
    else:
        metric_result = None

    if metric_result is not None and metric_result.search_volume_min is not None:
        multiplier = get_demand_multiplier(db, cfg)
        estimate = compute_website_demand(
            metric_result.search_volume_min,
            metric_result.search_volume_max,
            multiplier=multiplier,
            method_version=cfg.ESTIMATION_METHOD_VERSION,
        )
        db.add(
            SearchMetric(
                search_id=record.id,
                provider=metric_result.provider_id,
                source_period=metric_result.source_period,
                search_volume_min=estimate.search_volume_min,
                search_volume_max=estimate.search_volume_max,
                website_demand_min=estimate.website_demand_min,
                website_demand_max=estimate.website_demand_max,
                confidence=metric_result.confidence,
                estimation_method_version=estimate.estimation_method_version,
                geographic_coverage=metric_result.geographic_coverage,
            )
        )
        has_metrics = True

    record.progress_percent = 45
    record.progress_stage = "discovering_businesses"
    db.commit()

    # 2. Business Discovery (runs independently from keyword volume provider!)
    existing_source_ids = set(
        db.scalars(
            select(Competitor.source_record_id).where(
                Competitor.search_id == record.id,
                Competitor.source_record_id.is_not(None),
            )
        ).all()
    )

    website_checks_done = 0
    discovery_error: str | None = None
    admin_boundary_missing = False

    if (
        record.targeting_mode == "radius"
        and record.latitude is not None
        and record.longitude is not None
        and record.radius_km is not None
    ):
        try:
            discovered = providers.discovery_provider.discover_radius(
                record.keyword,
                latitude=record.latitude,
                longitude=record.longitude,
                radius_km=record.radius_km,
                limit=max_businesses,
            )
            now = datetime.now(timezone.utc)
            for item in discovered:
                if item.source_record_id and item.source_record_id in existing_source_ids:
                    continue

                if item.website_url and analyze_websites and website_checks_done < max_website_checks:
                    try:
                        analysis = providers.website_analyzer.analyze(item.website_url)
                        website_checks_done += 1
                        w_code = analysis.website_status_code
                        w_label = analysis.website_status_label
                        opp_cls = analysis.opportunity_classification
                        analysis_json = {
                            "reachable": analysis.reachable,
                            "http_status": analysis.http_status,
                            "has_ssl": analysis.has_ssl,
                            "mobile_viewport": analysis.mobile_viewport,
                            "load_time_ms": analysis.load_time_ms,
                            "title": analysis.title,
                            "meta_description": analysis.meta_description,
                            "has_contact_info": analysis.has_contact_info,
                            "has_whatsapp_link": analysis.has_whatsapp_link,
                            "has_enquiry_form": analysis.has_enquiry_form,
                            "has_product_or_service_info": analysis.has_product_or_service_info,
                            "issues": analysis.issues,
                            "robots_allowed": analysis.robots_allowed,
                        }
                        verified_at = now
                    except Exception as exc:
                        logger.warning(
                            "Website analysis skipped for listing (%s)", type(exc).__name__
                        )
                        w_code = "unknown"
                        w_label = "Not Verified"
                        opp_cls = "Not Verified"
                        analysis_json = {
                            "issues": ["Website verification encountered an unexpected error."]
                        }
                        verified_at = now
                elif not item.website_url:
                    w_code = "no_website"
                    w_label = "Website Not Found in Available Data"
                    opp_cls = "Website Missing in Available Data"
                    analysis_json = {
                        "issues": ["No public website URL found in available listing data."]
                    }
                    verified_at = now
                else:
                    w_code = "unknown"
                    w_label = "Not Verified"
                    opp_cls = "Not Verified"
                    analysis_json = None
                    verified_at = None

                point = (
                    WKTElement(
                        f"POINT({item.longitude} {item.latitude})",
                        srid=DEFAULT_WGS84_SRID,
                    )
                    if item.latitude is not None and item.longitude is not None
                    else None
                )
                db.add(
                    Competitor(
                        search_id=record.id,
                        business_name=item.business_name,
                        category=item.category,
                        address=item.address,
                        city=item.city,
                        district=item.district,
                        state=item.state,
                        phone=item.phone,
                        email=item.email,
                        website_url=item.website_url,
                        latitude=item.latitude,
                        longitude=item.longitude,
                        location_point=point,
                        source=item.source,
                        source_record_id=item.source_record_id,
                        website_status=w_code,
                        website_status_label=w_label,
                        opportunity_classification=opp_cls,
                        website_analysis=analysis_json,
                        last_verified_at=verified_at,
                    )
                )
                if item.source_record_id:
                    existing_source_ids.add(item.source_record_id)
        except Exception as exc:
            discovery_error = str(exc) or f"Discovery failed ({type(exc).__name__})"
            logger.warning("Discovery failed for search %s: %s", record.id, discovery_error)
    elif record.targeting_mode == "administrative":
        admin_boundary_missing = True

    comp_count_pre, metrics_ok_pre = _counts_for_search(db, record.id)
    if discovery_error and not has_metrics and not metrics_ok_pre and comp_count_pre == 0:
        record.status = "failed"
        record.progress_percent = 100
        record.progress_stage = _compact_stage("discovery_failed", discovery_error)
    elif admin_boundary_missing and comp_count_pre == 0:
        record.status = "completed"
        record.progress_percent = 100
        record.progress_stage = "boundary_gis_unavailable"
    else:
        record.status = "completed"
        record.progress_percent = 100
        record.progress_stage = "completed"
    db.commit()
    db.refresh(record)

    comp_count, metrics_ok = _counts_for_search(db, record.id)
    return serialize_search(
        record,
        competitors_count=comp_count,
        metrics_available=metrics_ok or has_metrics,
        keyword_provider_configured=kw_configured,
        keyword_provider_error=keyword_error,
        discovery_error=discovery_error,
    )


def get_owned_search(
    db: Session,
    *,
    search_id: UUID,
    user_id: UUID,
) -> SearchResponse:
    """Retrieve a single search strictly owned by ``user_id``."""
    record = db.scalar(
        select(SearchQuery)
        .options(joinedload(SearchQuery.location))
        .where(SearchQuery.id == search_id, SearchQuery.user_id == user_id)
    )
    if record is None:
        raise NotFoundError(code="SEARCH_NOT_FOUND", message="Search request not found.")
    comp_count, has_metrics = _counts_for_search(db, record.id)
    return serialize_search(
        record,
        competitors_count=comp_count,
        metrics_available=has_metrics,
    )


def get_search_results(
    db: Session,
    *,
    search_id: UUID,
    user_id: UUID,
    page: int = 1,
    page_size: int = 20,
    opportunity_filter: str | None = None,
    website_status_filter: str | None = None,
    q: str | None = None,
) -> SearchResultsResponse:
    record = db.scalar(
        select(SearchQuery)
        .options(joinedload(SearchQuery.location))
        .where(SearchQuery.id == search_id, SearchQuery.user_id == user_id)
    )
    if record is None:
        raise NotFoundError(code="SEARCH_NOT_FOUND", message="Search request not found.")

    metrics_rows = list(
        db.scalars(
            select(SearchMetric)
            .where(SearchMetric.search_id == record.id)
            .order_by(SearchMetric.fetched_at.desc())
        ).all()
    )

    conditions = [Competitor.search_id == record.id]
    if opportunity_filter:
        conditions.append(Competitor.opportunity_classification == opportunity_filter)
    if website_status_filter:
        conditions.append(Competitor.website_status_label == website_status_filter)
    if q and q.strip():
        like_term = f"%{q.strip()}%"
        conditions.append(Competitor.business_name.ilike(like_term))

    total = int(db.scalar(select(func.count(Competitor.id)).where(*conditions)) or 0)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    rows = list(
        db.scalars(
            select(Competitor)
            .where(*conditions)
            .order_by(Competitor.business_name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )

    comp_count, has_metrics = _counts_for_search(db, record.id)
    return SearchResultsResponse(
        search=serialize_search(
            record,
            competitors_count=comp_count,
            metrics_available=has_metrics,
        ),
        metrics=[serialize_metric_public(m) for m in metrics_rows],
        competitors=[serialize_competitor(r) for r in rows],
        competitors_total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_search_history(
    db: Session,
    *,
    user_id: UUID,
    page: int,
    page_size: int,
    status_filter: str | None = None,
    targeting_mode: str | None = None,
) -> SearchHistoryResponse:
    """Return paginated search history strictly scoped to ``user_id``."""
    conditions = [SearchQuery.user_id == user_id]
    if status_filter is not None:
        conditions.append(SearchQuery.status == status_filter)
    if targeting_mode is not None:
        conditions.append(SearchQuery.targeting_mode == targeting_mode)

    total = int(db.scalar(select(func.count(SearchQuery.id)).where(*conditions)) or 0)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size

    rows = db.scalars(
        select(SearchQuery)
        .options(joinedload(SearchQuery.location))
        .where(*conditions)
        .order_by(SearchQuery.created_at.desc(), SearchQuery.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()

    items: list[SearchResponse] = []
    for row in rows:
        comp_count, has_metrics = _counts_for_search(db, row.id)
        items.append(
            serialize_search(
                row,
                competitors_count=comp_count,
                metrics_available=has_metrics,
            )
        )

    return SearchHistoryResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
