"""Search, Run Analysis, Results, and History API endpoints under /api/v1/search."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf_for_cookie_request
from app.core.cache import provider_cache
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.search_query import SearchQuery
from app.models.user import User
from app.schemas.search import (
    CreateSearchRequest,
    RunSearchRequest,
    SearchHistoryResponse,
    SearchResponse,
    SearchResultsResponse,
)
from app.services.search_service import (
    _counts_for_search,
    create_search,
    get_owned_search,
    get_search_results,
    list_search_history,
    run_search_analysis,
    serialize_search,
)

router = APIRouter(prefix="/search", tags=["Search"])


@router.post(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new local business intelligence search request",
)
def create_search_endpoint(
    payload: CreateSearchRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SearchResponse:
    verify_csrf_for_cookie_request(request, settings)
    return create_search(db, user_id=current_user.id, payload=payload)


@router.get(
    "/history",
    response_model=SearchHistoryResponse,
    summary="List paginated search history for the authenticated user",
)
def list_search_history_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: Literal[
        "pending", "queued", "running", "completed", "failed", "cancelled"
    ]
    | None = Query(default=None, alias="status"),
    targeting_mode: Literal["radius", "administrative"] | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchHistoryResponse:
    return list_search_history(
        db,
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        status_filter=status_filter,
        targeting_mode=targeting_mode,
    )


@router.get(
    "/{search_id}",
    response_model=SearchResponse,
    summary="Retrieve a search request owned by the authenticated user",
)
def get_search_endpoint(
    search_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponse:
    return get_owned_search(db, search_id=search_id, user_id=current_user.id)


@router.get(
    "/{search_id}/results",
    response_model=SearchResultsResponse,
    summary="Retrieve full search results (demand estimates, businesses, website opportunities)",
)
def get_search_results_endpoint(
    search_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    opportunity: str | None = Query(default=None),
    website_status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResultsResponse:
    return get_search_results(
        db,
        search_id=search_id,
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        opportunity_filter=opportunity,
        website_status_filter=website_status,
        q=q,
    )


@router.post(
    "/{search_id}/run",
    response_model=SearchResponse,
    summary="Run real configured providers (sync in local dev, or Celery worker when async_mode=true and Redis is healthy)",
)
def run_search_endpoint(
    search_id: UUID,
    request: Request,
    payload: RunSearchRequest = RunSearchRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SearchResponse:
    verify_csrf_for_cookie_request(request, settings)

    # Dispatch asynchronously via Celery only when Redis broker is genuinely reachable.
    if payload.async_mode and settings.REDIS_URL and provider_cache.health().get("connected"):
        from sqlalchemy import select

        record = db.scalar(
            select(SearchQuery).where(
                SearchQuery.id == search_id, SearchQuery.user_id == current_user.id
            )
        )
        if record is None:
            from app.core.errors import NotFoundError

            raise NotFoundError(code="SEARCH_NOT_FOUND", message="Search request not found.")
        record.status = "queued"
        record.progress_percent = 5
        record.progress_stage = "queued_for_worker"
        db.commit()
        db.refresh(record)

        from app.worker.tasks import run_search_analysis_task

        run_search_analysis_task.delay(
            str(search_id),
            str(current_user.id),
            payload.analyze_websites,
            payload.max_businesses,
            payload.max_website_checks,
        )
        comp_cnt, has_metrics = _counts_for_search(db, record.id)
        return serialize_search(
            record,
            competitors_count=comp_cnt,
            metrics_available=has_metrics,
        )

    return run_search_analysis(
        db,
        search_id=search_id,
        user_id=current_user.id,
        analyze_websites=payload.analyze_websites,
        max_businesses=payload.max_businesses,
        max_website_checks=payload.max_website_checks,
        settings=settings,
    )
