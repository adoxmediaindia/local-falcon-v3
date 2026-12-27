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


def _term_matches(term: str, norm_text: str) -> bool:
    """Match ASCII terms on word boundaries to prevent substring false positives
    (e.g., 'spa' must not match 'spare parts', 'pet' must not match 'petrochemical',
    'erp' must not match 'enterprise'). Unicode/Devanagari terms match directly.
    """
    if term.isascii():
        # Allow simple plural/suffix on single words only when len >= 4
        if " " not in term and len(term) >= 4:
            return re.search(rf"\b{re.escape(term)}(?:s|es|ing)?\b", norm_text) is not None
        return re.search(rf"\b{re.escape(term)}\b", norm_text) is not None
    return term in norm_text


def classify_business_type(keyword: str, requested_mode: str = "auto") -> str:
    """Classify a keyword as b2b or b2c when requested_mode == 'auto'.

    If the user manually picked 'b2b' or 'b2c', the manual override is returned
    verbatim. Uses word-boundary matching for ASCII terms so words like 'spa'
    do not misfire on 'spare parts' or 'pet' on 'petrochemical'.
    """
    if requested_mode in ("b2b", "b2c"):
        return requested_mode

    norm = normalize_keyword(keyword)
    b2b_score = sum(1 for term in _B2B_TERMS if _term_matches(term, norm))
    b2c_score = sum(1 for term in _B2C_TERMS if _term_matches(term, norm))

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


_CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Manufacturing & Industrial", ("manufacturer", "manufacturing", "factory", "industrial", "machinery", "equipment", "fabricator", "oem", "निर्माता", "उद्योग", "मशीनरी")),
    ("Wholesale & Distribution", ("wholesaler", "wholesale", "distributor", "distributors", "supplier", "suppliers", "bulk", "thok", "थोक", "आपूर्तिकर्ता")),
    ("Export & Import Trade", ("exporter", "export", "importer", "import", "freight", "logistics", "warehouse")),
    ("Healthcare & Dental", ("dental", "dentist", "clinic", "hospital", "doctor", "pharmacy", "medical", "optician", "डेंटल", "क्लिनिक", "डॉक्टर", "फार्मेसी")),
    ("Hospitality & Food", ("restaurant", "cafe", "bakery", "hotel", "resort", "catering", "coffee", "sweet", "रेस्टोरेंट", "कैफे")),
    ("Fitness & Wellness", ("gym", "fitness", "yoga", "wellness", "जिम")),
    ("Beauty & Personal Care", ("salon", "spa", "parlour", "parlor", "beauty", "सैलून")),
    ("Education & Training", ("school", "college", "coaching", "tuition", "preschool", "academy", "स्कूल", "कोचिंग")),
    ("Retail & Local Commerce", ("boutique", "jewel", "grocery", "supermarket", "clothing", "furniture", "hardware", "electronics", "mobile", "showroom")),
    ("Technology & B2B Services", ("software", "saas", "erp", "agency", "marketing", "consulting", "consultant", "accounting", "lawyer", "advocate", "architect", "interior")),
)


def classify_keyword_category(keyword: str) -> str:
    """Map a normalized keyword to a business category label."""
    norm = normalize_keyword(keyword)
    for label, terms in _CATEGORY_RULES:
        if any(term in norm for term in terms):
            return label
    return "General Local Business"
