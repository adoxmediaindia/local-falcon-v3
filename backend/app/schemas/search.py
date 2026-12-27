"""Pydantic request and response schemas for the Search, Results, Demand & Discovery module."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.constants import (
    BUSINESS_TYPES,
    LOCATION_TYPES,
    SUPPORTED_LANGUAGES,
    TARGETING_MODES,
)

BusinessTypeLiteral = Literal["auto", "b2b", "b2c"]
TargetingModeLiteral = Literal["radius", "administrative"]
LocationTypeLiteral = Literal[
    "village",
    "locality",
    "town",
    "city",
    "district",
    "state",
    "country",
]
LanguageLiteral = Literal["en", "hi"]


class CreateSearchRequest(BaseModel):
    keyword: str = Field(..., min_length=2, max_length=200)
    category: str | None = Field(default=None, max_length=120)
    business_type: BusinessTypeLiteral = "auto"
    targeting_mode: TargetingModeLiteral = "radius"
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    radius_km: int | None = Field(default=None, ge=1, le=100)
    location_id: UUID | None = None
    location_name: str | None = Field(default=None, max_length=200)
    location_type: LocationTypeLiteral | None = None
    language: LanguageLiteral = "en"

    @field_validator("keyword")
    @classmethod
    def clean_keyword(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Keyword must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("category", "location_name")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None

    @model_validator(mode="after")
    def validate_targeting_invariants(self) -> "CreateSearchRequest":
        if self.business_type not in BUSINESS_TYPES:
            raise ValueError(f"business_type must be one of: {', '.join(BUSINESS_TYPES)}.")
        if self.targeting_mode not in TARGETING_MODES:
            raise ValueError(f"targeting_mode must be one of: {', '.join(TARGETING_MODES)}.")
        if self.language not in SUPPORTED_LANGUAGES:
            raise ValueError(f"language must be one of: {', '.join(SUPPORTED_LANGUAGES)}.")

        if self.targeting_mode == "radius":
            if self.latitude is None or self.longitude is None:
                raise ValueError(
                    "latitude and longitude are required for radius targeting."
                )
            if self.radius_km is None:
                raise ValueError("radius_km (1-100) is required for radius targeting.")
        else:
            if self.radius_km is not None:
                raise ValueError(
                    "radius_km must not be provided for administrative targeting."
                )
            has_existing_id = self.location_id is not None
            has_name_and_type = bool(self.location_name) and self.location_type is not None
            if not has_existing_id and not has_name_and_type:
                raise ValueError(
                    "Administrative targeting requires either location_id or both "
                    "location_name and location_type."
                )
            if self.location_type is not None and self.location_type not in LOCATION_TYPES:
                raise ValueError(
                    f"location_type must be one of: {', '.join(LOCATION_TYPES)}."
                )
        return self


class LocationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    location_type: str
    latitude: float | None = None
    longitude: float | None = None
    has_boundary_geometry: bool = False
    data_source: str | None = None


class SearchMetricPublic(BaseModel):
    """Public demand metrics schema — intentionally excludes internal multiplier/formula."""

    id: UUID
    search_id: UUID
    provider: str
    source_period: str | None = None
    search_volume_min: int | None = None
    search_volume_max: int | None = None
    website_demand_min: int | None = None
    website_demand_max: int | None = None
    confidence: str
    estimation_method_version: str | None = None
    geographic_coverage: dict[str, Any] | None = None
    fetched_at: datetime


class CompetitorResponse(BaseModel):
    id: UUID
    search_id: UUID
    business_name: str
    category: str | None = None
    address: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    phone: str | None = None
    email: str | None = None
    website_url: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    source: str
    source_record_id: str | None = None
    website_status: str
    website_status_label: str
    opportunity_classification: str
    website_analysis: dict[str, Any] | None = None
    last_verified_at: datetime | None = None
    created_at: datetime


class SearchResponse(BaseModel):
    id: UUID
    user_id: UUID | None
    keyword: str
    normalized_keyword: str
    related_keywords: list[str] = Field(default_factory=list)
    category: str | None = None
    business_type: str
    classified_business_type: str | None = None
    targeting_mode: str
    location_id: UUID | None = None
    location: LocationSummary | None = None
    latitude: float | None = None
    longitude: float | None = None
    radius_km: int | None = None
    language: str
    status: str
    progress_percent: int = 0
    progress_stage: str | None = None
    provider_status: Literal["unavailable", "partial", "available"] = "unavailable"
    status_message: str
    keyword_provider_status: Literal["configured", "not_configured", "error"] = "not_configured"
    keyword_provider_message: str | None = None
    discovery_provider_message: str | None = None
    metrics_available: bool = False
    competitors_count: int = 0
    created_at: datetime
    updated_at: datetime


class SearchResultsResponse(BaseModel):
    search: SearchResponse
    metrics: list[SearchMetricPublic]
    competitors: list[CompetitorResponse]
    competitors_total: int
    page: int
    page_size: int
    total_pages: int


class SearchHistoryResponse(BaseModel):
    items: list[SearchResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class RunSearchRequest(BaseModel):
    analyze_websites: bool = True
    max_businesses: int = Field(default=30, ge=1, le=60)
    max_website_checks: int = Field(default=8, ge=0, le=20)
    async_mode: bool = False
