"""Light 'dossier' theme tokens and paragraph styles for the FlightLog PDF."""

from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm

from . import fonts

BG = colors.HexColor("#F5F7F5")
PANEL = colors.HexColor("#FFFFFF")
PANEL_2 = colors.HexColor("#F1F4F2")
INK = colors.HexColor("#1B2A38")
MUTED = colors.HexColor("#55606C")
FAINT = colors.HexColor("#7F8B98")
RULE = colors.HexColor("#D5DDE3")
NAVY = colors.HexColor("#23405B")
CYAN = colors.HexColor("#1D7F93")
AMBER = colors.HexColor("#A66A12")
RED = colors.HexColor("#B03A2E")
GREEN = colors.HexColor("#1E7A4C")
VIOLET = colors.HexColor("#5B4B8A")

FAINT_HEX = "#7F8B98"
INK_HEX = "#1B2A38"
MUTED_HEX = "#55606C"
CYAN_HEX = "#1D7F93"
NAVY_HEX = "#23405B"
AMBER_HEX = "#A66A12"
RED_HEX = "#B03A2E"
GREEN_HEX = "#1E7A4C"
VIOLET_HEX = "#5B4B8A"
RULE_HEX = "#D5DDE3"

STATUS = {
    "PASS": (GREEN, colors.HexColor("#E4F2E8"), "#1E7A4C", "#E4F2E8"),
    "CAUTION": (AMBER, colors.HexColor("#FBF0DC"), "#A66A12", "#FBF0DC"),
    "FAIL": (RED, colors.HexColor("#F9E6E3"), "#B03A2E", "#F9E6E3"),
    "UNKNOWN": (colors.HexColor("#6B7785"), colors.HexColor("#EEF1F4"), "#5A6672", "#EEF1F4"),
}
PRIORITY_HEX = {"CRITICAL": "#B03A2E", "HIGH": "#A66A12", "MEDIUM": "#1D7F93"}

AVAIL_W = 210 * mm - 32 * mm
CHART_W = AVAIL_W - 8


def make_styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("body", fontName=fonts.SANS, fontSize=8.7, leading=12.2, textColor=INK)
    return {
        "kicker": ParagraphStyle(
            "kicker",
            parent=base,
            fontName=fonts.SANS_BOLD,
            fontSize=7.2,
            leading=9,
            textColor=CYAN,
        ),
        "h0": ParagraphStyle(
            "h0",
            parent=base,
            fontName=fonts.SANS_BOLD,
            fontSize=21,
            leading=24,
            textColor=INK,
            spaceBefore=2,
            spaceAfter=2,
        ),
        "meta": ParagraphStyle("meta", parent=base, fontSize=7.8, leading=10.5, textColor=MUTED),
        "h2": ParagraphStyle(
            "h2",
            parent=base,
            fontName=fonts.SANS_BOLD,
            fontSize=12.5,
            leading=15,
            textColor=NAVY,
            spaceBefore=10,
            spaceAfter=4,
        ),
        "h3": ParagraphStyle(
            "h3",
            parent=base,
            fontName=fonts.SANS_BOLD,
            fontSize=9.0,
            leading=11,
            textColor=CYAN,
            spaceBefore=7,
            spaceAfter=2,
        ),
        "body": base,
        "lead": ParagraphStyle(
            "lead", parent=base, fontSize=9.6, leading=13.4, textColor=INK, spaceAfter=3
        ),
        "small": ParagraphStyle("small", parent=base, fontSize=7.6, leading=10.2, textColor=MUTED),
        "tiny": ParagraphStyle("tiny", parent=base, fontSize=7.0, leading=9.2, textColor=FAINT),
        "ck": ParagraphStyle(
            "ck", parent=base, fontSize=8.2, leading=10.8, spaceBefore=2, spaceAfter=4
        ),
        "fix": ParagraphStyle("fix", parent=base, fontSize=8.4, leading=11.2, spaceAfter=4),
        "kpi": ParagraphStyle(
            "kpi", parent=base, fontSize=8.0, leading=10.2, spaceBefore=1, spaceAfter=1
        ),
        "kvk": ParagraphStyle("kvk", parent=base, fontSize=8.0, leading=10.4, textColor=MUTED),
        "kvv": ParagraphStyle("kvv", parent=base, fontSize=8.0, leading=10.4, textColor=INK),
    }
