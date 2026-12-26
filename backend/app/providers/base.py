"""Abstract provider protocols for replaceable external data integrations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ProviderHealth:
    provider_id: str
    category: str
    configured: bool
    enabled: bool
    attribution: str
    pricing_model: str
    india_coverage: str
    notes: str | None = None


@dataclass(frozen=True)
class KeywordMetricResult:
    provider_id: str
    keyword: str
    search_volume_min: int | None
    search_volume_max: int | None
    source_period: str | None
    confidence: str
    geographic_coverage: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DiscoveredBusiness:
    business_name: str
    category: str | None
    address: str | None
    city: str | None
    district: str | None
    state: str | None
    latitude: float | None
    longitude: float | None
    phone: str | None
    email: str | None
    website_url: str | None
    source: str
    source_record_id: str | None


@dataclass(frozen=True)
class GeocodeMatch:
    label: str
    location_type: str | None
    latitude: float
    longitude: float
    provider_id: str


@dataclass(frozen=True)
class WebsiteAnalysisResult:
    website_url: str | None
    reachable: bool | None
    http_status: int | None
    has_ssl: bool
    mobile_viewport: bool
    load_time_ms: float | None
    title: str | None
    meta_description: str | None
    has_contact_info: bool
    has_whatsapp_link: bool
    has_enquiry_form: bool
    has_product_or_service_info: bool
    website_status_code: str
    website_status_label: str
    opportunity_classification: str
    issues: list[str] = field(default_factory=list)
    robots_allowed: bool | None = None


class KeywordDataProvider(Protocol):
    provider_id: str
    def health(self) -> ProviderHealth: ...
    def fetch_metrics(
        self, keyword: str, *, location_name: str, language: str = "en"
    ) -> KeywordMetricResult | None: ...


class BusinessDiscoveryProvider(Protocol):
    provider_id: str
    def health(self) -> ProviderHealth: ...
    def discover_radius(
        self, keyword: str, *, latitude: float, longitude: float, radius_km: int, limit: int = 50
    ) -> list[DiscoveredBusiness]: ...


class GeocodingProvider(Protocol):
    provider_id: str
    def health(self) -> ProviderHealth: ...
    def search(self, query: str, *, language: str = "en", limit: int = 5) -> list[GeocodeMatch]: ...


class WebsiteAnalysisProvider(Protocol):
    provider_id: str
    def health(self) -> ProviderHealth: ...
    def analyze(self, website_url: str | None) -> WebsiteAnalysisResult: ...
