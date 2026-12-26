"""Central provider registry exposing replaceable integrations and health diagnostics."""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.providers.base import ProviderHealth
from app.providers.dataforseo_provider import DataForSEOKeywordProvider
from app.providers.nominatim_provider import NominatimGeocodingProvider
from app.providers.overpass_provider import OverpassBusinessDiscoveryProvider
from app.providers.website_analyzer import HttpWebsiteAnalysisProvider


class ProviderRegistry:
    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        self.keyword_provider = DataForSEOKeywordProvider(cfg)
        self.discovery_provider = OverpassBusinessDiscoveryProvider(cfg)
        self.geocoding_provider = NominatimGeocodingProvider(cfg)
        self.website_analyzer = HttpWebsiteAnalysisProvider(cfg)

    def all_health(self) -> list[ProviderHealth]:
        return [
            self.keyword_provider.health(),
            self.discovery_provider.health(),
            self.geocoding_provider.health(),
            self.website_analyzer.health(),
        ]


def get_provider_registry(settings: Settings | None = None) -> ProviderRegistry:
    return ProviderRegistry(settings)
