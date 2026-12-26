"""DataForSEO KeywordDataProvider adapter (strictly env-configured, never fabricates).

Setup required to enable live paid keyword demand data:
  1. Create a DataForSEO account (paid pay-per-request API; never auto-billed).
  2. Set in backend/.env (or backend/.env.prod):
       DATAFORSEO_LOGIN="<api_login>"
       DATAFORSEO_PASSWORD="<api_password>"
  3. Never hardcode credentials or call paid endpoints without explicit approval.
"""

from __future__ import annotations

from dataclasses import asdict
import logging
import time

import httpx

from app.core.cache import provider_cache
from app.core.config import Settings, get_settings
from app.providers.base import KeywordMetricResult, ProviderHealth

logger = logging.getLogger(__name__)

# Official Google Ads / DataForSEO geo-location code for India national targeting.
INDIA_LOCATION_CODE = 2356
_NON_RETRYABLE_HTTP_STATUS = frozenset({400, 401, 402, 403, 404})


class DataForSEOKeywordProvider:
    provider_id = "dataforseo_keywords"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="keyword_data",
            configured=self._settings.is_dataforseo_configured,
            enabled=self._settings.is_dataforseo_configured,
            attribution="DataForSEO (Licensed API)",
            pricing_model="Paid pay-per-request (credentials required; never billed automatically)",
            india_coverage="Yes — India national (code 2356), state, and city-level locations",
            notes=(
                "Requires DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD in backend/.env. "
                "When unset, metrics remain intentionally empty (never fabricated)."
            ),
        )

    @staticmethod
    def _build_location_clause(location_name: str) -> dict[str, object]:
        cleaned = (location_name or "").strip()
        if not cleaned or cleaned.lower() == "india":
            return {"location_code": INDIA_LOCATION_CODE}
        # Normalize local Indian city/district targeting to DataForSEO format
        if "india" not in cleaned.lower():
            return {"location_name": f"{cleaned},India"}
        return {"location_name": cleaned}

    def fetch_metrics(
        self,
        keyword: str,
        *,
        location_name: str,
        language: str = "en",
    ) -> KeywordMetricResult | None:
        if not self._settings.is_dataforseo_configured:
            return None

        cleaned_kw = " ".join(keyword.strip().split())
        if not cleaned_kw:
            return None

        loc_clause = self._build_location_clause(location_name)
        lang_code = "hi" if language == "hi" else "en"
        loc_cache_token = str(loc_clause.get("location_code") or loc_clause.get("location_name")).lower()
        cache_key = f"dfs:{cleaned_kw.lower()}:{loc_cache_token}:{lang_code}"

        cached = provider_cache.get(cache_key)
        if isinstance(cached, dict) and cached.get("provider_id") == self.provider_id:
            try:
                return KeywordMetricResult(**cached)
            except TypeError:
                pass

        login = self._settings.DATAFORSEO_LOGIN or ""
        password = (
            self._settings.DATAFORSEO_PASSWORD.get_secret_value()
            if self._settings.DATAFORSEO_PASSWORD is not None
            else ""
        )
        endpoint = (
            f"{self._settings.DATAFORSEO_BASE_URL.rstrip('/')}"
            "/v3/keywords_data/google_ads/search_volume/live"
        )
        # Cost control: strictly 1 keyword per request + 24h response cache.
        payload = [
            {
                "keywords": [cleaned_kw],
                "language_code": lang_code,
                **loc_clause,
            }
        ]

        last_error: str | None = None
        max_attempts = max(1, self._settings.PROVIDER_MAX_RETRIES + 1)
        for attempt in range(max_attempts):
            try:
                with httpx.Client(
                    timeout=self._settings.PROVIDER_TIMEOUT_SECONDS,
                    headers={"User-Agent": self._settings.PROVIDER_USER_AGENT},
                ) as client:
                    response = client.post(
                        endpoint,
                        json=payload,
                        auth=(login, password),
                    )
                if response.status_code in _NON_RETRYABLE_HTTP_STATUS:
                    logger.warning(
                        "DataForSEO rejected request (HTTP %d); not retrying.",
                        response.status_code,
                    )
                    return None
                if response.status_code == 429 or response.status_code >= 500:
                    last_error = f"HTTP_{response.status_code}"
                    if attempt + 1 < max_attempts:
                        time.sleep(min(2.0 * (attempt + 1), 5.0))
                        continue
                    return None

                response.raise_for_status()
                data = response.json()

                # Validate DataForSEO task-level status codes (20000 = Ok)
                api_status = data.get("status_code")
                if api_status not in (None, 20000):
                    logger.warning(
                        "DataForSEO API status_code=%s (%s)",
                        api_status,
                        data.get("status_message", ""),
                    )
                    return None

                tasks = data.get("tasks") or []
                if not tasks:
                    return None
                task = tasks[0]
                if task.get("status_code") not in (None, 20000):
                    logger.warning(
                        "DataForSEO task status_code=%s",
                        task.get("status_code"),
                    )
                    return None

                results = task.get("result") or []
                if not results:
                    return None
                item = results[0]
                vol = item.get("search_volume")
                if vol is None:
                    return None

                vol_int = max(0, int(vol))
                # Preserve monthly search volatility range when monthly_searches is provided
                monthly_vals = [
                    max(0, int(m["search_volume"]))
                    for m in (item.get("monthly_searches") or [])
                    if isinstance(m, dict) and m.get("search_volume") is not None
                ]
                vol_min = min(monthly_vals) if monthly_vals else vol_int
                vol_max = max(monthly_vals) if monthly_vals else vol_int

                metric = KeywordMetricResult(
                    provider_id=self.provider_id,
                    keyword=cleaned_kw,
                    search_volume_min=vol_min,
                    search_volume_max=vol_max,
                    source_period="monthly_avg_12m",
                    confidence="medium" if len(monthly_vals) >= 6 else "low",
                    geographic_coverage={
                        **loc_clause,
                        "language": lang_code,
                        "monthly_points": len(monthly_vals),
                    },
                )
                # Cache for 24h to control API costs across repeated searches
                provider_cache.set(cache_key, asdict(metric), ttl_seconds=86400)
                return metric
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                last_error = type(exc).__name__
                if attempt + 1 < max_attempts:
                    time.sleep(min(1.0 * (attempt + 1), 3.0))

        logger.warning(
            "DataForSEO request failed after %d attempt(s): %s",
            max_attempts,
            last_error or "UnknownError",
        )
        return None
