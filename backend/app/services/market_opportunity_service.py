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
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import math
import re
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


# Reference market profiles for global scenario modelling.
# Country population is the PRIMARY scaling input relative to India (1,428M),
# with internet population and digital market maturity acting as damped secondary factors.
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
    "IT": CountryMarketProfile(
        "IT", "Italy", "Europe", 59.0, 87.0, 1.10, 1.08, 1.14, 1.08, "EUR",
        ("Lombardy", "Lazio", "Veneto", "Piedmont"),
    ),
    "ES": CountryMarketProfile(
        "ES", "Spain", "Europe", 48.0, 95.0, 1.12, 1.10, 1.12, 1.10, "EUR",
        ("Madrid", "Catalonia", "Andalusia", "Valencia"),
    ),
    "NL": CountryMarketProfile(
        "NL", "Netherlands", "Europe", 18.0, 99.0, 1.34, 1.26, 1.30, 1.18, "EUR",
        ("North Holland", "South Holland", "Utrecht", "North Brabant"),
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

# Category demand priors expressed as (demand_position [0..1], intent_affinity [0..1], spread_frac).
# Used when a keyword does not match a more specific keyword profile below.
_CATEGORY_DEMAND_PROFILES: dict[str, tuple[float, float, float]] = {
    "Hospitality & Food": (0.80, 0.72, 0.38),
    "Healthcare & Dental": (0.64, 0.85, 0.36),
    "Education & Training": (0.55, 0.80, 0.38),
    "Retail & Local Commerce": (0.58, 0.65, 0.40),
    "Beauty & Personal Care": (0.34, 0.56, 0.36),
    "Fitness & Wellness": (0.24, 0.64, 0.34),
    "Manufacturing & Industrial": (0.78, 0.72, 0.40),
    "Wholesale & Distribution": (0.56, 0.66, 0.38),
    "Export & Import Trade": (0.30, 0.82, 0.36),
    "Technology & B2B Services": (0.66, 0.78, 0.40),
    "General Local Business": (0.50, 0.68, 0.38),
}

# Domain-logical demand profiles for common B2C and B2B keywords:
#   (demand_position [0..1], intent_affinity [0..1], spread_frac)
# Longer / more specific phrases are matched before single tokens.
_KEYWORD_DEMAND_PROFILES: dict[str, tuple[float, float, float]] = {
    # B2C high-frequency everyday essentials & hospitality
    "restaurant": (0.90, 0.64, 0.38),
    "hotel": (0.81, 0.88, 0.39),
    "resort": (0.60, 0.86, 0.42),
    "cafe": (0.66, 0.56, 0.36),
    "bakery": (0.48, 0.48, 0.34),
    # B2C healthcare
    "hospital": (0.72, 0.78, 0.39),
    "dental clinic": (0.51, 0.86, 0.36),
    "dentist": (0.47, 0.86, 0.35),
    "pharmacy": (0.69, 0.56, 0.34),
    "medical store": (0.63, 0.52, 0.34),
    "clinic": (0.56, 0.80, 0.36),
    "doctor": (0.71, 0.78, 0.36),
    # B2C education
    "school": (0.64, 0.84, 0.40),
    "coaching institute": (0.44, 0.80, 0.38),
    "coaching": (0.42, 0.78, 0.38),
    "tuition": (0.31, 0.66, 0.35),
    "preschool": (0.28, 0.74, 0.36),
    # B2C personal care & fitness
    "salon": (0.37, 0.60, 0.36),
    "spa": (0.33, 0.70, 0.38),
    "beauty parlour": (0.25, 0.52, 0.34),
    "beauty parlor": (0.25, 0.52, 0.34),
    "parlour": (0.24, 0.50, 0.34),
    "gym": (0.16, 0.68, 0.34),
    "fitness": (0.22, 0.66, 0.36),
    "yoga": (0.20, 0.64, 0.35),
    # B2B trade, manufacturing & sourcing
    "manufacturer": (0.84, 0.78, 0.42),
    "manufacturing": (0.80, 0.76, 0.40),
    "supplier": (0.71, 0.66, 0.40),
    "wholesaler": (0.56, 0.58, 0.38),
    "wholesale": (0.54, 0.56, 0.38),
    "distributor": (0.43, 0.64, 0.38),
    "exporter": (0.28, 0.86, 0.36),
    "importer": (0.16, 0.82, 0.36),
    "packaging": (0.62, 0.72, 0.38),
    "logistics": (0.68, 0.74, 0.40),
    "software": (0.77, 0.88, 0.40),
    "agency": (0.49, 0.80, 0.36),
    "consultant": (0.39, 0.76, 0.36),
}

_SORTED_PROFILE_TERMS: tuple[str, ...] = tuple(
    sorted(_KEYWORD_DEMAND_PROFILES.keys(), key=len, reverse=True)
)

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
            "india_general_intent_max": max(
                payload.india_general_intent_min, payload.india_general_intent_max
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


def _round_exact(val: float) -> int:
    """Standard half-up rounding to the nearest whole number (no banker's rounding drift)."""
    if val <= 0:
        return 0
    return int(Decimal(str(val)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _round_pct(numerator: float, denominator: float) -> int:
    if denominator <= 0:
        return 0
    return _round_exact((numerator / denominator) * 100.0)


def _compute_country_factor(
    profile: CountryMarketProfile,
    india_profile: CountryMarketProfile,
    *,
    is_b2b: bool,
) -> float:
    """Population-first market scaling factor relative to India baseline (1.0).

    Formula:
    1. Primary size factor: weighted ratio of total population (70%) and internet
       population (30%), gently damped with exponent 0.52 so smaller nations remain
       commercially realistic while staying anchored to population size:
           size_scale = (0.70 * (pop / in_pop) + 0.30 * (inet_pop / in_inet_pop)) ** 0.52
    2. Secondary digital-maturity & segment factors (heavily damped with exponent 0.25
       so they refine peer rankings without overriding population scale):
           secondary = (behaviour_ratio ** 0.25) * (maturity_ratio ** 0.25) * (segment_ratio ** 0.25)
    3. Guardrail: if a country's actual population is smaller than India's, secondary
       factors may never push its scaling factor above India (capped <= 0.92).
       Countries larger than India are uncapped up to 1.80.
    """
    if profile.code == "IN":
        return 1.0

    in_pop = max(1.0, india_profile.population_millions)
    c_pop = max(0.5, profile.population_millions)
    in_inet = max(1.0, india_profile.internet_population_millions)
    c_inet = max(0.5, profile.internet_population_millions)

    base_size_ratio = 0.70 * (c_pop / in_pop) + 0.30 * (c_inet / in_inet)
    size_scale = base_size_ratio ** 0.52

    behaviour_scale = (
        profile.search_behaviour_index / max(0.1, india_profile.search_behaviour_index)
    ) ** 0.25
    maturity_scale = (
        profile.digital_business_maturity / max(0.1, india_profile.digital_business_maturity)
    ) ** 0.25
    segment_scale = (
        (profile.b2b_factor / max(0.1, india_profile.b2b_factor)) ** 0.25
        if is_b2b
        else (profile.b2c_factor / max(0.1, india_profile.b2c_factor)) ** 0.25
    )

    raw_factor = size_scale * behaviour_scale * maturity_scale * segment_scale
    if profile.population_millions < india_profile.population_millions:
        raw_factor = min(raw_factor, 0.92)

    return round(max(0.08, min(1.80, raw_factor)), 2)


def _round_to_step(val: float, step: int) -> int:
    if step <= 1:
        return _round_exact(val)
    return _round_exact(val / step) * step


def _clamp_int(val: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, val))


def _keyword_signature_unit(normalized_keyword: str, salt: str) -> float:
    """Stable deterministic pseudo-uniform float in [0.0, 1.0) using SHA-256."""
    digest = hashlib.sha256(f"{salt}:{normalized_keyword}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") / 4294967296.0


def _resolve_keyword_profile(
    normalized_keyword: str, category: str
) -> tuple[float, float, float]:
    """Return deterministic (demand_position, intent_affinity, spread_frac) for a keyword.

    Combines:
    1. Domain-specific keyword demand/intent profile (matched on word boundaries).
    2. Category-level baseline prior when no specific keyword profile matches.
    3. Small stable SHA-256 signature offset so even sibling keywords in the same
       category (e.g., 'dental clinic' vs 'skin clinic') receive distinct yet
       reproducible estimates across refreshes and server restarts.
    """
    matched: tuple[float, float, float] | None = None
    exact_match = False
    if normalized_keyword in _KEYWORD_DEMAND_PROFILES:
        matched = _KEYWORD_DEMAND_PROFILES[normalized_keyword]
        exact_match = True
    else:
        for term in _SORTED_PROFILE_TERMS:
            if term.isascii():
                if re.search(rf"\b{re.escape(term)}(?:s|es)?\b", normalized_keyword):
                    matched = _KEYWORD_DEMAND_PROFILES[term]
                    break
            elif term in normalized_keyword:
                matched = _KEYWORD_DEMAND_PROFILES[term]
                break

    if matched is not None:
        base_demand, base_intent, base_spread = matched
        # Exact curated keywords stay tightly anchored to their domain profile.
        # Partial phrases (e.g. 'packaging manufacturer') shift slightly by keyword hash.
        jitter_amp = 0.0 if exact_match else 0.08
        intent_amp = 0.0 if exact_match else 0.06
    else:
        base_demand, base_intent, base_spread = _CATEGORY_DEMAND_PROFILES.get(
            category, _CATEGORY_DEMAND_PROFILES["General Local Business"]
        )
        # Unknown keywords differentiate widely within their category band.
        jitter_amp = 0.28
        intent_amp = 0.14

    d_shift = (_keyword_signature_unit(normalized_keyword, "demand") - 0.5) * 2.0 * jitter_amp
    i_shift = (_keyword_signature_unit(normalized_keyword, "intent") - 0.5) * 2.0 * intent_amp
    s_shift = (_keyword_signature_unit(normalized_keyword, "spread") - 0.5) * 0.08

    demand_pos = max(0.02, min(0.98, base_demand + d_shift))
    intent_aff = max(0.05, min(0.95, base_intent + i_shift))
    spread_frac = max(0.28, min(0.48, base_spread + s_shift))
    return demand_pos, intent_aff, spread_frac


def _compute_india_keyword_baseline(
    cfg: MarketScenarioSettings,
    *,
    normalized_keyword: str,
    is_b2b: bool,
    category: str,
) -> tuple[int, int, int, int]:
    """Compute deterministic keyword-specific India baseline strictly inside admin limits.

    Default limits:
    - B2C / General: searches 12,000–20,000; intent 8,000–15,000
    - B2B:           searches  6,000–10,000; intent 4,500–7,500

    Guarantees:
    - base_s_min <= s_min <= s_max <= base_s_max
    - base_i_min <= i_min <= i_max <= base_i_max
    - i_min <= s_min and i_max <= s_max
    - Different keywords produce logically differentiated estimates
    - Identical (keyword, segment) always produces the exact same estimate
    """
    if is_b2b:
        base_s_min = int(cfg.india_b2b_search_min)
        base_s_max = max(base_s_min, int(cfg.india_b2b_search_max))
        base_i_min = min(base_s_min, int(cfg.india_b2b_intent_min))
        base_i_max = min(base_s_max, max(base_i_min, int(cfg.india_b2b_intent_max)))
    else:
        base_s_min = int(cfg.india_general_search_min)
        base_s_max = max(base_s_min, int(cfg.india_general_search_max))
        base_i_min = min(base_s_min, int(cfg.india_general_intent_min))
        base_i_max = min(base_s_max, max(base_i_min, int(cfg.india_general_intent_max)))

    s_span = base_s_max - base_s_min
    i_span = base_i_max - base_i_min
    if s_span == 0:
        return base_s_min, base_s_max, base_i_min, base_i_max

    demand_pos, intent_aff, spread_frac = _resolve_keyword_profile(normalized_keyword, category)
    step = 50 if s_span >= 1500 else 10

    # Place search window [s_min, s_max] deterministically inside [base_s_min, base_s_max]
    width = s_span * spread_frac
    avail_center = s_span - width
    raw_s_min = base_s_min + avail_center * demand_pos
    raw_s_max = raw_s_min + width

    s_min = _clamp_int(_round_to_step(raw_s_min, step), base_s_min, base_s_max)
    s_max = _clamp_int(_round_to_step(raw_s_max, step), s_min, base_s_max)

    # Compute intent rate anchored to the segment's natural min/max intent ratio
    # and adjusted smoothly by keyword intent affinity.
    ratio_at_min = base_i_min / max(1, base_s_min)
    ratio_at_max = base_i_max / max(1, base_s_max)
    base_ratio_lo = min(ratio_at_min, ratio_at_max)
    base_ratio_hi = max(ratio_at_min, ratio_at_max)
    # Keep a natural band even when admin bounds share the same ratio (e.g. B2B 75%/75%)
    eff_lo = max(0.50, base_ratio_lo - 0.015)
    eff_hi = min(0.90, base_ratio_hi + 0.015)
    target_mid_ratio = eff_lo + (eff_hi - eff_lo) * intent_aff
    ratio_half_band = 0.018 + 0.010 * intent_aff

    i_rate_low = max(0.45, min(0.85, target_mid_ratio - ratio_half_band))
    i_rate_high = max(i_rate_low, min(0.88, target_mid_ratio + ratio_half_band))

    raw_i_min = s_min * i_rate_low
    raw_i_max = s_max * i_rate_high

    # Also blend softly with intent_aff position if the ratio-based values sit outside bounds
    if i_span > 0:
        i_min = _clamp_int(_round_to_step(raw_i_min, step), base_i_min, min(base_i_max, s_min))
        i_max = _clamp_int(_round_to_step(raw_i_max, step), i_min, min(base_i_max, s_max))
    else:
        i_min = min(base_i_min, s_min)
        i_max = min(base_i_max, s_max)

    # Ensure strictly sensible ordering when space permits
    if s_max == s_min and base_s_max > base_s_min:
        if s_max < base_s_max:
            s_max = min(base_s_max, s_min + step)
        else:
            s_min = max(base_s_min, s_max - step)
    if i_max == i_min and min(base_i_max, s_max) > base_i_min:
        if i_max < min(base_i_max, s_max):
            i_max = min(base_i_max, s_max, i_min + step)
        else:
            i_min = max(base_i_min, i_max - step)

    return s_min, s_max, i_min, i_max


def _estimate_illustrative_pair(
    cfg: MarketScenarioSettings,
    profile: CountryMarketProfile,
    india_profile: CountryMarketProfile,
    *,
    normalized_keyword: str,
    is_b2b: bool,
    category: str,
    scope: GeographicScope,
    radius_km: int | None,
    use_exact_baseline: bool = False,
) -> tuple[int, int, int, int, int, int, float]:
    """Return (search_min, search_max, intent_min, intent_max, intent_pct_min, intent_pct_max, country_factor).

    India baseline (country_scaling_factor = 1.0) varies deterministically per keyword
    within the strict manager-defined envelope:
    - B2C / General: 12,000–20,000 searches; 8,000–15,000 website-opening intent
    - B2B:           6,000–10,000 searches;  4,500–7,500 website-opening intent

    Foreign countries apply the exact same ``country_scaling_factor`` to that
    keyword-specific baseline for both search volume and website-opening intent.
    """
    kw_s_min, kw_s_max, kw_i_min, kw_i_max = _compute_india_keyword_baseline(
        cfg,
        normalized_keyword=normalized_keyword,
        is_b2b=is_b2b,
        category=category,
    )
    c_factor = _compute_country_factor(profile, india_profile, is_b2b=is_b2b)

    # Primary India result stays strictly inside manager-defined India bounds
    if use_exact_baseline and profile.code == "IN":
        pct_a = _round_pct(kw_i_min, kw_s_min)
        pct_b = _round_pct(kw_i_max, kw_s_max)
        return (
            kw_s_min,
            kw_s_max,
            kw_i_min,
            kw_i_max,
            min(pct_a, pct_b),
            max(pct_a, pct_b),
            1.0,
        )

    # For foreign primary results, scale the keyword-specific baseline by c_factor
    if use_exact_baseline and profile.code != "IN":
        s_min = _round_exact(kw_s_min * c_factor)
        s_max = max(s_min, _round_exact(kw_s_max * c_factor))
        i_min = min(s_min, _round_exact(kw_i_min * c_factor))
        i_max = max(i_min, min(s_max, _round_exact(kw_i_max * c_factor)))
        eff_pct_min = _round_pct(i_min, s_min)
        eff_pct_max = _round_pct(i_max, s_max)
        return s_min, s_max, i_min, i_max, min(eff_pct_min, eff_pct_max), max(eff_pct_min, eff_pct_max), c_factor

    # Sub-national bars inside location_comparison apply geographic coverage multiplier
    cov_factor = _coverage_multiplier(scope, radius_km)
    combined = c_factor * cov_factor
    s_min = _round_exact(kw_s_min * combined)
    s_max = max(s_min, _round_exact(kw_s_max * combined))
    i_min = min(s_min, _round_exact(kw_i_min * combined))
    i_max = max(i_min, min(s_max, _round_exact(kw_i_max * combined)))
    eff_pct_min = _round_pct(i_min, s_min)
    eff_pct_max = _round_pct(i_max, s_max)
    return s_min, s_max, i_min, i_max, min(eff_pct_min, eff_pct_max), max(eff_pct_min, eff_pct_max), c_factor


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
        "Keyword-specific demand & intent profile",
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
            min(
                est.website_demand_min,
                _round_exact(est.website_demand_min * (scenarios.lost_opportunity_share_pct_min / 100.0)),
            )
            if est.website_demand_min is not None
            else None
        )
        lost_max = (
            min(
                est.website_demand_max,
                max(
                    lost_min or 0,
                    _round_exact(est.website_demand_max * (scenarios.lost_opportunity_share_pct_max / 100.0)),
                ),
            )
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

    s_min, s_max, i_min, i_max, pct_min, pct_max, c_factor = _estimate_illustrative_pair(
        scenarios,
        profile,
        india_profile,
        normalized_keyword=normalized_kw,
        is_b2b=is_b2b,
        category=category,
        scope=scope,
        radius_km=payload.radius_km,
        use_exact_baseline=True,
    )
    coverage = coverage.model_copy(update={"country_scaling_factor": c_factor})
    lost_min = min(
        i_min, _round_exact(i_min * (scenarios.lost_opportunity_share_pct_min / 100.0))
    )
    lost_max = min(
        i_max, max(lost_min, _round_exact(i_max * (scenarios.lost_opportunity_share_pct_max / 100.0)))
    )

    # Build Demand Comparison by Location (logically ordered: local/city/radius < state < country + peer markets)
    comparison: list[LocationComparisonItem] = []
    if scope != "country":
        selected_label = payload.city_area or payload.state_region or profile.name
        if scope == "radius" and payload.radius_km:
            selected_label = f"{selected_label} ({payload.radius_km} km)"
        loc_smin, loc_smax, loc_imin, loc_imax, _, _, _ = _estimate_illustrative_pair(
            scenarios,
            profile,
            india_profile,
            normalized_keyword=normalized_kw,
            is_b2b=is_b2b,
            category=category,
            scope=scope,
            radius_km=payload.radius_km,
            use_exact_baseline=False,
        )
        comparison.append(
            LocationComparisonItem(
                label=selected_label,
                scope=scope,
                country_code=profile.code,
                search_volume_min=loc_smin,
                search_volume_max=loc_smax,
                website_intent_min=loc_imin,
                website_intent_max=loc_imax,
                is_selected=True,
            )
        )
        if scope in ("city", "radius") and payload.state_region:
            st_smin, st_smax, st_imin, st_imax, _, _, _ = _estimate_illustrative_pair(
                scenarios,
                profile,
                india_profile,
                normalized_keyword=normalized_kw,
                is_b2b=is_b2b,
                category=category,
                scope="state",
                radius_km=None,
                use_exact_baseline=False,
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
    cn_smin, cn_smax, cn_imin, cn_imax, _, _, _ = _estimate_illustrative_pair(
        scenarios,
        profile,
        india_profile,
        normalized_keyword=normalized_kw,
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
        p_smin, p_smax, p_imin, p_imax, _, _, _ = _estimate_illustrative_pair(
            scenarios,
            peer_profile,
            india_profile,
            normalized_keyword=normalized_kw,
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
            illustrative_lost_share_pct_min=scenarios.lost_opportunity_share_pct_min,
            illustrative_lost_share_pct_max=scenarios.lost_opportunity_share_pct_max,
            verified_owner_buying_intent="Not verified",
        ),
        coverage=coverage,
        location_comparison=comparison,
        disclaimer=disclaimer,
    )
