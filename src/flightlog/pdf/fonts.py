"""Bundled OFL fonts (Fira Sans + IBM Plex Mono) embedded in the PDF report."""

from __future__ import annotations

from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = Path(__file__).resolve().parent / "fonts"


def _register(name: str, filename: str, fallback: str) -> str:
    path = FONT_DIR / filename
    if not path.exists():
        return fallback
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(path)))
    return name


SANS = _register("FLSans", "FiraSans-Regular.ttf", "Helvetica")
SANS_BOLD = _register("FLSans-Bold", "FiraSans-Bold.ttf", "Helvetica-Bold")
SANS_SEMI = _register("FLSans-SemiBold", "FiraSans-SemiBold.ttf", "Helvetica-Bold")
MONO = _register("FLMono", "IBMPlexMono-Regular.ttf", "Courier")

if SANS != "Helvetica":
    pdfmetrics.registerFontFamily(
        SANS, normal=SANS, bold=SANS_BOLD, italic=SANS, boldItalic=SANS_BOLD
    )


def register_matplotlib() -> str | None:
    """Register the bundled Fira Sans files with matplotlib and return the family name."""
    regular = FONT_DIR / "FiraSans-Regular.ttf"
    if not regular.exists():
        return None
    from matplotlib import font_manager

    for filename in ("FiraSans-Regular.ttf", "FiraSans-Bold.ttf", "FiraSans-SemiBold.ttf"):
        path = FONT_DIR / filename
        if path.exists():
            font_manager.fontManager.addfont(str(path))
    return font_manager.FontProperties(fname=str(regular)).get_name()
