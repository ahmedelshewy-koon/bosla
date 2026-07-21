"""Professional Arabic PDF export (section 30) — RTL, branded, paginated.

Uses arabic_reshaper + python-bidi so Arabic renders with correct letter joining
and right-to-left ordering in ReportLab (which has no native Arabic shaping).
"""

from __future__ import annotations

import io
import logging
import os
import platform
from datetime import datetime, timezone
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PRIMARY = colors.HexColor("#6D28D9")
PRIMARY_LIGHT = colors.HexColor("#F1EAFF")
BORDER = colors.HexColor("#E9E7F0")
TEXT = colors.HexColor("#18181B")

logger = logging.getLogger(__name__)

_FONT = "Helvetica"

# Fonts bundled with the repo (resolved relative to this file so they load
# regardless of the process working directory). Add an OFL font here — e.g.
# Amiri or Noto Naskh Arabic — to make Arabic PDFs deterministic everywhere.
_ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
_BUNDLED_FONTS = (
    _ASSETS_DIR / "Amiri-Regular.ttf",
    _ASSETS_DIR / "NotoNaskhArabic-Regular.ttf",
    _ASSETS_DIR / "NotoSansArabic-Regular.ttf",
)

# System fonts that ship with real Arabic glyph coverage, per platform.
# NOTE: DejaVu Sans has NO Arabic glyphs, so it is intentionally not used here
# for shaping (it would render Arabic as tofu boxes).
_SYSTEM_FONTS: dict[str, tuple[str, ...]] = {
    "Windows": (
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\DUBAI-REGULAR.TTF",
        r"C:\Windows\Fonts\trado.ttf",
    ),
    "Darwin": (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
    ),
    "Linux": (
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/hosny-amiri/Amiri-Regular.ttf",
        "/usr/share/fonts/truetype/kacst/KacstOne.ttf",
    ),
}


def _font_candidates() -> list[str]:
    """Ordered list of Arabic-capable font paths to try, most-preferred first."""
    candidates: list[str] = []
    env_font = os.environ.get("PDF_ARABIC_FONT")
    if env_font:
        candidates.append(env_font)
    candidates.extend(str(p) for p in _BUNDLED_FONTS)
    candidates.extend(_SYSTEM_FONTS.get(platform.system(), ()))
    return candidates


def _register_font() -> str:
    """Register an Arabic-capable TTF (bundled → system → env override).

    Falls back to Helvetica only if nothing is found, logging a clear warning —
    Helvetica has no Arabic glyphs, so Arabic would otherwise render as empty
    boxes with no other signal that the font is missing.
    """
    global _FONT
    if _FONT != "Helvetica":
        return _FONT
    for path in _font_candidates():
        if not path or not os.path.isfile(path):
            continue
        try:
            pdfmetrics.registerFont(TTFont("Arabic", path))
            _FONT = "Arabic"
            logger.info("PDF export: using Arabic font %s", path)
            return _FONT
        except Exception:  # noqa: BLE001 - try the next candidate
            logger.warning("PDF export: failed to load font %s", path, exc_info=True)
            continue
    logger.warning(
        "PDF export: no Arabic-capable font found; Arabic text will render as "
        "empty boxes. Set PDF_ARABIC_FONT to a .ttf path or bundle one under %s",
        _ASSETS_DIR,
    )
    return _FONT


def ar(text: object) -> str:
    """Shape + bidi-reorder Arabic text for correct PDF rendering."""
    if text is None:
        return ""
    try:
        return get_display(arabic_reshaper.reshape(str(text)))
    except Exception:  # noqa: BLE001
        return str(text)


class PdfReport:
    def __init__(self, title: str = "تقرير بوصلة", filters: dict | None = None):
        self.font = _register_font()
        self.buffer = io.BytesIO()
        self.title = title
        self.filters = filters or {}
        self.elements: list = []
        styles = getSampleStyleSheet()
        self.h1 = ParagraphStyle("h1", parent=styles["Title"], fontName=self.font,
                                 alignment=2, textColor=PRIMARY, fontSize=20)
        self.h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName=self.font,
                                 alignment=2, textColor=TEXT, fontSize=13)
        self.body = ParagraphStyle("body", parent=styles["Normal"], fontName=self.font,
                                   alignment=2, textColor=TEXT, fontSize=10)
        self._header()

    def _header(self) -> None:
        self.elements.append(Paragraph(ar("بوصلة | Bawsala"), self.h1))
        self.elements.append(Paragraph(ar(self.title), self.h2))
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        self.elements.append(Paragraph(ar(f"تاريخ الإنشاء: {stamp}"), self.body))
        if self.filters:
            chips = "، ".join(f"{k}: {v}" for k, v in self.filters.items())
            self.elements.append(Paragraph(ar(f"الفلاتر: {chips}"), self.body))
        self.elements.append(Spacer(1, 6 * mm))

    def add_kpi_cards(self, kpis: list[tuple[str, str]]) -> None:
        data, row = [], []
        for i, (label, value) in enumerate(kpis):
            cell = Paragraph(f"<b>{ar(value)}</b><br/>{ar(label)}", self.body)
            row.append(cell)
            if len(row) == 3:
                data.append(row)
                row = []
        if row:
            while len(row) < 3:
                row.append("")
            data.append(row)
        table = Table(data, colWidths=[60 * mm] * 3)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), PRIMARY_LIGHT),
            ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        self.elements.append(table)
        self.elements.append(Spacer(1, 6 * mm))

    def add_table(self, heading: str, headers: list[str], rows: list[list[object]]) -> None:
        self.elements.append(Paragraph(ar(heading), self.h2))
        self.elements.append(Spacer(1, 2 * mm))
        # RTL: reverse column order so the first logical column sits on the right.
        header_cells = [Paragraph(f"<b>{ar(h)}</b>", self.body) for h in headers][::-1]
        data = [header_cells]
        for row in rows:
            data.append([Paragraph(ar(c), self.body) for c in map(str, row)][::-1])
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        self.elements.append(table)
        self.elements.append(Spacer(1, 6 * mm))

    def _page_footer(self, canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont(self.font, 8)
        canvas.setFillColor(colors.HexColor("#71717A"))
        canvas.drawCentredString(A4[0] / 2, 10 * mm, ar(f"صفحة {doc.page}"))
        canvas.drawString(15 * mm, 10 * mm, "Bawsala")
        canvas.restoreState()

    def finish(self) -> bytes:
        doc = SimpleDocTemplate(
            self.buffer, pagesize=A4,
            rightMargin=15 * mm, leftMargin=15 * mm, topMargin=15 * mm, bottomMargin=18 * mm,
            title=self.title,
        )
        doc.build(self.elements, onFirstPage=self._page_footer, onLaterPages=self._page_footer)
        return self.buffer.getvalue()
