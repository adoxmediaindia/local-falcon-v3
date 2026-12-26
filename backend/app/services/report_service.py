"""Branded ReportLab PDF generator for LOCAL FALCON V3.

- English reports use crisp ReportLab Paragraph/Table layout.
- Hindi reports (and any text containing Devanagari characters) use HarfBuzz
  OpenType shaping via ``devanagari_text`` with bundled SIL OFL 1.1
  Noto Sans Devanagari TTF fonts so matras and conjuncts shape accurately.
- Security invariant: NEVER exposes the internal demand estimation multiplier or formula.
"""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.competitor import Competitor
from app.models.search_metric import SearchMetric
from app.models.search_query import SearchQuery
from app.services.devanagari_text import (
    ShapedDevanagariParagraph,
    contains_devanagari,
)

_NAVY = colors.HexColor("#0f2547")
_BLUE = colors.HexColor("#1d4ed8")
_LIGHT_BG = colors.HexColor("#f1f5f9")
_BORDER = colors.HexColor("#cbd5e1")
_TEXT_DARK = colors.HexColor("#0f172a")
_TEXT_BODY = colors.HexColor("#1e293b")
_TEXT_MUTED = colors.HexColor("#475569")

_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "search_overview": "Search Overview",
        "keyword": "Keyword",
        "search_id": "Search ID",
        "segment": "Segment",
        "status": "Status",
        "targeting": "Targeting",
        "language": "Language",
        "generated": "Generated",
        "category": "Category",
        "demand_heading": "Market Demand Estimates",
        "provider": "Provider",
        "est_volume": "Est. Monthly Search Volume",
        "est_demand": "Est. Website Demand",
        "confidence": "Confidence",
        "period": "Period",
        "not_available": "Not available",
        "no_metrics": (
            "No verified search volume metrics are currently available for this search. "
            "Estimated values are intentionally omitted rather than fabricated."
        ),
        "biz_heading": "Discovered Businesses & Website Opportunities",
        "biz_name": "Business Name",
        "website_status": "Website Status",
        "opportunity": "Opportunity",
        "source": "Source",
        "no_biz": "No business records have been discovered for this search yet.",
        "rec_heading": "Recommendations",
        "rec_body": (
            "Prioritize outreach to verified listings marked 'Website Missing in Available Data' "
            "({missing} identified) after manual verification.\n"
            "Review listings flagged for website improvements ({improve} identified) for HTTPS, "
            "mobile responsiveness, SEO metadata, and WhatsApp/enquiry conversion.\n"
            "Never assume a business owner wants a website without direct confirmation."
        ),
        "disclaimer_prefix": "Disclaimer: ",
    },
    "hi": {
        "search_overview": "खोज विवरण (Search Overview)",
        "keyword": "कीवर्ड",
        "search_id": "खोज आईडी",
        "segment": "व्यवसाय प्रकार",
        "status": "स्थिति",
        "targeting": "भौगोलिक क्षेत्र",
        "language": "भाषा",
        "generated": "रिपोर्ट तिथि",
        "category": "श्रेणी",
        "demand_heading": "बाजार मांग अनुमान (Market Demand)",
        "provider": "डेटा स्रोत",
        "est_volume": "अनुमानित मासिक खोज मात्रा",
        "est_demand": "अनुमानित वेबसाइट मांग",
        "confidence": "विश्वसनीयता",
        "period": "अवधि",
        "not_available": "उपलब्ध नहीं",
        "no_metrics": (
            "इस खोज के लिए अभी कोई सत्यापित मासिक खोज मात्रा उपलब्ध नहीं है। "
            "कोई भी अनुमानित या काल्पनिक संख्या नहीं दिखाई गई है।"
        ),
        "biz_heading": "खोजे गए व्यवसाय एवं वेबसाइट अवसर",
        "biz_name": "व्यवसाय का नाम",
        "website_status": "वेबसाइट स्थिति",
        "opportunity": "अवसर वर्गीकरण",
        "source": "स्रोत",
        "no_biz": "इस खोज के लिए अभी कोई व्यवसाय रिकॉर्ड नहीं मिला है।",
        "rec_heading": "सुझाव (Recommendations)",
        "rec_body": (
            "'Website Missing in Available Data' के रूप में चिह्नित {missing} व्यवसायों से मैन्युअल सत्यापन के बाद संपर्क करें।\n"
            "वेबसाइट सुधार योग्य ({improve}) व्यवसायों की HTTPS, मोबाइल रिस्पॉन्सिवनेस, SEO और व्हाट्सऐप/पूछताछ फ़ॉर्म के लिए समीक्षा करें।\n"
            "बिना प्रत्यक्ष पुष्टि के यह कभी न मानें कि व्यवसाय मालिक वेबसाइट बनवाना चाहते हैं।"
        ),
        "disclaimer_prefix": "अस्वीकरण: ",
    },
}


