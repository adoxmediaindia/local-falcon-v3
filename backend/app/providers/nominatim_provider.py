"""OSM Nominatim GeocodingProvider implementation."""

from __future__ import annotations

from dataclasses import asdict
import logging

import httpx

from app.core.cache import provider_cache
from app.core.config import Settings, get_settings
from app.providers.base import GeocodeMatch, ProviderHealth

logger = logging.getLogger(__name__)


class NominatimGeocodingProvider:
    provider_id = "osm_nominatim"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="geocoding",
            configured=True,
            enabled=True,
            attribution="© OpenStreetMap contributors (ODbL)",
            pricing_model="Free public API (max 1 req/s, User-Agent required)",
            india_coverage="Strong coverage for states, districts, cities, and major localities",
        )

    def search(
        self,
        query: str,
        *,
        language: str = "en",
        limit: int = 5,
    ) -> list[GeocodeMatch]:
        cleaned = query.strip()
        if len(cleaned) < 2:
            return []

        cache_key = f"nominatim:{cleaned.lower()}:{language}:{limit}"
        cached = provider_cache.get(cache_key)
        if isinstance(cached, list):
            try:
                return [GeocodeMatch(**item) for item in cached if isinstance(item, dict)]
            except TypeError:
                pass

        endpoint = f"{self._settings.NOMINATIM_API_URL.rstrip('/')}/search"
        params = {
            "q": cleaned,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": min(max(limit, 1), 10),
            "accept-language": language,
        }
        try:
            with httpx.Client(
                timeout=self._settings.PROVIDER_TIMEOUT_SECONDS,
                headers={"User-Agent": self._settings.PROVIDER_USER_AGENT},
            ) as client:
                response = client.get(endpoint, params=params)
                response.raise_for_status()
                items = response.json()

            matches: list[GeocodeMatch] = []
            for item in items:
                lat = float(item["lat"])
                lon = float(item["lon"])
                matches.append(
                    GeocodeMatch(
                        label=str(item.get("display_name", cleaned)),
                        location_type=item.get("type"),
                        latitude=lat,
                        longitude=lon,
                        provider_id=self.provider_id,
                    )
                )
            provider_cache.set(cache_key, [asdict(m) for m in matches], ttl_seconds=1800)
            return matches
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("Nominatim geocoding failed: %s", type(exc).__name__)
            return []
