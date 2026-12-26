"""Ethical Website Opportunity Analyzer respecting robots.txt, SSRF guards, and rate limits.

Exact documented Website Status labels:
- Website Found
- Website Not Found in Available Data
- Website Improvement Opportunity
- Not Verified

Exact documented Opportunity Classifications:
- Website Missing in Available Data
- Website Improvement Required
- Website Opportunity High
- Website Opportunity Low
- Not Verified
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
import httpx

from app.core.config import Settings, get_settings
from app.providers.base import ProviderHealth, WebsiteAnalysisResult

logger = logging.getLogger(__name__)

_WHATSAPP_RE = re.compile(r"(wa\.me|api\.whatsapp\.com|whatsapp://)", re.IGNORECASE)
_PHONE_RE = re.compile(r"(tel:|\+?\d[\d\s\-()]{8,}\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_SERVICE_KEYWORDS = (
    "service",
    "services",
    "product",
    "products",
    "pricing",
    "portfolio",
    "about us",
    "solutions",
    "menu",
    "treatments",
    "packages",
)


def is_safe_public_url(url: str) -> tuple[bool, str | None]:
    """Block SSRF targets (non-http(s), localhost, private/loopback/link-local IPs)."""
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return False, "Malformed URL"

    if parsed.scheme not in ("http", "https"):
        return False, "Only http and https URLs are allowed"
    if not parsed.hostname:
        return False, "Missing hostname"

    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return False, "Localhost targets are blocked"

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror:
        return False, "DNS resolution failed"

    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                return False, "Private or reserved IP targets are blocked"
        except ValueError:
            return False, "Invalid resolved IP address"

    return True, None


def classify_website_outcome(
    *,
    website_url: str | None,
    reachable: bool | None,
    has_ssl: bool,
    mobile_viewport: bool,
    load_time_ms: float | None,
    title: str | None,
    meta_description: str | None,
    has_contact_info: bool,
    has_whatsapp_link: bool,
    has_enquiry_form: bool,
    has_product_or_service_info: bool,
) -> tuple[str, str, str, list[str]]:
    """Return (website_status_code, website_status_label, opportunity_classification, issues)."""
    if not website_url or not website_url.strip():
        return (
            "no_website",
            "Website Not Found in Available Data",
            "Website Missing in Available Data",
            ["No public website URL found in available listing data."],
        )

    if reachable is None:
        return (
            "unknown",
            "Not Verified",
            "Not Verified",
            ["Website could not be verified automatically."],
        )

    if reachable is False:
        return (
            "unreachable",
            "Website Improvement Opportunity",
            "Website Opportunity High",
            ["Website was unreachable during verification."],
        )

    issues: list[str] = []
    if not has_ssl:
        issues.append("Missing HTTPS / SSL encryption")
    if not mobile_viewport:
        issues.append("Missing responsive mobile viewport meta tag")
    if load_time_ms is not None and load_time_ms > 3000:
        issues.append("Slow initial response (> 3s)")
    if not title:
        issues.append("Missing HTML page title")
    if not meta_description:
        issues.append("Missing SEO meta description")
    if not has_contact_info:
        issues.append("No clear phone or email contact details found")
    if not has_whatsapp_link:
        issues.append("No WhatsApp quick-contact link found")
    if not has_enquiry_form:
        issues.append("No enquiry/contact form detected")
    if not has_product_or_service_info:
        issues.append("Limited product or service details on homepage")

    if len(issues) >= 5 or not has_ssl or not mobile_viewport:
        return (
            "needs_redesign",
            "Website Improvement Opportunity",
            "Website Opportunity High",
            issues,
        )
    if len(issues) >= 2:
        return (
            "needs_redesign",
            "Website Improvement Opportunity",
            "Website Improvement Required",
            issues,
        )
    return (
        "has_website",
        "Website Found",
        "Website Opportunity Low",
        issues,
    )


class HttpWebsiteAnalysisProvider:
    provider_id = "http_website_analyzer"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            category="website_analysis",
            configured=True,
            enabled=True,
            attribution="Direct public HTTP inspection (robots.txt compliant)",
            pricing_model="Free (internal)",
            india_coverage="Global public websites",
            notes="Enforces SSRF IP filtering, robots.txt checks, and strict request timeouts.",
        )

    def _is_allowed_by_robots(self, url: str) -> bool | None:
        parsed = urlsplit(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        try:
            with httpx.Client(
                timeout=4.0,
                follow_redirects=False,
                headers={"User-Agent": self._settings.PROVIDER_USER_AGENT},
            ) as client:
                resp = client.get(robots_url)
                if resp.status_code >= 400:
                    return True
                rp = RobotFileParser()
                rp.parse(resp.text.splitlines())
                return bool(rp.can_fetch(self._settings.PROVIDER_USER_AGENT, url))
        except httpx.HTTPError:
            return None

    def analyze(self, website_url: str | None) -> WebsiteAnalysisResult:
        if not website_url or not website_url.strip():
            code, label, opp, issues = classify_website_outcome(
                website_url=None,
                reachable=None,
                has_ssl=False,
                mobile_viewport=False,
                load_time_ms=None,
                title=None,
                meta_description=None,
                has_contact_info=False,
                has_whatsapp_link=False,
                has_enquiry_form=False,
                has_product_or_service_info=False,
            )
            return WebsiteAnalysisResult(
                website_url=None,
                reachable=None,
                http_status=None,
                has_ssl=False,
                mobile_viewport=False,
                load_time_ms=None,
                title=None,
                meta_description=None,
                has_contact_info=False,
                has_whatsapp_link=False,
                has_enquiry_form=False,
                has_product_or_service_info=False,
                website_status_code=code,
                website_status_label=label,
                opportunity_classification=opp,
                issues=issues,
                robots_allowed=None,
            )

        normalized = website_url.strip()
        if not normalized.startswith(("http://", "https://")):
            normalized = f"https://{normalized}"

        safe, reason = is_safe_public_url(normalized)
        if not safe:
            return WebsiteAnalysisResult(
                website_url=normalized,
                reachable=None,
                http_status=None,
                has_ssl=normalized.startswith("https://"),
                mobile_viewport=False,
                load_time_ms=None,
                title=None,
                meta_description=None,
                has_contact_info=False,
                has_whatsapp_link=False,
                has_enquiry_form=False,
                has_product_or_service_info=False,
                website_status_code="unknown",
                website_status_label="Not Verified",
                opportunity_classification="Not Verified",
                issues=[f"Verification skipped: {reason}."],
                robots_allowed=None,
            )

        robots_allowed = self._is_allowed_by_robots(normalized)
        if robots_allowed is False:
            return WebsiteAnalysisResult(
                website_url=normalized,
                reachable=None,
                http_status=None,
                has_ssl=normalized.startswith("https://"),
                mobile_viewport=False,
                load_time_ms=None,
                title=None,
                meta_description=None,
                has_contact_info=False,
                has_whatsapp_link=False,
                has_enquiry_form=False,
                has_product_or_service_info=False,
                website_status_code="unknown",
                website_status_label="Not Verified",
                opportunity_classification="Not Verified",
                issues=["Automated access disallowed by robots.txt."],
                robots_allowed=False,
            )

        started = time.perf_counter()
        try:
            with httpx.Client(
                timeout=min(self._settings.PROVIDER_TIMEOUT_SECONDS, 8.0),
                follow_redirects=False,
                headers={"User-Agent": self._settings.PROVIDER_USER_AGENT},
            ) as client:
                resp = client.get(normalized)
                # Follow up to 2 safe redirects manually (SSRF-checked each hop)
                hops = 0
                current_url = normalized
                while resp.is_redirect and hops < 2:
                    loc = resp.headers.get("Location")
                    if not loc:
                        break
                    next_url = urljoin(current_url, loc)
                    next_safe, _ = is_safe_public_url(next_url)
                    if not next_safe:
                        break
                    current_url = next_url
                    resp = client.get(current_url)
                    hops += 1

            load_ms = round((time.perf_counter() - started) * 1000.0, 1)
            has_ssl = str(resp.url).startswith("https://")
            reachable = resp.status_code < 400
            html = resp.text[:250_000] if reachable else ""
            soup = BeautifulSoup(html, "html.parser") if html else None

            title = soup.title.get_text(strip=True)[:200] if soup and soup.title else None
            desc_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)}) if soup else None
            meta_description = (
                str(desc_tag.get("content", "")).strip()[:300] or None
                if desc_tag
                else None
            )
            viewport_tag = soup.find("meta", attrs={"name": re.compile("^viewport$", re.I)}) if soup else None
            mobile_viewport = viewport_tag is not None
            raw_text = soup.get_text(" ", strip=True) if soup else ""
            has_contact_info = bool(_PHONE_RE.search(html) or _EMAIL_RE.search(raw_text))
            has_whatsapp_link = bool(_WHATSAPP_RE.search(html))
            has_enquiry_form = bool(soup and soup.find("form"))
            lower_text = raw_text.lower()
            has_service_info = any(kw in lower_text for kw in _SERVICE_KEYWORDS)

            code, label, opp, issues = classify_website_outcome(
                website_url=str(resp.url),
                reachable=reachable,
                has_ssl=has_ssl,
                mobile_viewport=mobile_viewport,
                load_time_ms=load_ms,
                title=title,
                meta_description=meta_description,
                has_contact_info=has_contact_info,
                has_whatsapp_link=has_whatsapp_link,
                has_enquiry_form=has_enquiry_form,
                has_product_or_service_info=has_service_info,
            )
            return WebsiteAnalysisResult(
                website_url=str(resp.url),
                reachable=reachable,
                http_status=resp.status_code,
                has_ssl=has_ssl,
                mobile_viewport=mobile_viewport,
                load_time_ms=load_ms,
                title=title,
                meta_description=meta_description,
                has_contact_info=has_contact_info,
                has_whatsapp_link=has_whatsapp_link,
                has_enquiry_form=has_enquiry_form,
                has_product_or_service_info=has_service_info,
                website_status_code=code,
                website_status_label=label,
                opportunity_classification=opp,
                issues=issues,
                robots_allowed=robots_allowed,
            )
        except httpx.HTTPError as exc:
            logger.info("Website analysis unreachable for host: %s", type(exc).__name__)
            code, label, opp, issues = classify_website_outcome(
                website_url=normalized,
                reachable=False,
                has_ssl=normalized.startswith("https://"),
                mobile_viewport=False,
                load_time_ms=None,
                title=None,
                meta_description=None,
                has_contact_info=False,
                has_whatsapp_link=False,
                has_enquiry_form=False,
                has_product_or_service_info=False,
            )
            return WebsiteAnalysisResult(
                website_url=normalized,
                reachable=False,
                http_status=None,
                has_ssl=normalized.startswith("https://"),
                mobile_viewport=False,
                load_time_ms=None,
                title=None,
                meta_description=None,
                has_contact_info=False,
                has_whatsapp_link=False,
                has_enquiry_form=False,
                has_product_or_service_info=False,
                website_status_code=code,
                website_status_label=label,
                opportunity_classification=opp,
                issues=issues,
                robots_allowed=robots_allowed,
            )
