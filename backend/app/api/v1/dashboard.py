"""Dashboard summary, Market Demand, and Business Opportunities endpoints."""

from __future__ import annotations

import math
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.competitor import Competitor
from app.models.lead import Lead
from app.models.report import Report
from app.models.search_metric import SearchMetric
from app.models.search_query import SearchQuery
from app.models.user import User
from app.services.search_service import (
    _counts_for_search,
    serialize_competitor,
    serialize_metric_public,
    serialize_search,
)

router = APIRouter(tags=["Intelligence"])


@router.get(
    "/dashboard/summary",
    summary="Real user-scoped KPIs, charts, recent searches, and upcoming follow-ups",
)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = current_user.id

    user_search_ids = select(SearchQuery.id).where(SearchQuery.user_id == uid)

    total_searches = int(
        db.scalar(select(func.count(SearchQuery.id)).where(SearchQuery.user_id == uid)) or 0
    )
    businesses_discovered = int(
        db.scalar(
            select(func.count(Competitor.id)).where(
                Competitor.search_id.in_(user_search_ids)
            )
        )
        or 0
    )
    website_opportunities = int(
        db.scalar(
            select(func.count(Competitor.id)).where(
                Competitor.search_id.in_(user_search_ids),
                Competitor.opportunity_classification.in_(
                    [
                        "Website Missing in Available Data",
                        "Website Improvement Required",
                        "Website Opportunity High",
                    ]
                ),
            )
        )
        or 0
    )
    saved_leads = int(
        db.scalar(select(func.count(Lead.id)).where(Lead.user_id == uid)) or 0
    )
    pending_follow_ups = int(
        db.scalar(
            select(func.count(Lead.id)).where(
                Lead.user_id == uid,
                Lead.follow_up_date.is_not(None),
                Lead.status.notin_(["closed_won", "closed_lost"]),
            )
        )
        or 0
    )
    reports_generated = int(
        db.scalar(select(func.count(Report.id)).where(Report.user_id == uid)) or 0
    )

    # Opportunity breakdown chart (real counts only)
    opp_rows = list(
        db.execute(
            select(
                Competitor.opportunity_classification,
                func.count(Competitor.id),
            )
            .where(Competitor.search_id.in_(user_search_ids))
            .group_by(Competitor.opportunity_classification)
        ).all()
    )
    opportunity_breakdown = [
        {"label": str(label), "count": int(cnt)} for label, cnt in opp_rows
    ]

    # Search status trend / breakdown
    mode_rows = list(
        db.execute(
            select(SearchQuery.targeting_mode, func.count(SearchQuery.id))
            .where(SearchQuery.user_id == uid)
            .group_by(SearchQuery.targeting_mode)
        ).all()
    )
    search_breakdown = [
        {"label": str(mode), "count": int(cnt)} for mode, cnt in mode_rows
    ]

    recent_searches_rows = list(
        db.scalars(
            select(SearchQuery)
            .options(joinedload(SearchQuery.location))
            .where(SearchQuery.user_id == uid)
            .order_by(SearchQuery.created_at.desc())
            .limit(5)
        ).all()
    )
    recent_searches = []
    for row in recent_searches_rows:
        c_cnt, has_m = _counts_for_search(db, row.id)
        recent_searches.append(
            serialize_search(
                row,
                competitors_count=c_cnt,
                metrics_available=has_m,
            ).model_dump(mode="json")
        )

    upcoming_leads = list(
        db.scalars(
            select(Lead)
            .where(
                Lead.user_id == uid,
                Lead.follow_up_date.is_not(None),
                Lead.status.notin_(["closed_won", "closed_lost"]),
            )
            .order_by(Lead.follow_up_date.asc())
            .limit(5)
        ).all()
    )
    follow_ups = [
        {
            "id": str(lead.id),
            "business_name": lead.business_name,
            "status": lead.status,
            "follow_up_date": lead.follow_up_date.isoformat()
            if lead.follow_up_date
            else None,
        }
        for lead in upcoming_leads
    ]

    return {
        "kpis": {
            "totalSearches": total_searches,
            "businessesDiscovered": businesses_discovered,
            "websiteOpportunities": website_opportunities,
            "savedLeads": saved_leads,
            "pendingFollowUps": pending_follow_ups,
            "reportsGenerated": reports_generated,
        },
        "charts": {
            "searchActivity": search_breakdown,
            "opportunityBreakdown": opportunity_breakdown,
        },
        "recentSearches": recent_searches,
        "upcomingFollowUps": follow_ups,
    }


@router.get(
    "/market-demand",
    summary="List real demand metrics across the authenticated user's searches (no multiplier exposed)",
)
def list_market_demand(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user_search_ids = select(SearchQuery.id).where(SearchQuery.user_id == current_user.id)
    total = int(
        db.scalar(
            select(func.count(SearchMetric.id)).where(
                SearchMetric.search_id.in_(user_search_ids)
            )
        )
        or 0
    )
    rows = list(
        db.scalars(
            select(SearchMetric)
            .options(joinedload(SearchMetric.search_query))
            .where(SearchMetric.search_id.in_(user_search_ids))
            .order_by(SearchMetric.fetched_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    items = []
    for row in rows:
        data = serialize_metric_public(row).model_dump(mode="json")
        data["keyword"] = row.search_query.keyword if row.search_query else None
        data["business_type"] = row.search_query.business_type if row.search_query else None
        items.append(data)

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total > 0 else 0,
    }


@router.get(
    "/opportunities",
    summary="List discovered business & website opportunities across user's searches",
)
def list_opportunities(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    classification: str | None = Query(default=None),
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user_search_ids = select(SearchQuery.id).where(SearchQuery.user_id == current_user.id)
    conditions = [Competitor.search_id.in_(user_search_ids)]
    if classification:
        conditions.append(Competitor.opportunity_classification == classification)
    if q and q.strip():
        conditions.append(Competitor.business_name.ilike(f"%{q.strip()}%"))

    total = int(db.scalar(select(func.count(Competitor.id)).where(*conditions)) or 0)
    rows = list(
        db.scalars(
            select(Competitor)
            .where(*conditions)
            .order_by(Competitor.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return {
        "items": [serialize_competitor(r).model_dump(mode="json") for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total > 0 else 0,
    }
