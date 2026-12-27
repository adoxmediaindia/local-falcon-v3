"""Dynamic Global Market Opportunity Engine.

Strict Data Integrity Rules:
1. When live keyword provider credentials (DataForSEO) are configured AND return
   real metrics, those live metrics are used (data_source_mode="live_provider")
   together with the protected admin-only 0.70 backend multiplier (never exposed).
2. When live provider credentials are absent (or return no data), and admin has
   enabled illustrative scenarios, clearly labelled ILLUSTRATIVE SCENARIO ESTIMATES
   are returned (data_source_mode="illustrative_scenario", is_illustrative=True,
   provider_citation=None).
3. Simulated/illustrative values are NEVER labelled as Google search volume or
   verified website visits, and NEVER stored in real search_metrics rows.
4. Multi-factor market model accounts for internet population, search behaviour,
   digital business maturity, category, B2B vs B2C intent, and geographic scope.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.system_setting import SystemSetting
from app.providers.registry import ProviderRegistry, get_provider_registry
from app.schemas.market_opportunity import (
    CountryProfilePublic,
    GeographicScope,
    LocationComparisonItem,
    MarketCoverageSummary,
    MarketMetricsBlock,
    MarketOpportunityRequest,
    MarketOpportunityResponse,
    MarketScenarioSettings,
)
from app.services.classification_service import (
    classify_business_type,
    classify_keyword_category,
    normalize_keyword,
    suggest_related_keywords,
)
from app.services.demand_service import compute_website_demand, get_demand_multiplier

MARKET_SCENARIOS_SETTING_KEY = "global_market_scenarios"


@dataclass(frozen=True)
class CountryMarketProfile:
    code: str
    name: str
    region: str
    population_millions: float
    internet_penetration_pct: float
    search_behaviour_index: float
    digital_business_maturity: float
    b2b_factor: float
    b2c_factor: float
    currency_code: str
    sample_regions: tuple[str, ...] = ()

    @property
    def internet_population_millions(self) -> float:
        return self.population_millions * (self.internet_penetration_pct / 100.0)


# Reference market profiles for global scenario modelling (population is ONE input,
# combined with internet penetration, search behaviour, and digital maturity).
DEFAULT_COUNTRY_PROFILES: dict[str, CountryMarketProfile] = {
    "IN": CountryMarketProfile(
        "IN", "India", "South Asia", 1428.0, 52.0, 1.00, 0.85, 1.00, 1.00, "INR",
        ("Maharashtra", "Delhi", "Karnataka", "Rajasthan", "Gujarat", "Tamil Nadu"),
    ),
    "US": CountryMarketProfile(
        "US", "United States", "North America", 340.0, 93.0, 1.45, 1.25, 1.35, 1.25, "USD",
        ("California", "Texas", "New York", "Florida", "Illinois"),
    ),
    "GB": CountryMarketProfile(
        "GB", "United Kingdom", "Europe", 68.0, 96.0, 1.32, 1.22, 1.25, 1.18, "GBP",
        ("Greater London", "Manchester", "Birmingham", "Scotland"),
    ),
    "CA": CountryMarketProfile(
        "CA", "Canada", "North America", 40.0, 95.0, 1.28, 1.20, 1.20, 1.15, "CAD",
        ("Ontario", "British Columbia", "Quebec", "Alberta"),
    ),
    "AU": CountryMarketProfile(
        "AU", "Australia", "Oceania", 27.0, 96.0, 1.30, 1.22, 1.18, 1.16, "AUD",
        ("New South Wales", "Victoria", "Queensland", "Western Australia"),
    ),
    "AE": CountryMarketProfile(
        "AE", "United Arab Emirates", "Middle East", 10.0, 99.0, 1.40, 1.28, 1.38, 1.22, "AED",
        ("Dubai", "Abu Dhabi", "Sharjah"),
    ),
    "DE": CountryMarketProfile(
        "DE", "Germany", "Europe", 84.0, 93.0, 1.18, 1.15, 1.30, 1.08, "EUR",
        ("Bavaria", "Berlin", "North Rhine-Westphalia", "Hamburg"),
    ),
    "SG": CountryMarketProfile(
        "SG", "Singapore", "Southeast Asia", 6.0, 97.0, 1.42, 1.32, 1.40, 1.20, "SGD",
        ("Central Region", "East Region", "West Region"),
    ),
    "FR": CountryMarketProfile(
        "FR", "France", "Europe", 68.0, 92.0, 1.15, 1.14, 1.18, 1.10, "EUR",
        ("Ile-de-France", "Auvergne-Rhone-Alpes", "Provence"),
    ),
    "JP": CountryMarketProfile(
        "JP", "Japan", "East Asia", 124.0, 86.0, 1.12, 1.18, 1.22, 1.06, "JPY",
        ("Tokyo", "Osaka", "Kanagawa", "Aichi"),
    ),
    "BR": CountryMarketProfile(
        "BR", "Brazil", "South America", 216.0, 84.0, 0.96, 0.95, 0.92, 1.04, "BRL",
        ("Sao Paulo", "Rio de Janeiro", "Minas Gerais"),
    ),
    "ZA": CountryMarketProfile(
        "ZA", "South Africa", "Africa", 60.0, 74.0, 0.90, 0.92, 0.95, 0.98, "ZAR",
        ("Gauteng", "Western Cape", "KwaZulu-Natal"),
    ),
    "ID": CountryMarketProfile(
        "ID", "Indonesia", "Southeast Asia", 277.0, 73.0, 0.92, 0.88, 0.88, 1.02, "IDR",
        ("Jakarta", "West Java", "East Java", "Bali"),
    ),
    "MY": CountryMarketProfile(
        "MY", "Malaysia", "Southeast Asia", 34.0, 96.0, 1.08, 1.06, 1.06, 1.08, "MYR",
        ("Kuala Lumpur", "Selangor", "Penang", "Johor"),
    ),
    "SA": CountryMarketProfile(
        "SA", "Saudi Arabia", "Middle East", 36.0, 99.0, 1.22, 1.14, 1.24, 1.12, "SAR",
        ("Riyadh", "Jeddah", "Eastern Province"),
    ),
}

_FALLBACK_PROFILE = CountryMarketProfile(
    "OTHER", "International Market", "Global", 50.0, 70.0, 0.95, 0.92, 1.00, 1.00, "USD", ()
)

_CATEGORY_WEIGHTS: dict[str, float] = {
    "Healthcare & Dental": 1.12,
    "Hospitality & Food": 1.18,
    "Fitness & Wellness": 0.96,
    "Beauty & Personal Care": 1.05,
    "Education & Training": 1.08,
    "Retail & Local Commerce": 1.10,
    "Manufacturing & Industrial": 0.98,
    "Wholesale & Distribution": 1.02,
    "Export & Import Trade": 0.92,
    "Technology & B2B Services": 1.15,
    "General Local Business": 1.00,
}

_PEER_COMPARISON_CODES: tuple[str, ...] = ("IN", "US", "GB", "AE", "SG")


def get_market_scenario_settings(db: Session) -> MarketScenarioSettings:
    """Read admin-configured scenario settings from system_settings, with safe defaults."""
    row = db.scalar(
        select(SystemSetting).where(SystemSetting.key == MARKET_SCENARIOS_SETTING_KEY)
    )
    if row is None or not isinstance(row.value_json, dict):
        return MarketScenarioSettings()
    try:
        return MarketScenarioSettings.model_validate(row.value_json)
    except Exception:
        return MarketScenarioSettings()


def save_market_scenario_settings(
    db: Session,
    *,
    payload: MarketScenarioSettings,
    actor_user_id: UUID,
) -> MarketScenarioSettings:
    """Persist admin-updated scenario settings (caller MUST enforce admin RBAC)."""
    # Ensure min <= max invariants cleanly
    normalized = payload.model_copy(
        update={
            "india_general_search_max": max(
                payload.india_general_search_min, payload.india_general_search_max
            ),
            "india_general_intent_pct_max": max(
                payload.india_general_intent_pct_min, payload.india_general_intent_pct_max
            ),
            "india_b2b_search_max": max(
                payload.india_b2b_search_min, payload.india_b2b_search_max
            ),
            "india_b2b_intent_max": max(
                payload.india_b2b_intent_min, payload.india_b2b_intent_max
            ),
            "lost_opportunity_share_pct_max": max(
                payload.lost_opportunity_share_pct_min, payload.lost_opportunity_share_pct_max
            ),
        }
    )
    row = db.scalar(
        select(SystemSetting).where(SystemSetting.key == MARKET_SCENARIOS_SETTING_KEY)
    )
    if row is None:
        row = SystemSetting(
            key=MARKET_SCENARIOS_SETTING_KEY,
            value_json=normalized.model_dump(),
            description="Admin-configurable illustrative global market opportunity scenarios.",
            updated_by=actor_user_id,
        )
        db.add(row)
    else:
        row.value_json = normalized.model_dump()
        row.updated_by = actor_user_id
    db.flush()
    return normalized


def _merged_country_profiles(cfg: MarketScenarioSettings) -> dict[str, CountryMarketProfile]:
    profiles = dict(DEFAULT_COUNTRY_PROFILES)
    for ov in cfg.country_overrides:
        code = ov.code.strip().upper()
        base = profiles.get(code)
        profiles[code] = CountryMarketProfile(
            code=code,
            name=ov.name,
            region=ov.region,
            population_millions=ov.population_millions,
            internet_penetration_pct=ov.internet_penetration_pct,
            search_behaviour_index=ov.search_behaviour_index,
            digital_business_maturity=ov.digital_business_maturity,
            b2b_factor=ov.b2b_factor,
            b2c_factor=ov.b2c_factor,
            currency_code=ov.currency_code,
            sample_regions=base.sample_regions if base else (),
        )
    return profiles


def list_public_countries(db: Session) -> list[CountryProfilePublic]:
    cfg = get_market_scenario_settings(db)
    profiles = _merged_country_profiles(cfg)
    ordered = sorted(
        profiles.values(),
        key=lambda p: (0 if p.code == "IN" else 1 if p.code == "US" else 2, p.name),
    )
    return [
        CountryProfilePublic(
            code=p.code,
            name=p.name,
            region=p.region,
            currency_code=p.currency_code,
            sample_regions=list(p.sample_regions),
        )
        for p in ordered
    ]


def _resolve_scope(req: MarketOpportunityRequest) -> GeographicScope:
    if req.radius_km is not None:
        return "radius"
    if req.city_area:
        return "city"
    if req.state_region:
        return "state"
    return "country"


def _coverage_multiplier(scope: GeographicScope, radius_km: int | None) -> float:
    if scope == "country":
        return 1.00
    if scope == "state":
        return 0.42
    if scope == "city":
        return 0.22
    # Smooth radius factor (1 km → ~0.07, 10 km → ~0.16, 50 km → ~0.28, 100 km → ~0.35)
    km = float(radius_km or 10)
    return min(0.40, max(0.06, 0.05 + 0.06 * math.log1p(km)))


def _round_nice(val: float) -> int:
    if val <= 0:
        return 0
    if val >= 10000:
        return int(round(val / 100.0) * 100)
    if val >= 1000:
        return int(round(val / 50.0) * 50)
    if val >= 100:
        return int(round(val / 10.0) * 10)
    return max(10, int(round(val)))


def _compute_country_factor(
    profile: CountryMarketProfile,
    india_profile: CountryMarketProfile,
    *,
    is_b2b: bool,
) -> float:
    """Multi-factor market index relative to India baseline (1.0).

    Combines internet population (damped power law so population alone does NOT
    dominate), search behaviour index, digital business maturity, and B2B/B2C factor.
    """
    if profile.code == "IN":
        return 1.0

    in_inet = max(1.0, india_profile.internet_population_millions)
    c_inet = max(0.5, profile.internet_population_millions)
    # Damped internet population scale (avoids purely population-linear skew)
    inet_scale = (c_inet / in_inet) ** 0.38
    behaviour_scale = profile.search_behaviour_index / max(
        0.1, india_profile.search_behaviour_index
    )
    maturity_scale = profile.digital_business_maturity / max(
        0.1, india_profile.digital_business_maturity
    )
    segment_scale = (
        profile.b2b_factor / max(0.1, india_profile.b2b_factor)
        if is_b2b
        else profile.b2c_factor / max(0.1, india_profile.b2c_factor)
    )
    return max(0.18, min(3.2, inet_scale * behaviour_scale * maturity_scale * segment_scale))


def _estimate_illustrative_pair(
    cfg: MarketScenarioSettings,
    profile: CountryMarketProfile,
    india_profile: CountryMarketProfile,
    *,
    is_b2b: bool,
    category: str,
    scope: GeographicScope,
    radius_km: int | None,
    use_exact_baseline: bool = False,
) -> tuple[int, int, int, int, int, int]:
    """Return (search_min, search_max, intent_min, intent_max, intent_pct_min, intent_pct_max)."""
    if is_b2b:
        base_s_min = float(cfg.india_b2b_search_min)
        base_s_max = float(cfg.india_b2b_search_max)
        pct_min = int(round((cfg.india_b2b_intent_min / max(1, cfg.india_b2b_search_min)) * 100))
        pct_max = int(round((cfg.india_b2b_intent_max / max(1, cfg.india_b2b_search_max)) * 100))
        exact_i_min = cfg.india_b2b_intent_min
        exact_i_max = cfg.india_b2b_intent_max
    else:
        base_s_min = float(cfg.india_general_search_min)
        base_s_max = float(cfg.india_general_search_max)
        pct_min = int(cfg.india_general_intent_pct_min)
        pct_max = int(cfg.india_general_intent_pct_max)
        exact_i_min = int(round(cfg.india_general_search_min * (pct_min / 100.0)))
        exact_i_max = int(round(cfg.india_general_search_max * (pct_max / 100.0)))

    # Keep the manager's India national demo scenarios exact (12k–20k / 70–75%; 6k–10k / 4.5k–8k)
    if use_exact_baseline and profile.code == "IN" and scope == "country":
        return (
            cfg.india_b2b_search_min if is_b2b else cfg.india_general_search_min,
            cfg.india_b2b_search_max if is_b2b else cfg.india_general_search_max,
            exact_i_min,
            exact_i_max,
            min(pct_min, pct_max),
            max(pct_min, pct_max),
        )

    c_factor = _compute_country_factor(profile, india_profile, is_b2b=is_b2b)
    cov_factor = _coverage_multiplier(scope, radius_km)
    cat_factor = 1.0 if profile.code == "IN" and scope == "country" else _CATEGORY_WEIGHTS.get(category, 1.0)
    combined = c_factor * cov_factor * cat_factor

    s_min = _round_nice(base_s_min * combined)
    s_max = max(s_min, _round_nice(base_s_max * combined))

    # Intent ratio shifts slightly with digital business maturity for non-India markets
    maturity_shift = 0 if profile.code == "IN" else int(round((profile.digital_business_maturity - 0.85) * 12))
    eff_pct_min = max(40, min(90, min(pct_min, pct_max) + maturity_shift))
    eff_pct_max = max(eff_pct_min, min(95, max(pct_min, pct_max) + maturity_shift))

    i_min = _round_nice(s_min * (eff_pct_min / 100.0))
    i_max = max(i_min, min(s_max, _round_nice(s_max * (eff_pct_max / 100.0))))
    return s_min, s_max, i_min, i_max, eff_pct_min, eff_pct_max


def _digital_tier_label(profile: CountryMarketProfile) -> str:
    if profile.search_behaviour_index >= 1.30:
        return "High Digital Maturity"
    if profile.search_behaviour_index >= 1.05:
        return "Growing Digital Maturity"
    return "Emerging Digital Market"


def analyse_market_opportunity(
    db: Session,
    *,
    payload: MarketOpportunityRequest,
    settings: Settings | None = None,
    registry: ProviderRegistry | None = None,
) -> MarketOpportunityResponse:
    """Evaluate a global market opportunity using live provider data when available,
    otherwise clearly labelled admin-configurable illustrative scenarios."""
    cfg = settings or get_settings()
    providers = registry or get_provider_registry(cfg)
    scenarios = get_market_scenario_settings(db)
    profiles = _merged_country_profiles(scenarios)
    india_profile = profiles.get("IN", DEFAULT_COUNTRY_PROFILES["IN"])

    country_key = payload.country_code.upper()
    profile = profiles.get(country_key)
    if profile is None:
        profile = CountryMarketProfile(
            code=country_key,
            name=payload.country_name or country_key,
            region=_FALLBACK_PROFILE.region,
            population_millions=_FALLBACK_PROFILE.population_millions,
            internet_penetration_pct=_FALLBACK_PROFILE.internet_penetration_pct,
            search_behaviour_index=_FALLBACK_PROFILE.search_behaviour_index,
            digital_business_maturity=_FALLBACK_PROFILE.digital_business_maturity,
            b2b_factor=_FALLBACK_PROFILE.b2b_factor,
            b2c_factor=_FALLBACK_PROFILE.b2c_factor,
            currency_code=_FALLBACK_PROFILE.currency_code,
        )

    normalized_kw = normalize_keyword(payload.keyword)
    classified = classify_business_type(payload.keyword, payload.business_type)
    is_b2b = classified == "b2b"
    category = classify_keyword_category(payload.keyword)
    related = suggest_related_keywords(payload.keyword, payload.language)
    scope = _resolve_scope(payload)

    loc_parts = [p for p in (payload.city_area, payload.state_region, profile.name) if p]
    coverage_label = ", ".join(loc_parts)
    if scope == "radius" and payload.radius_km:
        coverage_label = f"{coverage_label} ({payload.radius_km} km radius)"

    scale_labels = {
        "country": "National Market",
        "state": "State / Regional Market",
        "city": "City / Local Market",
        "radius": f"Hyperlocal Radius ({payload.radius_km} km)",
    }

    factors_considered = [
        "Internet population & penetration",
        "Country search behaviour index",
        "Digital business maturity",
        "Business category demand profile",
        f"{'B2B' if is_b2b else 'B2C / General'} website-opening intent",
        "Geographic market coverage",
        "Live provider data availability",
    ]

    coverage = MarketCoverageSummary(
        country_code=profile.code,
        country_name=profile.name,
        region=profile.region,
        state_region=payload.state_region,
        city_area=payload.city_area,
        geographic_scope=scope,
        radius_km=payload.radius_km,
        coverage_label=coverage_label,
        internet_penetration_pct=int(round(profile.internet_penetration_pct)),
        digital_search_tier=_digital_tier_label(profile),
        local_market_scale=scale_labels[scope],
        factors_considered=factors_considered,
    )

    # 1. Try LIVE keyword data provider first when credentials exist (never fake!)
    kw_health = providers.keyword_provider.health()
    provider_configured = bool(kw_health.configured) if kw_health is not None else cfg.is_dataforseo_configured
    live_metric = None
    if provider_configured:
        location_query = ", ".join(
            p for p in (payload.city_area, payload.state_region, profile.name) if p
        )
        try:
            live_metric = providers.keyword_provider.fetch_metrics(
                payload.keyword,
                location_name=location_query or profile.name,
                language=payload.language,
            )
        except Exception:
            live_metric = None

    if live_metric is not None and live_metric.search_volume_min is not None:
        # Protected backend multiplier (0.70 default) — NEVER exposed in response!
        multiplier = get_demand_multiplier(db, cfg)
        est = compute_website_demand(
            live_metric.search_volume_min,
            live_metric.search_volume_max,
            multiplier=multiplier,
            method_version=cfg.ESTIMATION_METHOD_VERSION,
        )
        lost_min = (
            int(round(est.website_demand_min * (scenarios.lost_opportunity_share_pct_min / 100.0)))
            if est.website_demand_min is not None
            else None
        )
        lost_max = (
            int(round(est.website_demand_max * (scenarios.lost_opportunity_share_pct_max / 100.0)))
            if est.website_demand_max is not None
            else None
        )
        return MarketOpportunityResponse(
            keyword=payload.keyword,
            normalized_keyword=normalized_kw,
            business_type_requested=payload.business_type,
            classified_business_type=classified,
            keyword_category=category,
            related_keywords=related,
            data_source_mode="live_provider",
            is_illustrative=False,
            data_source_label="Live Provider Data",
            provider_configured=True,
            provider_citation=live_metric.provider_id,
            metrics=MarketMetricsBlock(
                estimated_monthly_search_volume_min=est.search_volume_min,
                estimated_monthly_search_volume_max=est.search_volume_max,
                estimated_website_opening_intent_min=est.website_demand_min,
                estimated_website_opening_intent_max=est.website_demand_max,
                # Intentionally omit % fields so internal 0.70 multiplier cannot be inferred!
                illustrative_intent_pct_min=None,
                illustrative_intent_pct_max=None,
                potential_lost_opportunity_min=lost_min,
                potential_lost_opportunity_max=lost_max,
                verified_owner_buying_intent="Not verified",
            ),
            coverage=coverage,
            location_comparison=[],
            disclaimer=(
                "उपलब्ध सत्यापित डेटा प्रदाता से प्राप्त रेंज। स्वामित्व खरीद मंशा प्रत्यक्ष पुष्टि के बिना असत्यापित रहती है।"
                if payload.language == "hi"
                else "Derived from live configured provider metrics. Owner buying intent remains unverified without direct outreach."
            ),
        )

    # 2. Illustrative Scenario Engine (admin-configurable, strictly labelled!)
    if not scenarios.illustrative_scenarios_enabled:
        return MarketOpportunityResponse(
            keyword=payload.keyword,
            normalized_keyword=normalized_kw,
            business_type_requested=payload.business_type,
            classified_business_type=classified,
            keyword_category=category,
            related_keywords=related,
            data_source_mode="unavailable",
            is_illustrative=False,
            data_source_label="Keyword volume provider not configured",
            provider_configured=provider_configured,
            provider_citation=None,
            metrics=MarketMetricsBlock(verified_owner_buying_intent="Not verified"),
            coverage=coverage,
            location_comparison=[],
            disclaimer=(
                "कीवर्ड वॉल्यूम प्रदाता कॉन्फ़िगर नहीं है और उदाहरण परिदृश्य मोड बंद है।"
                if payload.language == "hi"
                else "Keyword volume provider not configured and illustrative scenarios are disabled by administrator."
            ),
        )

    s_min, s_max, i_min, i_max, pct_min, pct_max = _estimate_illustrative_pair(
        scenarios,
        profile,
        india_profile,
        is_b2b=is_b2b,
        category=category,
        scope=scope,
        radius_km=payload.radius_km,
        use_exact_baseline=True,
    )
    lost_min = min(
        i_min, _round_nice(i_min * (scenarios.lost_opportunity_share_pct_min / 100.0))
    )
    lost_max = min(
        i_max, max(lost_min, _round_nice(i_max * (scenarios.lost_opportunity_share_pct_max / 100.0)))
    )

    # Build Demand Comparison by Location (selected scope + country + peer markets)
    comparison: list[LocationComparisonItem] = []
    if scope != "country":
        selected_label = payload.city_area or payload.state_region or profile.name
        if scope == "radius" and payload.radius_km:
            selected_label = f"{selected_label} ({payload.radius_km} km)"
        comparison.append(
            LocationComparisonItem(
                label=selected_label,
                scope=scope,
                country_code=profile.code,
                search_volume_min=s_min,
                search_volume_max=s_max,
                website_intent_min=i_min,
                website_intent_max=i_max,
                is_selected=True,
            )
        )
        if scope in ("city", "radius") and payload.state_region:
            st_smin, st_smax, st_imin, st_imax, _, _ = _estimate_illustrative_pair(
                scenarios, profile, india_profile, is_b2b=is_b2b, category=category, scope="state", radius_km=None
            )
            comparison.append(
                LocationComparisonItem(
                    label=payload.state_region,
                    scope="state",
                    country_code=profile.code,
                    search_volume_min=st_smin,
                    search_volume_max=st_smax,
                    website_intent_min=st_imin,
                    website_intent_max=st_imax,
                    is_selected=False,
                )
            )

    # Selected country national comparison
    cn_smin, cn_smax, cn_imin, cn_imax, _, _ = _estimate_illustrative_pair(
        scenarios,
        profile,
        india_profile,
        is_b2b=is_b2b,
        category=category,
        scope="country",
        radius_km=None,
        use_exact_baseline=True,
    )
    comparison.append(
        LocationComparisonItem(
            label=profile.name,
            scope="country",
            country_code=profile.code,
            search_volume_min=cn_smin,
            search_volume_max=cn_smax,
            website_intent_min=cn_imin,
            website_intent_max=cn_imax,
            is_selected=(scope == "country"),
        )
    )

    # Peer global markets
    for peer_code in _PEER_COMPARISON_CODES:
        if peer_code == profile.code:
            continue
        peer_profile = profiles.get(peer_code)
        if peer_profile is None:
            continue
        p_smin, p_smax, p_imin, p_imax, _, _ = _estimate_illustrative_pair(
            scenarios,
            peer_profile,
            india_profile,
            is_b2b=is_b2b,
            category=category,
            scope="country",
            radius_km=None,
            use_exact_baseline=True,
        )
        comparison.append(
            LocationComparisonItem(
                label=peer_profile.name,
                scope="country",
                country_code=peer_profile.code,
                search_volume_min=p_smin,
                search_volume_max=p_smax,
                website_intent_min=p_imin,
                website_intent_max=p_imax,
                is_selected=False,
            )
        )

    disclaimer = (
        "उदाहरण परिदृश्य अनुमान (केवल बिक्री प्रस्तुति के लिए): ये वास्तविक Google खोज संख्या या सत्यापित वेबसाइट विज़िट नहीं हैं। लाइव मेट्रिक्स के लिए DataForSEO प्रदाता कनेक्ट करें।"
        if payload.language == "hi"
        else "Illustrative Scenario Estimate (for sales presentation only): These figures are modelled scenario ranges, NOT actual Google search volumes or verified website visits. Connect DataForSEO credentials for live provider metrics."
    )

    return MarketOpportunityResponse(
        keyword=payload.keyword,
        normalized_keyword=normalized_kw,
        business_type_requested=payload.business_type,
        classified_business_type=classified,
        keyword_category=category,
        related_keywords=related,
        data_source_mode="illustrative_scenario",
        is_illustrative=True,
        data_source_label=(
            "उदाहरण परिदृश्य अनुमान (एडमिन-कॉन्फ़िगर)"
            if payload.language == "hi"
            else "Illustrative Scenario Estimate (Admin-Configured)"
        ),
        provider_configured=provider_configured,
        provider_citation=None,  # NEVER fabricate a third-party provider citation!
        metrics=MarketMetricsBlock(
            estimated_monthly_search_volume_min=s_min,
            estimated_monthly_search_volume_max=s_max,
            estimated_website_opening_intent_min=i_min,
            estimated_website_opening_intent_max=i_max,
            illustrative_intent_pct_min=pct_min,
            illustrative_intent_pct_max=pct_max,
            potential_lost_opportunity_min=lost_min,
            potential_lost_opportunity_max=lost_max,
            verified_owner_buying_intent="Not verified",
        ),
        coverage=coverage,
        location_comparison=comparison,
        disclaimer=disclaimer,
    )
