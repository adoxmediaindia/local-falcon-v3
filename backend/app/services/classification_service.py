"""Keyword normalization, related keyword suggestions, and B2B/B2C classifier."""

from __future__ import annotations

import re

_B2B_TERMS = frozenset(
    {
        "b2b",
        "wholesale",
        "wholesaler",
        "manufacturer",
        "manufacturing",
        "supplier",
        "suppliers",
        "distributor",
        "distributors",
        "industrial",
        "factory",
        "export",
        "exporter",
        "importer",
        "packaging",
        "logistics",
        "freight",
        "warehouse",
        "warehousing",
        "machinery",
        "equipment",
        "erp",
        "saas",
        "software",
        "agency",
        "consulting",
        "consultant",
        "accounting",
        "chartered",
        "corporate",
        "commercial",
        "vendor",
        "fabricator",
        "engineering",
        "construction",
        "contractor",
        "bulk",
        "oem",
        "raw material",
        "chemicals",
        "steel",
        "textile mill",
        "printing press",
        "thok",
        "उद्योग",
        "निर्माता",
        "थोक",
        "आपूर्तिकर्ता",
        "पैकेजिंग",
        "मशीनरी",
    }
)

_B2C_TERMS = frozenset(
    {
        "b2c",
        "clinic",
        "clinics",
        "dental",
        "dentist",
        "hospital",
        "doctor",
        "salon",
        "spa",
        "parlour",
        "parlor",
        "gym",
        "fitness",
        "yoga",
        "cafe",
        "restaurant",
        "bakery",
        "hotel",
        "resort",
        "boutique",
        "jewellery",
        "jewelry",
        "grocery",
        "supermarket",
        "pharmacy",
        "medical store",
        "school",
        "coaching",
        "tuition",
        "preschool",
        "daycare",
        "wedding",
        "photographer",
        "plumber",
        "electrician",
        "repair",
        "tailor",
        "florist",
        "pet",
        "veterinary",
        "retail",
        "showroom",
        "optician",
        "डेंटल",
        "क्लिनिक",
        "डॉक्टर",
        "सैलून",
        "जिम",
        "कैफे",
        "रेस्टोरेंट",
        "स्कूल",
        "कोचिंग",
        "फार्मेसी",
    }
)

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_keyword(raw: str) -> str:
    """Lowercase, trim, and collapse whitespace without stripping Devanagari/Unicode."""
    return _WHITESPACE_RE.sub(" ", raw.strip().lower())


def classify_business_type(keyword: str, requested_mode: str = "auto") -> str:
    """Classify a keyword as b2b or b2c when requested_mode == 'auto'.

    If the user manually picked 'b2b' or 'b2c', the manual override is returned
    verbatim. When auto cannot find a strong signal, defaults to 'b2c' only if
    clearly consumer-oriented; otherwise returns 'auto' honestly (no guessing).
    """
    if requested_mode in ("b2b", "b2c"):
        return requested_mode

    norm = normalize_keyword(keyword)
    b2b_score = sum(1 for term in _B2B_TERMS if term in norm)
    b2c_score = sum(1 for term in _B2C_TERMS if term in norm)

    if b2b_score > b2c_score:
        return "b2b"
    if b2c_score > b2b_score:
        return "b2c"
    return "auto"


def suggest_related_keywords(keyword: str, language: str = "en") -> list[str]:
    """Generate deterministic search-intent modifier variations (NOT search volumes)."""
    base = normalize_keyword(keyword)
    if not base:
        return []

    if language == "hi":
        return [
            f"{base} पास में",
            f"सर्वश्रेष्ठ {base}",
            f"{base} सेवा",
            f"{base} संपर्क नंबर",
        ]

    return [
        f"{base} near me",
        f"best {base}",
        f"{base} services",
        f"{base} contact",
    ]
