"""CRM & Saved Prospects CRUD, activity history, duplicate checks, and CSV export."""

from __future__ import annotations

import csv
from datetime import datetime
from decimal import Decimal
from io import StringIO
import math
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf_for_cookie_request
from app.core.audit import record_audit_event
from app.core.config import Settings, get_settings
from app.core.errors import ConflictError, NotFoundError
from app.db.session import get_db
from app.models.competitor import Competitor
from app.models.constants import LEAD_ACTIVITY_TYPES, LEAD_STATUS_LABELS, LEAD_STATUSES
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.search_query import SearchQuery
from app.models.user import User

router = APIRouter(prefix="/leads", tags=["CRM"])

LeadStatusLiteral = Literal[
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
]


class LeadCreateRequest(BaseModel):
    competitor_id: UUID | None = None
    business_name: str = Field(..., min_length=1, max_length=240)
    contact_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = None
    website: str | None = Field(default=None, max_length=500)
    status: LeadStatusLiteral = "new_lead"
    notes: str | None = None
    follow_up_date: datetime | None = None
    deal_amount: Decimal | None = Field(default=None, ge=0)


class LeadUpdateRequest(BaseModel):
    business_name: str | None = Field(default=None, min_length=1, max_length=240)
    contact_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = None
    website: str | None = Field(default=None, max_length=500)
    status: LeadStatusLiteral | None = None
    notes: str | None = None
    follow_up_date: datetime | None = None
    deal_amount: Decimal | None = Field(default=None, ge=0)


class LeadActivityCreateRequest(BaseModel):
    activity_type: Literal[
        "status_change", "note", "call", "email", "meeting", "follow_up", "whatsapp", "system"
    ] = "note"
    note: str = Field(..., min_length=1, max_length=4000)
    scheduled_follow_up_at: datetime | None = None


def _csv_safe(value: Any) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def _serialize_lead(lead: Lead) -> dict[str, Any]:
    return {
        "id": str(lead.id),
        "user_id": str(lead.user_id),
        "competitor_id": str(lead.competitor_id) if lead.competitor_id else None,
        "business_name": lead.business_name,
        "contact_name": lead.contact_name,
        "phone": lead.phone,
        "email": lead.email,
        "address": lead.address,
        "website": lead.website,
        "status": lead.status,
        "status_label": LEAD_STATUS_LABELS.get(lead.status, lead.status),
        "notes": lead.notes,
        "follow_up_date": lead.follow_up_date.isoformat() if lead.follow_up_date else None,
        "deal_amount": float(lead.deal_amount) if lead.deal_amount is not None else None,
        "created_at": lead.created_at.isoformat(),
        "updated_at": lead.updated_at.isoformat(),
    }


def _find_uncertain_duplicates(
    db: Session,
    *,
    user_id: UUID,
    business_name: str,
    phone: str | None,
    email: str | None,
) -> list[dict[str, str]]:
    clauses = [func.lower(Lead.business_name) == business_name.strip().lower()]
    if phone and phone.strip():
        clauses.append(Lead.phone == phone.strip())
    if email and email.strip():
        clauses.append(func.lower(Lead.email) == email.strip().lower())
    matches = list(
        db.scalars(
            select(Lead)
            .where(Lead.user_id == user_id, or_(*clauses))
            .limit(5)
        ).all()
    )
    return [
        {"id": str(m.id), "business_name": m.business_name, "status": m.status}
        for m in matches
    ]


@router.get("/statuses", summary="List all 11 canonical CRM lead statuses and labels")
def list_lead_statuses() -> dict[str, Any]:
    return {
        "statuses": [
            {"value": key, "label": LEAD_STATUS_LABELS[key]} for key in LEAD_STATUSES
        ]
    }


@router.get("/export", summary="Export authenticated user's leads as CSV")
def export_leads_csv(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    conditions = [Lead.user_id == current_user.id]
    if status_filter and status_filter in LEAD_STATUSES:
        conditions.append(Lead.status == status_filter)
    rows = list(
        db.scalars(select(Lead).where(*conditions).order_by(Lead.created_at.desc())).all()
    )

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "ID",
            "Business Name",
            "Contact Name",
            "Phone",
            "Email",
            "Address",
            "Website",
            "Status",
            "Deal Amount",
            "Follow-up Date",
            "Notes",
            "Created At",
        ]
    )
    for lead in rows:
        writer.writerow(
            [
                _csv_safe(lead.id),
                _csv_safe(lead.business_name),
                _csv_safe(lead.contact_name),
                _csv_safe(lead.phone),
                _csv_safe(lead.email),
                _csv_safe(lead.address),
                _csv_safe(lead.website),
                _csv_safe(LEAD_STATUS_LABELS.get(lead.status, lead.status)),
                _csv_safe(lead.deal_amount),
                _csv_safe(lead.follow_up_date.isoformat() if lead.follow_up_date else ""),
                _csv_safe(lead.notes),
                _csv_safe(lead.created_at.isoformat()),
            ]
        )

    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="local-falcon-leads.csv"'},
    )


