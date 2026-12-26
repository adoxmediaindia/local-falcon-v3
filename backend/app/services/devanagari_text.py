"""HarfBuzz-shaped vector Devanagari text renderer for ReportLab PDFs.

ReportLab's built-in Paragraph engine does not implement OpenType Indic GSUB/GPOS
shaping (causing misordered 'ि' matras and broken conjuncts like 'क्ल', 'प्र', 'ष्ट').
This module uses ``uharfbuzz`` with the bundled SIL OFL 1.1 Noto Sans Devanagari
TTF fonts and draws crisp vector glyph outlines via ``fontTools.pens.reportLabPen``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re
from typing import Any

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from reportlab.lib import colors
from reportlab.platypus import Flowable
import uharfbuzz as hb


class _PDFPathPen(BasePen):
    """Minimal fontTools pen emitting directly into a ReportLab PDFPathObject."""

    def __init__(self, glyph_set: Any, pdf_path: Any) -> None:
        super().__init__(glyph_set)
        self.path = pdf_path

    def _moveTo(self, pt: tuple[float, float]) -> None:
        self.path.moveTo(pt[0], pt[1])

    def _lineTo(self, pt: tuple[float, float]) -> None:
        self.path.lineTo(pt[0], pt[1])

    def _curveToOne(
        self,
        pt1: tuple[float, float],
        pt2: tuple[float, float],
        pt3: tuple[float, float],
    ) -> None:
        self.path.curveTo(pt1[0], pt1[1], pt2[0], pt2[1], pt3[0], pt3[1])

    def _closePath(self) -> None:
        self.path.close()

FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def contains_devanagari(text: str | None) -> bool:
    return bool(text and DEVANAGARI_RE.search(text))


@lru_cache(maxsize=2)
def _load_font_bundle(bold: bool) -> tuple[TTFont, Any, hb.Font, float]:
    filename = "NotoSansDevanagari-Bold.ttf" if bold else "NotoSansDevanagari-Regular.ttf"
    font_path = FONTS_DIR / filename
    if not font_path.is_file():
        raise FileNotFoundError(
            f"Bundled Devanagari font missing at {font_path}. "
            "Noto Sans Devanagari (OFL 1.1) is required for Hindi PDF rendering."
        )
    font_bytes = font_path.read_bytes()
    ttfont = TTFont(font_path)
    glyph_set = ttfont.getGlyphSet()
    upem = float(ttfont["head"].unitsPerEm)
    hb_face = hb.Face(font_bytes)
    hb_font = hb.Font(hb_face)
    hb_font.scale = (int(upem), int(upem))
    return ttfont, glyph_set, hb_font, upem


def shape_text(text: str, *, bold: bool = False) -> tuple[list[tuple[str, float, float, float]], float]:
    """Shape a single line with HarfBuzz (OpenType Indic Deva shaping).

    Returns ``(glyphs, total_advance_em)`` where each glyph tuple is
    ``(glyph_name, x_offset_em, y_offset_em, x_advance_em)``.
    """
    if not text:
        return [], 0.0
    ttfont, _, hb_font, upem = _load_font_bundle(bold)
    glyph_order = ttfont.getGlyphOrder()

    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if contains_devanagari(text):
        buf.script = "Deva"
        buf.language = "hi"
    hb.shape(hb_font, buf)

    infos = buf.glyph_infos
    positions = buf.glyph_positions
    shaped: list[tuple[str, float, float, float]] = []
    total = 0.0
    for info, pos in zip(infos, positions):
        gname = glyph_order[info.codepoint] if info.codepoint < len(glyph_order) else ".notdef"
        x_adv = pos.x_advance / upem
        x_off = pos.x_offset / upem
        y_off = pos.y_offset / upem
        shaped.append((gname, x_off, y_off, x_adv))
        total += x_adv
    return shaped, total


def draw_shaped_line(
    canvas: Any,
    text: str,
    x: float,
    y: float,
    *,
    font_size: float = 9.0,
    bold: bool = False,
    color: Any = colors.HexColor("#1e293b"),
) -> float:
    """Draw one HarfBuzz-shaped line as vector PDF outlines; returns rendered width in pt."""
    if not text:
        return 0.0
    ttfont, glyph_set, _, _ = _load_font_bundle(bold)
    glyphs, total_em = shape_text(text, bold=bold)

    canvas.saveState()
    canvas.setFillColor(color)
    cursor_x = x
    for gname, x_off, y_off, x_adv in glyphs:
        if gname in glyph_set:
            glyph = glyph_set[gname]
            pen = _PDFPathPen(glyph_set, canvas.beginPath())
            glyph.draw(pen)
            # Scale from em units (1.0 = font_size pt) at baseline (cursor_x, y)
            tt_scale = font_size / float(ttfont["head"].unitsPerEm)
            canvas.saveState()
            canvas.translate(cursor_x + x_off * font_size, y + y_off * font_size)
            canvas.scale(tt_scale, tt_scale)
            canvas.drawPath(pen.path, stroke=0, fill=1)
            canvas.restoreState()
        cursor_x += x_adv * font_size
    canvas.restoreState()
    return total_em * font_size


def wrap_shaped_text(
    text: str,
    max_width_pt: float,
    *,
    font_size: float = 9.0,
    bold: bool = False,
) -> list[str]:
    """Word-wrap text using exact HarfBuzz shaped widths."""
    lines: list[str] = []
    for raw_para in (text or "").splitlines() or [""]:
        words = raw_para.split(" ")
        current = ""
        for word in words:
            candidate = word if not current else f"{current} {word}"
            _, width_em = shape_text(candidate, bold=bold)
            if width_em * font_size <= max_width_pt or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


class ShapedDevanagariParagraph(Flowable):
    """ReportLab Flowable rendering HarfBuzz-shaped Devanagari & mixed Latin text."""

    def __init__(
        self,
        text: str,
        *,
        font_size: float = 9.0,
        leading: float | None = None,
        bold: bool = False,
        color: Any = colors.HexColor("#1e293b"),
        space_before: float = 0.0,
        space_after: float = 2.0,
    ) -> None:
        super().__init__()
        self.text = text or ""
        self.font_size = font_size
        self.leading = leading if leading is not None else round(font_size * 1.48, 2)
        self.bold = bold
        self.color = color
        self.spaceBefore = space_before
        self.spaceAfter = space_after
        self._wrapped_lines: list[str] = [self.text]
        self.width = 0.0
        self.height = self.leading

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        effective_width = max(24.0, availWidth)
        self._wrapped_lines = wrap_shaped_text(
            self.text,
            effective_width,
            font_size=self.font_size,
            bold=self.bold,
        )
        self.width = effective_width
        self.height = max(self.leading, len(self._wrapped_lines) * self.leading)
        return self.width, self.height

    def draw(self) -> None:
        # Top baseline inside flowable bounding box
        y = self.height - self.font_size * 1.05
        for line in self._wrapped_lines:
            draw_shaped_line(
                self.canv,
                line,
                0.0,
                y,
                font_size=self.font_size,
                bold=self.bold,
                color=self.color,
            )
            y -= self.leading
