"""Pydantic schemas for the Dynamic Global Market Opportunity module."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


BusinessTypeInput = Literal["auto", "b2b", "b2c"]
GeographicScope = Literal["country", "state", "city", "radius"]
DataSourceMode = Literal["live_provider", "illustrative_scenario", "unavailable"]


class CountryProfilePublic(BaseModel):
    code: str
    name: str
    region: str
    currency_code: str
    sample_regions: list[str] = Field(default_factory=list)


class MarketOpportunityRequest(BaseModel):
    keyword: str = Field(..., min_length=2, max_length=200)
    country_code: str = Field(default="IN", min_length=2, max_length=16)
    country_name: str | None = Field(default=None, max_length=120)
    state_region: str | None = Field(default=None, max_length=120)
    city_area: str | None = Field(default=None, max_length=120)
    radius_km: int | None = Field(default=None, ge=1, le=100)
    business_type: BusinessTypeInput = "auto"
    language: Literal["en", "hi"] = "en"

    @field_validator("keyword")
    @classmethod
    def clean_keyword(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Keyword must contain at least 2 characters.")
        return cleaned

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("country_name", "state_region", "city_area")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None


class MarketMetricsBlock(BaseModel):
    """Public demand metrics — NEVER exposes the protected 0.70 backend multiplier."""

    estimated_monthly_search_volume_min: int | None = None
    estimated_monthly_search_volume_max: int | None = None
    estimated_website_opening_intent_min: int | None = None
    estimated_website_opening_intent_max: int | None = None
    # Populated ONLY for illustrative scenarios (never leaks live 0.70 multiplier).
    illustrative_intent_pct_min: int | None = None
    illustrative_intent_pct_max: int | None = None
    potential_lost_opportunity_min: int | None = None
    potential_lost_opportunity_max: int | None = None
    # Populated ONLY for illustrative scenarios (explains share of website-opening intent at risk)
    illustrative_lost_share_pct_min: int | None = None
    illustrative_lost_share_pct_max: int | None = None
    verified_owner_buying_intent: str = "Not verified"


class MarketCoverageSummary(BaseModel):
    country_code: str
    country_name: str
    region: str
    state_region: str | None = None
    city_area: str | None = None
    geographic_scope: GeographicScope
    radius_km: int | None = None
    coverage_label: str
    internet_penetration_pct: int | None = None
    digital_search_tier: str
    local_market_scale: str
    # Illustrative country scaling factor vs India = 1.0 (None in live_provider mode)
    country_scaling_factor: float | None = None
    factors_considered: list[str] = Field(default_factory=list)


class LocationComparisonItem(BaseModel):
    label: str
    scope: str
    country_code: str
    search_volume_min: int
    search_volume_max: int
    website_intent_min: int
    website_intent_max: int
    is_selected: bool = False


class MarketOpportunityResponse(BaseModel):
    keyword: str
    normalized_keyword: str
    business_type_requested: BusinessTypeInput
    classified_business_type: str
    keyword_category: str
    related_keywords: list[str] = Field(default_factory=list)
    data_source_mode: DataSourceMode
    is_illustrative: bool
    data_source_label: str
    provider_configured: bool
    provider_citation: str | None = None
    metrics: MarketMetricsBlock
    coverage: MarketCoverageSummary
    location_comparison: list[LocationComparisonItem] = Field(default_factory=list)
    disclaimer: str


class CountryOverrideConfig(BaseModel):
    code: str = Field(..., min_length=2, max_length=16)
    name: str = Field(..., min_length=2, max_length=80)
    region: str = Field(default="Global", max_length=60)
    population_millions: float = Field(..., gt=0.05, le=2500.0)
    internet_penetration_pct: float = Field(..., ge=5.0, le=100.0)
    search_behaviour_index: float = Field(..., ge=0.2, le=3.0)
    digital_business_maturity: float = Field(..., ge=0.2, le=2.0)
    b2b_factor: float = Field(default=1.0, ge=0.2, le=3.0)
    b2c_factor: float = Field(default=1.0, ge=0.2, le=3.0)
    currency_code: str = Field(default="USD", min_length=3, max_length=8)


class MarketScenarioSettings(BaseModel):
    """Admin-configurable illustrative scenario assumptions (stored in system_settings)."""

    illustrative_scenarios_enabled: bool = True
    # Manager's India B2C/general baseline: 12,000–20,000 searches, 8,000–15,000 intent
    india_general_search_min: int = Field(default=12000, ge=100, le=10_000_000)
    india_general_search_max: int = Field(default=20000, ge=100, le=10_000_000)
    india_general_intent_min: int = Field(default=8000, ge=50, le=10_000_000)
    india_general_intent_max: int = Field(default=15000, ge=50, le=10_000_000)
    # Deprecated percentage fields kept optional for backwards-compatibility with older stored rows
    india_general_intent_pct_min: int = Field(default=67, ge=5, le=100)
    india_general_intent_pct_max: int = Field(default=75, ge=5, le=100)
    # Manager's India B2B baseline: 6,000–10,000 searches, 4,500–7,500 intent
    india_b2b_search_min: int = Field(default=6000, ge=100, le=10_000_000)
    india_b2b_search_max: int = Field(default=10000, ge=100, le=10_000_000)
    india_b2b_intent_min: int = Field(default=4500, ge=50, le=10_000_000)
    india_b2b_intent_max: int = Field(default=7500, ge=50, le=10_000_000)
    # Illustrative share of website-opening intent lost if business has no effective website
    lost_opportunity_share_pct_min: int = Field(default=55, ge=10, le=95)
    lost_opportunity_share_pct_max: int = Field(default=75, ge=10, le=95)
    # Optional custom country overrides layered over defaults
    country_overrides: list[CountryOverrideConfig] = Field(default_factory=list)


class MarketScenarioSettingsUpdate(MarketScenarioSettings):
    """Strict validation schema for admin updates to India baseline & scenario settings."""

    @model_validator(mode="after")
    def validate_baseline_ranges(self) -> MarketScenarioSettingsUpdate:
        if self.india_general_search_min >= self.india_general_search_max:
            raise ValueError(
                "India B2C Search Volume Minimum must be lower than Search Volume Maximum."
            )
        if self.india_general_intent_min >= self.india_general_intent_max:
            raise ValueError(
                "India B2C Website Intent Minimum must be lower than Website Intent Maximum."
            )
        if self.india_general_intent_min > self.india_general_search_min:
            raise ValueError(
                "India B2C Website Intent Minimum cannot exceed India B2C Search Volume Minimum."
            )
        if self.india_general_intent_max > self.india_general_search_max:
            raise ValueError(
                "India B2C Website Intent Maximum cannot exceed India B2C Search Volume Maximum."
            )
        if self.india_b2b_search_min >= self.india_b2b_search_max:
            raise ValueError(
                "India B2B Search Volume Minimum must be lower than Search Volume Maximum."
            )
        if self.india_b2b_intent_min >= self.india_b2b_intent_max:
            raise ValueError(
                "India B2B Website Intent Minimum must be lower than Website Intent Maximum."
            )
        if self.india_b2b_intent_min > self.india_b2b_search_min:
            raise ValueError(
                "India B2B Website Intent Minimum cannot exceed India B2B Search Volume Minimum."
            )
        if self.india_b2b_intent_max > self.india_b2b_search_max:
            raise ValueError(
                "India B2B Website Intent Maximum cannot exceed India B2B Search Volume Maximum."
            )
        if self.lost_opportunity_share_pct_min >= self.lost_opportunity_share_pct_max:
            raise ValueError(
                "Lost Opportunity % Minimum must be lower than Lost Opportunity % Maximum."
            )
        return self
