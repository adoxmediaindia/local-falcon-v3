"""Dynamic Global Market Opportunity API endpoints under /api/v1/market-opportunity."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf_for_cookie_request
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.market_opportunity import (
    CountryProfilePublic,
    MarketOpportunityRequest,
    MarketOpportunityResponse,
)
from app.services.market_opportunity_service import (
    analyse_market_opportunity,
    list_public_countries,
)

router = APIRouter(prefix="/market-opportunity", tags=["Market Opportunity"])


@router.get(
    "/countries",
    response_model=list[CountryProfilePublic],
    summary="List supported global market countries for opportunity analysis",
)
def get_supported_countries(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CountryProfilePublic]:
    return list_public_countries(db)


@router.post(
    "/analyse",
    response_model=MarketOpportunityResponse,
    summary="Analyse global market opportunity (uses live provider if configured, else clearly labelled illustrative scenario)",
)
def analyse_market_endpoint(
    payload: MarketOpportunityRequest,
    request: Request,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MarketOpportunityResponse:
    verify_csrf_for_cookie_request(request, settings)
    return analyse_market_opportunity(db, payload=payload, settings=settings)
