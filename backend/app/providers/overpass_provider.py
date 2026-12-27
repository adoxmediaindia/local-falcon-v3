"""Real OpenStreetMap Overpass BusinessDiscoveryProvider with mirror failover and
Nominatim bounded-viewbox fallback (free, OSM ODbL-licensed, no Google API)."""

from __future__ import annotations

from dataclasses import asdict
import logging
import math
import re
import time
from typing import Any

import httpx

from app.core.cache import provider_cache
from app.core.config import Settings, get_settings
from app.providers.base import DiscoveredBusiness, ProviderHealth

logger = logging.getLogger(__name__)

# Backup official Overpass instances used if the primary endpoint fails or rate-limits
# (for example, shared cloud hosting IPs getting HTTP 429/504 from one instance).
_DEFAULT_OVERPASS_MIRRORS: tuple[str, ...] = (
    "https://lz4.overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
)

# Safe mapping from common search terms to OSM tags for higher precision in India & globally.
_KEYWORD_OSM_FILTERS: dict[str, list[tuple[str, str]]] = {
    "dental": [("amenity", "dentist"), ("healthcare", "dentist")],
    "dentist": [("amenity", "dentist"), ("healthcare", "dentist")],
    "doctor": [("amenity", "doctors"), ("healthcare", "doctor")],
    "clinic": [("amenity", "clinic"), ("healthcare", "clinic")],
    "hospital": [("amenity", "hospital"), ("healthcare", "hospital")],
    "pharmacy": [("amenity", "pharmacy"), ("shop", "chemist")],
    "medical": [("amenity", "pharmacy"), ("amenity", "clinic")],
    "optical": [("shop", "optician")],
    "cafe": [("amenity", "cafe")],
    "coffee": [("amenity", "cafe")],
    "restaurant": [("amenity", "restaurant")],
    "sweet": [("shop", "confectionery"), ("shop", "pastry")],
    "bakery": [("shop", "bakery")],
    "catering": [("amenity", "restaurant"), ("craft", "caterer")],
    "gym": [("leisure", "fitness_centre"), ("leisure", "sports_centre")],
    "fitness": [("leisure", "fitness_centre")],
    "salon": [("shop", "hairdresser"), ("shop", "beauty")],
    "spa": [("shop", "beauty"), ("leisure", "sauna")],
    "hotel": [("tourism", "hotel")],
    "school": [("amenity", "school")],
    "college": [("amenity", "college"), ("amenity", "university")],
    "coaching": [("amenity", "prep_school"), ("amenity", "training")],
    "tuition": [("amenity", "prep_school"), ("amenity", "training")],
    "bank": [("amenity", "bank")],
    "jewel": [("shop", "jewelry")],
    "hardware": [("shop", "hardware")],
    "furniture": [("shop", "furniture")],
    "electronics": [("shop", "electronics")],
    "mobile": [("shop", "mobile_phone")],
    "computer": [("shop", "computer")],
    "clothing": [("shop", "clothes")],
    "boutique": [("shop", "clothes"), ("shop", "boutique")],
    "grocery": [("shop", "supermarket"), ("shop", "convenience")],
    "supermarket": [("shop", "supermarket")],
    "book": [("shop", "books")],
    "stationery": [("shop", "stationery")],
    "car": [("shop", "car"), ("shop", "car_repair")],
    "auto": [("shop", "car_repair"), ("shop", "motorcycle")],
    "garage": [("shop", "car_repair")],
    "lawyer": [("office", "lawyer")],
    "advocate": [("office", "lawyer")],
    "accountant": [("office", "accountant")],
    "architect": [("office", "architect")],
    "interior": [("office", "interior_design"), ("shop", "interior_decoration")],
    "real estate": [("office", "estate_agent")],
    "travel": [("shop", "travel_agency"), ("office", "travel_agent")],
    "marketing": [("office", "advertising_agency"), ("office", "marketing")],
    "digital marketing": [("office", "advertising_agency")],
    "software": [("office", "it"), ("office", "company")],
    "printing": [("shop", "copyshop"), ("craft", "printer")],
    "photography": [("shop", "photo"), ("craft", "photographer")],
    "courier": [("amenity", "courier"), ("office", "courier")],
    "logistics": [("office", "logistics")],
    "plumber": [("craft", "plumber")],
    "electrician": [("craft", "electrician")],
    "solar": [("office", "energy_supplier"), ("craft", "electrician")],
}


def _escape_overpass_regex(value: str) -> str:
    return re.escape(value.strip())[:80]


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return 2 * radius * math.asin(min(1.0, math.sqrt(a)))