def _safe_xml(value: Any, fallback: str = "—") -> str:
    if value is None or str(value).strip() == "":
        return fallback
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _cell(
    text: Any,
    *,
    fallback: str = "—",
    font_size: float = 8.0,
    bold: bool = False,
    color: Any = _TEXT_DARK,
    force_shaped: bool = False,
    xml_style: ParagraphStyle | None = None,
) -> Any:
    raw = fallback if text is None or str(text).strip() == "" else str(text)
    if force_shaped or contains_devanagari(raw):
        return ShapedDevanagariParagraph(
            raw,
            font_size=font_size,
            leading=round(font_size * 1.4, 2),
            bold=bold,
            color=color,
            space_after=0,
        )
    if xml_style is not None:
        return Paragraph(_safe_xml(raw, fallback), xml_style)
    return _safe_xml(raw, fallback)


def generate_search_report_pdf(
    *,
    search: SearchQuery,
    metrics: list[SearchMetric],
    competitors: list[Competitor],
    branding: dict[str, Any],
    language: str = "en",
) -> bytes:
    """Render a clean executive PDF report (EN or HarfBuzz-shaped HI; never leaks multiplier)."""
    lang = "hi" if language == "hi" else "en"
    is_hi = lang == "hi"
    lbl = _LABELS[lang]

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"{branding.get('product_name', 'LOCAL FALCON V3')} — {search.keyword}",
    )

    styles = getSampleStyleSheet()
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        textColor=_NAVY,
        fontSize=12,
        spaceBefore=14,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyTextNavy",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        textColor=_TEXT_BODY,
    )
    disclaimer_style = ParagraphStyle(
        "Disclaimer",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=10,
        textColor=_TEXT_MUTED,
    )

    def section_heading(text: str) -> Any:
        if is_hi or contains_devanagari(text):
            return ShapedDevanagariParagraph(
                text,
                font_size=11.5,
                leading=16,
                bold=True,
                color=_NAVY,
                space_before=12,
                space_after=5,
            )
        return Paragraph(_safe_xml(text), heading_style)

    def body_para(text: str, *, style: ParagraphStyle = body_style, size: float = 8.8, color: Any = _TEXT_BODY) -> Any:
        if is_hi or contains_devanagari(text):
            return ShapedDevanagariParagraph(
                text,
                font_size=size,
                leading=round(size * 1.5, 2),
                color=color,
                space_after=4,
            )
        return Paragraph(_safe_xml(text).replace("\n", "<br/>"), style)

    story: list[Any] = []

    # Header banner
    brand_title = str(branding.get("product_name", "LOCAL FALCON V3"))
    agency_name = str(branding.get("agency_name", "AdoxMedia"))
    tagline = str(branding.get("tagline", "Discover Local Demand. Win More Business."))
    header_table = Table(
        [
            [
                _cell(
                    brand_title,
                    font_size=16,
                    bold=True,
                    color=colors.white,
                    xml_style=ParagraphStyle("BannerTitle", parent=styles["Title"], textColor=colors.white, alignment=0),
                ),
                Paragraph(
                    f"<font color='#bfdbfe' size='9'><b>{_safe_xml(agency_name)}</b><br/>{_safe_xml(tagline)}</font>",
                    body_style,
                ),
            ]
        ],
        colWidths=[10.5 * cm, 6.9 * cm],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _NAVY),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 14),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 10))

    # 1. Search overview
    story.append(section_heading(lbl["search_overview"]))
    targeting_text = (
        f"Radius ({search.radius_km} km @ {search.latitude:.4f}, {search.longitude:.4f})"
        if search.targeting_mode == "radius"
        and search.radius_km is not None
        and search.latitude is not None
        and search.longitude is not None
        else f"Administrative ({search.location.name if search.location else 'Pending GIS'})"
    )
    overview_rows = [
        [
            _cell(lbl["keyword"], bold=True, force_shaped=is_hi),
            _cell(search.keyword, force_shaped=is_hi),
            _cell(lbl["search_id"], bold=True, force_shaped=is_hi),
            _cell(str(search.id), font_size=7.0),
        ],
        [
            _cell(lbl["segment"], bold=True, force_shaped=is_hi),
            _cell(search.business_type.upper()),
            _cell(lbl["status"], bold=True, force_shaped=is_hi),
            _cell(search.status),
        ],
        [
            _cell(lbl["targeting"], bold=True, force_shaped=is_hi),
            _cell(targeting_text, font_size=7.5, force_shaped=contains_devanagari(targeting_text)),
            _cell(lbl["language"], bold=True, force_shaped=is_hi),
            _cell(search.language.upper()),
        ],
        [
            _cell(lbl["generated"], bold=True, force_shaped=is_hi),
            _cell(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
            _cell(lbl["category"], bold=True, force_shaped=is_hi),
            _cell(search.category, force_shaped=contains_devanagari(search.category)),
        ],
    ]
    overview_table = Table(overview_rows, colWidths=[2.9 * cm, 6.0 * cm, 2.7 * cm, 5.8 * cm])
    overview_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), _LIGHT_BG),
                ("BACKGROUND", (2, 0), (2, -1), _LIGHT_BG),
                ("TEXTCOLOR", (0, 0), (-1, -1), _TEXT_DARK),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.5, _BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(overview_table)

    # 2. Market demand estimates (NEVER exposes internal multiplier or formula)
    story.append(section_heading(lbl["demand_heading"]))
    if metrics:
        m_rows = [
            [
                _cell(lbl["provider"], bold=True, color=colors.white, force_shaped=is_hi),
                _cell(lbl["est_volume"], bold=True, color=colors.white, font_size=7.6, force_shaped=is_hi),
                _cell(lbl["est_demand"], bold=True, color=colors.white, font_size=7.6, force_shaped=is_hi),
                _cell(lbl["confidence"], bold=True, color=colors.white, force_shaped=is_hi),
                _cell(lbl["period"], bold=True, color=colors.white, force_shaped=is_hi),
            ]
        ]
        for m in metrics:
            vol = (
                f"{m.search_volume_min:,} - {m.search_volume_max:,}"
                if m.search_volume_min is not None and m.search_volume_max is not None
                else lbl["not_available"]
            )
            wd = (
                f"{m.website_demand_min:,} - {m.website_demand_max:,}"
                if m.website_demand_min is not None and m.website_demand_max is not None
                else lbl["not_available"]
            )
            m_rows.append(
                [
                    _cell(m.provider, font_size=7.8),
                    _cell(vol, font_size=7.8, force_shaped=contains_devanagari(vol)),
                    _cell(wd, font_size=7.8, force_shaped=contains_devanagari(wd)),
                    _cell(m.confidence, font_size=7.8),
                    _cell(m.source_period, font_size=7.8),
                ]
            )
        m_table = Table(m_rows, colWidths=[3.7 * cm, 4.3 * cm, 4.0 * cm, 2.7 * cm, 2.7 * cm])
        m_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, _BORDER),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT_BG]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(m_table)
    else:
        story.append(body_para(lbl["no_metrics"]))

    # 3. Business opportunities
    story.append(section_heading(f"{lbl['biz_heading']} ({len(competitors)})"))
    if competitors:
        c_rows = [
            [
                _cell(lbl["biz_name"], bold=True, color=colors.white, font_size=7.3, force_shaped=is_hi),
                _cell(lbl["category"], bold=True, color=colors.white, font_size=7.3, force_shaped=is_hi),
                _cell(lbl["website_status"], bold=True, color=colors.white, font_size=7.3, force_shaped=is_hi),
                _cell(lbl["opportunity"], bold=True, color=colors.white, font_size=7.3, force_shaped=is_hi),
                _cell(lbl["source"], bold=True, color=colors.white, font_size=7.3, force_shaped=is_hi),
            ]
        ]
        cell_body_style = ParagraphStyle(
            "CompCellBody",
            parent=styles["Normal"],
            fontSize=6.8,
            leading=8.6,
            textColor=_TEXT_DARK,
        )
        for comp in competitors[:50]:
            c_rows.append(
                [
                    _cell(
                        comp.business_name,
                        font_size=7.0,
                        force_shaped=contains_devanagari(comp.business_name),
                        xml_style=cell_body_style,
                    ),
                    _cell(comp.category or "—", font_size=6.8, xml_style=cell_body_style),
                    _cell(comp.website_status_label, font_size=6.8, xml_style=cell_body_style),
                    _cell(comp.opportunity_classification, font_size=6.8, xml_style=cell_body_style),
                    _cell(comp.source, font_size=6.6, xml_style=cell_body_style),
                ]
            )
        c_table = Table(c_rows, colWidths=[4.5 * cm, 2.1 * cm, 4.3 * cm, 4.4 * cm, 2.1 * cm])
        c_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _BLUE),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.2),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.4, _BORDER),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT_BG]),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(c_table)
    else:
        story.append(body_para(lbl["no_biz"]))

    # 4. Recommendations
    story.append(section_heading(lbl["rec_heading"]))
    missing_count = sum(
        1
        for c in competitors
        if c.opportunity_classification == "Website Missing in Available Data"
    )
    improve_count = sum(
        1
        for c in competitors
        if c.opportunity_classification in ("Website Opportunity High", "Website Improvement Required")
    )
    story.append(
        body_para(
            lbl["rec_body"].format(missing=missing_count, improve=improve_count),
            size=8.6,
        )
    )

    # 5. Disclaimers
    story.append(Spacer(1, 12))
    disclaimer_text = str(branding.get("disclaimer") or "")
    if is_hi:
        story.append(
            body_para(
                f"{lbl['disclaimer_prefix']}{disclaimer_text}",
                size=7.4,
                color=_TEXT_MUTED,
            )
        )
    else:
        story.append(
            Paragraph(
                f"<b>{_safe_xml(lbl['disclaimer_prefix'])}</b>{_safe_xml(disclaimer_text)}",
                disclaimer_style,
            )
        )

    doc.build(story)
    return buffer.getvalue()


def save_report_pdf(reports_dir: str, report_id: UUID, pdf_bytes: bytes) -> str:
    """Persist PDF bytes safely inside the configured reports directory."""
    base = Path(reports_dir).resolve()
    base.mkdir(parents=True, exist_ok=True)
    target = (base / f"{report_id}.pdf").resolve()
    if base not in target.parents:
        raise ValueError("Invalid report output path.")
    target.write_bytes(pdf_bytes)
    return f"{report_id}.pdf"
