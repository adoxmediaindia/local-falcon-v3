"""Real OpenStreetMap Overpass BusinessDiscoveryProvider (free, OSM-licensed, no Google API)."""

from __future__ import annotations

from dataclasses import asdict
import logging
import re
from typing import Any

import httpx

from app.core.cache import provider_cache
from app.core.config import Settings, get_settings
from app.providers.base import DiscoveredBusiness, ProviderHealth

logger = logging.getLogger(__name__)

# Safe mapping from common search terms to OSM tags for higher precision in India & globally.
_KEYWORD_OSM_FILTERS: dict[str, list[tuple[str, str]]] = {
    "dental": [("amenity", "dentist"), ("healthcare", "dentist")],
    "dentist": [("amenity", "dentist"), ("healthcare", "dentist")],
    "clinic": [("amenity", "clinic"), ("healthcare", "clinic")],
    "hospital": [("amenity", "hospital")],
    "pharmacy": [("amenity", "pharmacy")],
    "cafe": [("amenity", "cafe")],
    "restaurant": [("amenity", "restaurant")],
    "bakery": [("shop", "bakery")],
    "gym": [("leisure", "fitness_centre")],
    "salon": [("shop", "hairdresser"), ("shop", "beauty")],
    "hotel": [("tourism", "hotel")],
    "school": [("amenity", "school")],
    "bank": [("amenity", "bank")],
    "jewel": [("shop", "jewelry")],
}


def _escape_overpass_regex(value: str) -> str:
    return re.escape(value.strip())[:80]


def _build_overpass_query(
    keyword: str, latitude: float, longitude: float, radius_meters: int, limit: int
) -> str:
    lower = keyword.lower()
    clauses: list[str] = []
    for token, tag_pairs in _KEYWORD_OSM_FILTERS.items():
        if token in lower:
            for key, val in tag_pairs:
                clauses.append(f'nwr["{key}"="{val}"](around:{radius_meters},{latitude},{longitude});')

    # Always include case-insensitive name match so arbitrary categories work honestly.
    safe_re = _escape_overpass_regex(keyword)
    if safe_re:
        clauses.append(f'nwr["name"~"{safe_re}",i](around:{radius_meters},{latitude},{longitude});')

    union = "\n  ".join(clauses)
    return f"[out:json][timeout:12];\n(\n  {union}\n);\nout center {min(limit, 100)};"


def _parse_address(tags: dict[str, Any]) -> str | None:
    parts = [
        tags.get("addr:housenumber"),
        tags.get("addr:street"),
        tags.get("addr:suburb") or tags.get("addr:neighbourhood"),
        tags.get("addr:city") or tags.get("addr:town"),
        tags.get("addr:state"),
        tags.get("addr:postcode"),
    ]
    cleaned = [str(p).strip() for p in parts if p]
    return ", ".join(cleaned) if cleaned else tags.get("addr:full")


class OverpassBusinessDiscoveryProvider:
    provider_id = "osm_overpass"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="business_discovery",
            configured=True,
            enabled=True,
            attribution="© OpenStreetMap contributors (ODbL)",
            pricing_model="Free community API (respect fair-use rate limits)",
            india_coverage="Good for urban POIs; sparse in some rural/small-town categories",
            notes="Uses Overpass API with timeouts, retries, and response caching.",
        )

    def discover_radius(
        self,
        keyword: str,
        *,
        latitude: float,
        longitude: float,
        radius_km: int,
        limit: int = 50,
    ) -> list[DiscoveredBusiness]:
        # Cap Overpass around-radius query at 25km for fairness against public instance
        effective_meters = min(radius_km, 25) * 1000
        cache_key = f"overpass:{keyword.lower()}:{latitude:.3f}:{longitude:.3f}:{effective_meters}:{limit}"
        cached = provider_cache.get(cache_key)
        if isinstance(cached, list):
            try:
                return [DiscoveredBusiness(**item) for item in cached if isinstance(item, dict)]
            except TypeError:
                pass

        query = _build_overpass_query(
            keyword, latitude, longitude, effective_meters, limit
        )

        last_exc: Exception | None = None
        for _ in range(self._settings.PROVIDER_MAX_RETRIES + 1):
            try:
                with httpx.Client(
                    timeout=self._settings.PROVIDER_TIMEOUT_SECONDS,
                    headers={"User-Agent": self._settings.PROVIDER_USER_AGENT},
                ) as client:
                    response = client.post(
                        self._settings.OVERPASS_API_URL,
                        data={"data": query},
                    )
                    response.raise_for_status()
                    data = response.json()

                elements = data.get("elements") or []
                businesses: list[DiscoveredBusiness] = []
                for el in elements:
                    tags = el.get("tags") or {}
                    name = tags.get("name")
                    if not name:
                        continue
                    lat = el.get("lat") or (el.get("center") or {}).get("lat")
                    lon = el.get("lon") or (el.get("center") or {}).get("lon")
                    category = (
                        tags.get("amenity")
                        or tags.get("shop")
                        or tags.get("healthcare")
                        or tags.get("office")
                        or tags.get("tourism")
                        or tags.get("leisure")
                    )
                    website = tags.get("website") or tags.get("contact:website")
                    phone = tags.get("phone") or tags.get("contact:phone")
                    email = tags.get("email") or tags.get("contact:email")
                    el_type = el.get("type", "node")
                    el_id = el.get("id")
                    businesses.append(
                        DiscoveredBusiness(
                            business_name=str(name).strip()[:240],
                            category=str(category).strip()[:120] if category else None,
                            address=_parse_address(tags),
                            city=tags.get("addr:city") or tags.get("addr:town"),
                            district=tags.get("addr:district"),
                            state=tags.get("addr:state"),
                            latitude=float(lat) if lat is not None else None,
                            longitude=float(lon) if lon is not None else None,
                            phone=str(phone).strip()[:40] if phone else None,
                            email=str(email).strip()[:320] if email else None,
                            website_url=str(website).strip()[:500] if website else None,
                            source=self.provider_id,
                            source_record_id=f"{el_type}/{el_id}" if el_id is not None else None,
                        )
                    )
                    if len(businesses) >= limit:
                        break

                provider_cache.set(cache_key, [asdict(b) for b in businesses], ttl_seconds=600)
                return businesses
            except (httpx.HTTPError, ValueError) as exc:
                last_exc = exc

        logger.warning(
            "Overpass discovery failed after retries: %s",
            type(last_exc).__name__ if last_exc else "UnknownError",
        )
        raise RuntimeError(
            f"OSM Overpass discovery unavailable ({type(last_exc).__name__})."
        )