def _viewbox_for_radius(lat: float, lon: float, radius_km: float) -> tuple[float, float, float, float]:
    """Return (min_lon, min_lat, max_lon, max_lat) bounding box around point."""
    dlat = radius_km / 111.0
    dlon = radius_km / (111.0 * max(0.1, math.cos(math.radians(lat))))
    return (
        max(-180.0, lon - dlon),
        max(-90.0, lat - dlat),
        min(180.0, lon + dlon),
        min(90.0, lat + dlat),
    )


def _build_overpass_query(
    keyword: str, latitude: float, longitude: float, radius_meters: int, limit: int
) -> str:
    lower = keyword.lower()
    clauses: list[str] = []
    seen_pairs: set[tuple[str, str]] = set()
    for token, tag_pairs in _KEYWORD_OSM_FILTERS.items():
        if token in lower:
            for key, val in tag_pairs:
                if (key, val) not in seen_pairs:
                    seen_pairs.add((key, val))
                    clauses.append(
                        f'nwr["{key}"="{val}"](around:{radius_meters},{latitude},{longitude});'
                    )

    # Always include case-insensitive name match so arbitrary categories work honestly.
    safe_re = _escape_overpass_regex(keyword)
    if safe_re:
        clauses.append(
            f'nwr["name"~"{safe_re}",i](around:{radius_meters},{latitude},{longitude});'
        )

    union = "\n  ".join(clauses)
    return f"[out:json][timeout:10];\n(\n  {union}\n);\nout center {min(limit, 100)};"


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


