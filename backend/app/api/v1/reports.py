"""PDF report generation, listing, and secure ownership-checked download endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, verify_csrf_for_cookie_request
from app.core.audit import record_audit_event
from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.competitor import Competitor
from app.models.report import Report
from app.models.search_metric import SearchMetric
from app.models.search_query import SearchQuery
from app.models.user import User
from app.services.demand_service import get_agency_branding
from app.services.report_service import generate_search_report_pdf, save_report_pdf

router = APIRouter(prefix="/reports", tags=["Reports"])


class CreateReportRequest(BaseModel):
    search_id: UUID
    title: str | None = Field(default=None, max_length=240)
    language: Literal["en", "hi"] = "en"


def _serialize_report(report: Report) -> dict[str, Any]:
    return {
        "id": str(report.id),
        "search_id": str(report.search_id) if report.search_id else None,
        "title": report.title,
        "language": report.language,
        "report_format": report.report_format,
        "status": report.status,
        "download_url": f"/api/v1/reports/{report.id}/download"
        if report.status == "ready"
        else None,
        "created_at": report.created_at.isoformat(),
    }


@router.get("", summary="List reports owned by the authenticated user")
def list_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = list(
        db.scalars(
            select(Report)
            .where(Report.user_id == current_user.id)
            .order_by(Report.created_at.desc())
        ).all()
    )
    return {"items": [_serialize_report(r) for r in rows], "total": len(rows)}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Generate a branded PDF report")
def create_report(
    payload: CreateReportRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    verify_csrf_for_cookie_request(request, settings)

    search = db.scalar(
        select(SearchQuery)
        .options(joinedload(SearchQuery.location))
        .where(SearchQuery.id == payload.search_id, SearchQuery.user_id == current_user.id)
    )
    if search is None:
        raise NotFoundError(code="SEARCH_NOT_FOUND", message="Search request not found.")

    metrics = list(
        db.scalars(
            select(SearchMetric).where(SearchMetric.search_id == search.id)
        ).all()
    )
    competitors = list(
        db.scalars(
            select(Competitor)
            .where(Competitor.search_id == search.id)
            .order_by(Competitor.business_name.asc())
        ).all()
    )
    branding = get_agency_branding(db)
    report_id = uuid4()

    pdf_bytes = generate_search_report_pdf(
        search=search,
        metrics=metrics,
        competitors=competitors,
        branding=branding,
        language=payload.language,
    )
    filename = save_report_pdf(settings.REPORTS_DIR, report_id, pdf_bytes)

    report = Report(
        id=report_id,
        user_id=current_user.id,
        search_id=search.id,
        title=payload.title or f"{search.keyword} — Local Intelligence Report",
        language=payload.language,
        report_format="pdf",
        status="ready",
        file_reference=filename,
        metadata_json={"competitors_count": len(competitors), "metrics_count": len(metrics)},
    )
    db.add(report)
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="report.generated",
        target_type="report",
        target_id=str(report.id),
    )
    db.commit()
    db.refresh(report)
    return _serialize_report(report)


@router.get("/{report_id}/download", summary="Download an owned PDF report securely")
def download_report(
    report_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    report = db.scalar(
        select(Report).where(Report.id == report_id, Report.user_id == current_user.id)
    )
    if report is None or not report.file_reference:
        raise NotFoundError(code="REPORT_NOT_FOUND", message="Report not found.")

    base = Path(settings.REPORTS_DIR).resolve()
    target = (base / report.file_reference).resolve()
    if base not in target.parents:
        raise NotFoundError(code="REPORT_FILE_MISSING", message="Report file is unavailable.")

    if target.is_file():
        pdf_bytes = target.read_bytes()
    else:
        # Ephemeral-disk safety (e.g., Render Free spin-down/redeploy):
        # Safely re-render from persisted DB records when the original search exists.
        if report.search_id is None:
            raise NotFoundError(
                code="REPORT_FILE_MISSING",
                message="Report file is unavailable and no linked search exists.",
            )
        search = db.scalar(
            select(SearchQuery)
            .options(joinedload(SearchQuery.location))
            .where(
                SearchQuery.id == report.search_id,
                SearchQuery.user_id == current_user.id,
            )
        )
        if search is None:
            raise NotFoundError(
                code="REPORT_FILE_MISSING",
                message="Report file is unavailable.",
            )
        metrics = list(
            db.scalars(
                select(SearchMetric).where(SearchMetric.search_id == search.id)
            ).all()
        )
        competitors = list(
            db.scalars(
                select(Competitor)
                .where(Competitor.search_id == search.id)
                .order_by(Competitor.business_name.asc())
            ).all()
        )
        branding = get_agency_branding(db)
        pdf_bytes = generate_search_report_pdf(
            search=search,
            metrics=metrics,
            competitors=competitors,
            branding=branding,
            language=report.language,
        )
        try:
            save_report_pdf(settings.REPORTS_DIR, report.id, pdf_bytes)
        except OSError:
            pass

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="local-falcon-report-{report.id}.pdf"'
        },
    )