@router.get("", summary="List paginated CRM leads owned by the authenticated user")
def list_leads(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conditions = [Lead.user_id == current_user.id]
    if status_filter and status_filter in LEAD_STATUSES:
        conditions.append(Lead.status == status_filter)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                Lead.business_name.ilike(pattern),
                Lead.contact_name.ilike(pattern),
                Lead.phone.ilike(pattern),
                Lead.email.ilike(pattern),
            )
        )

    total = int(db.scalar(select(func.count(Lead.id)).where(*conditions)) or 0)
    rows = list(
        db.scalars(
            select(Lead)
            .where(*conditions)
            .order_by(Lead.updated_at.desc(), Lead.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return {
        "items": [_serialize_lead(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total > 0 else 0,
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a CRM lead")
def create_lead(
    payload: LeadCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    verify_csrf_for_cookie_request(request, settings)

    # Validate competitor ownership if linked
    if payload.competitor_id is not None:
        comp = db.scalar(
            select(Competitor)
            .join(SearchQuery, Competitor.search_id == SearchQuery.id)
            .where(
                Competitor.id == payload.competitor_id,
                SearchQuery.user_id == current_user.id,
            )
        )
        if comp is None:
            raise NotFoundError(
                code="COMPETITOR_NOT_FOUND",
                message="Referenced discovered business was not found.",
            )

    potential_duplicates = _find_uncertain_duplicates(
        db,
        user_id=current_user.id,
        business_name=payload.business_name,
        phone=payload.phone,
        email=payload.email,
    )

    lead = Lead(
        user_id=current_user.id,
        competitor_id=payload.competitor_id,
        business_name=payload.business_name.strip(),
        contact_name=payload.contact_name.strip() if payload.contact_name else None,
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip().lower() if payload.email else None,
        address=payload.address,
        website=payload.website,
        status=payload.status,
        notes=payload.notes,
        follow_up_date=payload.follow_up_date,
        deal_amount=payload.deal_amount,
    )
    db.add(lead)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            code="LEAD_DUPLICATE",
            message="This business is already saved in your CRM.",
        ) from exc

    db.add(
        LeadActivity(
            lead_id=lead.id,
            user_id=current_user.id,
            activity_type="status_change",
            previous_status=None,
            new_status=lead.status,
            note="Lead created.",
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="lead.created",
        target_type="lead",
        target_id=str(lead.id),
    )
    db.commit()
    db.refresh(lead)

    data = _serialize_lead(lead)
    data["possible_duplicates"] = potential_duplicates
    return data


@router.get("/{lead_id}", summary="Get a CRM lead owned by the authenticated user")
def get_lead(
    lead_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lead = db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.user_id == current_user.id)
    )
    if lead is None:
        raise NotFoundError(code="LEAD_NOT_FOUND", message="Lead not found.")
    return _serialize_lead(lead)


@router.patch("/{lead_id}", summary="Update a CRM lead and record status history")
def update_lead(
    lead_id: UUID,
    payload: LeadUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    verify_csrf_for_cookie_request(request, settings)
    lead = db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.user_id == current_user.id)
    )
    if lead is None:
        raise NotFoundError(code="LEAD_NOT_FOUND", message="Lead not found.")

    previous_status = lead.status
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(lead, field, value)

    if "status" in updates and updates["status"] != previous_status:
        db.add(
            LeadActivity(
                lead_id=lead.id,
                user_id=current_user.id,
                activity_type="status_change",
                previous_status=previous_status,
                new_status=lead.status,
                note=f"Status changed from {LEAD_STATUS_LABELS.get(previous_status, previous_status)} "
                f"to {LEAD_STATUS_LABELS.get(lead.status, lead.status)}.",
            )
        )

    db.commit()
    db.refresh(lead)
    return _serialize_lead(lead)


@router.delete("/{lead_id}", summary="Delete a CRM lead owned by the authenticated user")
def delete_lead(
    lead_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    verify_csrf_for_cookie_request(request, settings)
    lead = db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.user_id == current_user.id)
    )
    if lead is None:
        raise NotFoundError(code="LEAD_NOT_FOUND", message="Lead not found.")
    db.delete(lead)
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="lead.deleted",
        target_type="lead",
        target_id=str(lead_id),
    )
    db.commit()
    return {"deleted": True, "id": str(lead_id)}


@router.get("/{lead_id}/activities", summary="List activity history for a CRM lead")
def list_lead_activities(
    lead_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lead = db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.user_id == current_user.id)
    )
    if lead is None:
        raise NotFoundError(code="LEAD_NOT_FOUND", message="Lead not found.")
    rows = list(
        db.scalars(
            select(LeadActivity)
            .where(LeadActivity.lead_id == lead.id)
            .order_by(LeadActivity.created_at.desc())
        ).all()
    )
    return {
        "items": [
            {
                "id": str(a.id),
                "lead_id": str(a.lead_id),
                "activity_type": a.activity_type,
                "previous_status": a.previous_status,
                "new_status": a.new_status,
                "note": a.note,
                "scheduled_follow_up_at": a.scheduled_follow_up_at.isoformat()
                if a.scheduled_follow_up_at
                else None,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.post(
    "/{lead_id}/activities",
    status_code=status.HTTP_201_CREATED,
    summary="Add a note or follow-up activity entry to a CRM lead",
)
def add_lead_activity(
    lead_id: UUID,
    payload: LeadActivityCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    verify_csrf_for_cookie_request(request, settings)
    lead = db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.user_id == current_user.id)
    )
    if lead is None:
        raise NotFoundError(code="LEAD_NOT_FOUND", message="Lead not found.")
    if payload.activity_type not in LEAD_ACTIVITY_TYPES:
        raise ConflictError(code="INVALID_ACTIVITY", message="Invalid activity type.")

    entry = LeadActivity(
        lead_id=lead.id,
        user_id=current_user.id,
        activity_type=payload.activity_type,
        note=payload.note.strip(),
        scheduled_follow_up_at=payload.scheduled_follow_up_at,
    )
    if payload.scheduled_follow_up_at is not None:
        lead.follow_up_date = payload.scheduled_follow_up_at
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return {
        "id": str(entry.id),
        "lead_id": str(entry.lead_id),
        "activity_type": entry.activity_type,
        "note": entry.note,
        "scheduled_follow_up_at": entry.scheduled_follow_up_at.isoformat()
        if entry.scheduled_follow_up_at
        else None,
        "created_at": entry.created_at.isoformat(),
    }