def _parse_nominatim_address(address: dict[str, Any], display_name: str | None) -> str | None:
    parts = [
        address.get("house_number"),
        address.get("road"),
        address.get("suburb") or address.get("neighbourhood"),
        address.get("city") or address.get("town") or address.get("village"),
        address.get("state"),
        address.get("postcode"),
    ]
    cleaned = [str(p).strip() for p in parts if p]
    if cleaned:
        return ", ".join(cleaned)
    return display_name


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
            notes=(
                "Uses Overpass API with mirror failover and Nominatim bounded-viewbox "
                "OSM fallback when Overpass rate-limits shared cloud IPs."
            ),
        )

    def _overpass_endpoints(self) -> list[str]:
        candidates = [self._settings.OVERPASS_API_URL, *_DEFAULT_OVERPASS_MIRRORS]
        ordered: list[str] = []
        for url in candidates:
            cleaned = (url or "").strip()
            if cleaned and cleaned not in ordered:
                ordered.append(cleaned)
        return ordered

    def _discover_via_nominatim_fallback(
        self,
        keyword: str,
        *,
        latitude: float,
        longitude: float,
        effective_radius_km: int,
        limit: int,
    ) -> tuple[list[DiscoveredBusiness], str | None]:
        """Fallback to OSM Nominatim bounded POI search (with extratags) when Overpass fails."""
        min_lon, min_lat, max_lon, max_lat = _viewbox_for_radius(
            latitude, longitude, float(effective_radius_km)
        )
        endpoint = f"{self._settings.NOMINATIM_API_URL.rstrip('/')}/search"
        params = {
            "q": keyword.strip(),
            "format": "jsonv2",
            "addressdetails": 1,
            "extratags": 1,
            "viewbox": f"{min_lon:.5f},{max_lat:.5f},{max_lon:.5f},{min_lat:.5f}",
            "bounded": 1,
            "limit": min(max(limit, 1), 40),
        }
        try:
            with httpx.Client(
                timeout=min(self._settings.PROVIDER_TIMEOUT_SECONDS, 12.0),
                headers={"User-Agent": self._settings.PROVIDER_USER_AGENT},
            ) as client:
                response = client.get(endpoint, params=params)
                if response.status_code != 200:
                    return [], f"nominatim_http_{response.status_code}"
                items = response.json()

            if not isinstance(items, list):
                return [], "nominatim_invalid_json"

            businesses: list[DiscoveredBusiness] = []
            seen_ids: set[str] = set()
            for item in items:
                if not isinstance(item, dict):
                    continue
                lat_raw = item.get("lat")
                lon_raw = item.get("lon")
                try:
                    item_lat = float(lat_raw) if lat_raw is not None else None
                    item_lon = float(lon_raw) if lon_raw is not None else None
                except (TypeError, ValueError):
                    continue
                if item_lat is None or item_lon is None:
                    continue
                if _haversine_km(latitude, longitude, item_lat, item_lon) > effective_radius_km * 1.15:
                    continue

                addr = item.get("address") if isinstance(item.get("address"), dict) else {}
                extra = item.get("extratags") if isinstance(item.get("extratags"), dict) else {}
                display_name = str(item.get("display_name") or "").strip() or None
                raw_name = str(item.get("name") or "").strip()
                if not raw_name and display_name:
                    raw_name = display_name.split(",")[0].strip()
                if not raw_name:
                    continue

                osm_type = str(item.get("osm_type") or "node")
                osm_id = item.get("osm_id")
                source_rec_id = f"{osm_type}/{osm_id}" if osm_id is not None else None
                if source_rec_id and source_rec_id in seen_ids:
                    continue
                if source_rec_id:
                    seen_ids.add(source_rec_id)

                category = str(item.get("type") or item.get("category") or "").strip() or None
                if category == "yes":
                    category = str(item.get("category") or "").strip() or None
                website = extra.get("website") or extra.get("contact:website")
                phone = extra.get("phone") or extra.get("contact:phone")
                email = extra.get("email") or extra.get("contact:email")

                businesses.append(
                    DiscoveredBusiness(
                        business_name=raw_name[:240],
                        category=category[:120] if category else None,
                        address=_parse_nominatim_address(addr, display_name),
                        city=addr.get("city") or addr.get("town") or addr.get("village"),
                        district=addr.get("state_district") or addr.get("county"),
                        state=addr.get("state"),
                        latitude=item_lat,
                        longitude=item_lon,
                        phone=str(phone).strip()[:40] if phone else None,
                        email=str(email).strip()[:320] if email else None,
                        website_url=str(website).strip()[:500] if website else None,
                        source="osm_nominatim",
                        source_record_id=source_rec_id,
                    )
                )
                if len(businesses) >= limit:
                    break

            return businesses, None
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Nominatim fallback discovery failed: %s", type(exc).__name__)
            return [], f"nominatim_{type(exc).__name__.lower()}"

    def discover_radius(
        self,
        keyword: str,
        *,
        latitude: float,
        longitude: float,
        radius_km: int,
        limit: int = 50,
    ) -> list[DiscoveredBusiness]:
        # Cap public OSM around-radius query at 25km for fairness against public instances.
        effective_km = min(radius_km, 25)
        effective_meters = effective_km * 1000
        cache_key = (
            f"osm_disc:{keyword.strip().lower()}:{latitude:.3f}:{longitude:.3f}:"
            f"{effective_meters}:{limit}"
        )
        cached = provider_cache.get(cache_key)
        if isinstance(cached, list):
            try:
                return [
                    DiscoveredBusiness(**item)
                    for item in cached
                    if isinstance(item, dict)
                ]
            except TypeError:
                pass

        query = _build_overpass_query(
            keyword, latitude, longitude, effective_meters, limit
        )
        per_attempt_timeout = min(self._settings.PROVIDER_TIMEOUT_SECONDS, 10.0)
        errors: list[str] = []

        for idx, endpoint in enumerate(self._overpass_endpoints()):
            try:
                with httpx.Client(
                    timeout=per_attempt_timeout,
                    headers={"User-Agent": self._settings.PROVIDER_USER_AGENT},
                ) as client:
                    response = client.post(endpoint, data={"data": query})
                if response.status_code != 200:
                    err_tag = f"overpass_http_{response.status_code}"
                    errors.append(err_tag)
                    logger.warning(
                        "Overpass mirror %d returned HTTP %d",
                        idx + 1,
                        response.status_code,
                    )
                    if response.status_code in (429, 502, 503, 504):
                        time.sleep(0.4)
                    continue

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
                        or tags.get("craft")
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

                provider_cache.set(
                    cache_key, [asdict(b) for b in businesses], ttl_seconds=600
                )
                return businesses
            except (httpx.HTTPError, ValueError) as exc:
                err_tag = f"overpass_{type(exc).__name__.lower()}"
                errors.append(err_tag)
                logger.warning(
                    "Overpass mirror %d failed: %s",
                    idx + 1,
                    type(exc).__name__,
                )

        # Fallback: OSM Nominatim bounded-viewbox POI search (same ODbL license).
        logger.info(
            "Overpass mirrors unavailable (%s); trying Nominatim bounded fallback.",
            ", ".join(errors),
        )
        fallback_items, fallback_err = self._discover_via_nominatim_fallback(
            keyword,
            latitude=latitude,
            longitude=longitude,
            effective_radius_km=effective_km,
            limit=limit,
        )
        if fallback_err is None:
            provider_cache.set(
                cache_key, [asdict(b) for b in fallback_items], ttl_seconds=600
            )
            return fallback_items

        errors.append(fallback_err)
        summary = ", ".join(dict.fromkeys(errors))
        logger.warning("All OSM business discovery providers failed: %s", summary)
        raise RuntimeError(f"OSM business discovery unavailable ({summary}).")
