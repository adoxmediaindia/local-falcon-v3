"""Idempotent Celery tasks for long-running search discovery and website analysis."""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.models.search_query import SearchQuery
from app.services.search_service import run_search_analysis
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def _mark_search_failed(search_id: str, stage: str) -> None:
    settings = get_settings()
    engine = get_engine(settings)
    if engine is None:
        return
    try:
        with Session(engine) as db:
            row = db.scalar(
                select(SearchQuery).where(SearchQuery.id == UUID(search_id))
            )
            if row is not None and row.status != "completed":
                row.status = "failed"
                row.progress_stage = stage[:120]
                db.commit()
    except Exception as exc:  # pragma: no cover - defensive failure guard
        logger.error("Failed to persist failure state for search %s: %s", search_id, exc)


@celery_app.task(
    name="local_falcon_v3.run_search_analysis",
    bind=True,
    max_retries=2,
    default_retry_delay=15,
    autoretry_for=(),
)
def run_search_analysis_task(
    self,
    search_id: str,
    user_id: str,
    analyze_websites: bool = True,
    max_businesses: int = 30,
    max_website_checks: int = 8,
) -> dict[str, object]:
    """Execute discovery & website analysis asynchronously with strict idempotency.

    - Never marks a search ``completed`` before ``run_search_analysis`` finishes.
    - Reuses existing ``(search_id, source_record_id)`` deduplication inside
      ``run_search_analysis`` so task retries never duplicate competitors.
    """
    settings = get_settings()
    engine = get_engine(settings)
    if engine is None:
        _mark_search_failed(search_id, "database_unconfigured")
        raise RuntimeError("DATABASE_URL is not configured in worker.")

    try:
        with Session(engine) as db:
            result = run_search_analysis(
                db,
                search_id=UUID(search_id),
                user_id=UUID(user_id),
                analyze_websites=analyze_websites,
                max_businesses=max_businesses,
                max_website_checks=max_website_checks,
                settings=settings,
            )
        return {
            "search_id": str(result.id),
            "status": result.status,
            "competitors_count": result.competitors_count,
            "metrics_available": result.metrics_available,
        }
    except Exception as exc:
        if self.request.retries < self.max_retries:
            logger.warning(
                "Retrying search task %s (attempt %d/%d): %s",
                search_id,
                self.request.retries + 1,
                self.max_retries,
                type(exc).__name__,
            )
            raise self.retry(exc=exc, countdown=15 * (self.request.retries + 1))
        _mark_search_failed(search_id, f"failed:{type(exc).__name__}")
        raise
