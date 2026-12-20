"""FlightLog one-click PDF dossier report (ReportLab + matplotlib)."""

from __future__ import annotations

import datetime as _dt
import math
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as _pdfcanvas
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from . import charts, fonts
from .style import (
    AMBER,
    AMBER_HEX,
    AVAIL_W,
    BG,
    CYAN,
    CYAN_HEX,
    GREEN_HEX,
    INK,
    INK_HEX,
    MUTED,
    MUTED_HEX,
    NAVY_HEX,
    PANEL,
    PRIORITY_HEX,
    RED_HEX,
    RULE,
    STATUS,
    make_styles,
)

PW, PH = A4
LM = RM = 16 * mm
TM = 22 * mm
BM = 17 * mm
FRAME_W = PW - LM - RM

_PRI_TINT = {
    "CRITICAL": "#F9E6E3",
    "HIGH": "#FBF0DC",
    "MEDIUM": "#E4F1F5",
}
_KIND_LABEL = {
    "mode": "MODE",
    "ev": "EV",
    "err": "ERR",
    "msg": "MSG",
    "arm": "ARM",
    "ver": "VER",
}
_PARAM_PREFIXES = (
    "BATT_",
    "FS_",
    "GPS",
    "EK3_",
    "FRAME_",
    "SERIAL",
    "RNGFND1_",
    "VISO_",
    "RSSI_",
    "LOG_",
    "ARMING_",
)
_MAX_EVENT_ROWS = 80


def _esc(v) -> str:
    return escape(str(v if v is not None else ""))


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    return None


def _fmt(v, d: int = 1, unit: str = "") -> str:
    f = _num(v)
    if f is None:
        return "—"
    out = f"{f:,.{d}f}"
    return f"{out} {unit}" if unit else out


def _dur(sec) -> str:
    f = _num(sec)
    if f is None:
        return "—"
    if f < 60:
        return f"{f:.0f} s"
    if f < 3600:
        return f"{int(f // 60)} min {f % 60:02.0f} s"
    h = int(f // 3600)
    m = int((f % 3600) // 60)
    return f"{h} h {m:02d} min"


def _fmt_t(t) -> str:
    f = _num(t)
    return f"{f:.1f} s" if f is not None else "—"


def _hms(t) -> str:
    f = _num(t)
    if f is None:
        return "—"
    f = max(f, 0.0)
    h = int(f // 3600)
    m = int((f % 3600) // 60)
    s = f % 60
    return f"{h}:{m:02d}:{s:04.1f}" if h else f"{m}:{s:04.1f}"


def _utc_base(a: dict):
    u = (a.get("identity") or {}).get("utc_start")
    if not u:
        return None
    try:
        return _dt.datetime.fromisoformat(str(u).replace("Z", "+00:00"))
    except ValueError:
        return None


def _panel(flowables, bg=PANEL, border=RULE, pad: int = 8, width: float = AVAIL_W) -> Table:
    t = Table([[flowables]], colWidths=[width])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), bg),
                ("BOX", (0, 0), (-1, -1), 0.6, border),
                ("LEFTPADDING", (0, 0), (-1, -1), pad),
                ("RIGHTPADDING", (0, 0), (-1, -1), pad),
                ("TOPPADDING", (0, 0), (-1, -1), pad),
                ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return t


def _badge(label: str, ink_hex: str, bg_hex: str, st: dict, width: float = 54) -> Table:
    sty = st["kicker"].clone(
        f"b_{label}_{bg_hex}", fontSize=6.4, leading=8, textColor=colors.HexColor(ink_hex)
    )
    t = Table([[Paragraph(_esc(label), sty)]], colWidths=[width])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg_hex)),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(ink_hex)),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ]
        )
    )
    return t


def _chip(status: str, st: dict, width: float = 54) -> Table:
    vals = STATUS.get(status) or STATUS["UNKNOWN"]
    return _badge(status, vals[2], vals[3], st, width)


def _pri_chip(pri: str, st: dict) -> Table:
    return _badge(pri, PRIORITY_HEX.get(pri, "#5A6672"), _PRI_TINT.get(pri, "#EEF1F4"), st, 56)


def _tile(label: str, value: str, st: dict, width: float) -> Table:
    lab = Paragraph(
        _esc(label).upper(), st["tiny"].clone("tl", fontSize=6.6, leading=8.2, textColor=MUTED)
    )
    val = Paragraph(
        _esc(value),
        st["body"].clone("tv", fontName=fonts.SANS_BOLD, fontSize=13, leading=15.5, textColor=INK),
    )
    t = Table([[lab], [val]], colWidths=[width])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PANEL),
                ("BOX", (0, 0), (-1, -1), 0.6, RULE),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (0, 0), 6),
                ("BOTTOMPADDING", (0, 0), (0, 0), 0),
                ("TOPPADDING", (0, 1), (0, 1), 0),
                ("BOTTOMPADDING", (0, 1), (0, 1), 6),
            ]
        )
    )
    return t


def _kv_table(rows: list[tuple[str, str]], st: dict) -> Table:
    data = [[Paragraph(_esc(k), st["kvk"]), Paragraph(_esc(v), st["kvv"])] for k, v in rows]
    t = Table(data, colWidths=[150, AVAIL_W - 150])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PANEL),
                ("BOX", (0, 0), (-1, -1), 0.6, RULE),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, RULE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    return t


def _table(
    rows: list[list], widths: list[float], st: dict, header: list[str] | None = None
) -> Table:
    data = []
    if header:
        hsty = st["kicker"].clone("th", fontSize=6.5, leading=8, textColor=MUTED)
        data.append([Paragraph(_esc(h).upper(), hsty) for h in header])
    data.extend(rows)
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("BACKGROUND", (0, 0), (-1, -1), PANEL),
        ("BOX", (0, 0), (-1, -1), 0.6, RULE),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E9EEF1")))
    t.setStyle(TableStyle(style))
    return t


def _record_page(c, doc, header_right: str) -> None:
    c.saveState()
    c.setFillColor(BG)
    c.rect(0, 0, PW, PH, fill=1, stroke=0)
    c.setFillColor(CYAN)
    c.setFont(fonts.SANS_BOLD, 6.8)
    c.drawString(LM, PH - 12.5 * mm, "FLIGHTLOG  ·  FORENSIC FLIGHT-LOG REPORT")
    c.setFillColor(MUTED)
    c.setFont(fonts.SANS, 6.8)
    c.drawRightString(PW - RM, PH - 12.5 * mm, header_right[:110])
    c.setStrokeColor(RULE)
    c.setLineWidth(0.6)
    c.line(LM, PH - 14.5 * mm, PW - RM, PH - 14.5 * mm)
    c.restoreState()


class _NumberedCanvas(_pdfcanvas.Canvas):
    def __init__(self, *args, footer_left: str = "", **kwargs):
        self._footer_left = footer_left
        self._saved_states = []
        super().__init__(*args, **kwargs)

    def showPage(self):
        self._saved_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved_states)
        for state in self._saved_states:
            self.__dict__.update(state)
            self._draw_footer(total)
            _pdfcanvas.Canvas.showPage(self)
        _pdfcanvas.Canvas.save(self)

    def _draw_footer(self, total: int) -> None:
        self.saveState()
        self.setStrokeColor(RULE)
        self.setLineWidth(0.5)
        y = BM - 5.5 * mm
        self.line(LM, y + 3.2 * mm, PW - RM, y + 3.2 * mm)
        self.setFillColor(MUTED)
        self.setFont(fonts.SANS, 6.6)
        self.drawString(LM, y, self._footer_left)
        self.drawRightString(PW - RM, y, f"page {self._pageNumber} of {total}")
        self.restoreState()


def _kpis(a: dict, st: dict) -> list[Table]:
    m = a.get("metrics") or {}
    flights = [f for f in (a.get("flights") or []) if f.get("kind") == "flight"]
    bench = [f for f in (a.get("flights") or []) if f.get("kind") != "flight"]
    air = sum(_num(f.get("duration_s")) or 0.0 for f in flights)
    path = m.get("path") or {}
    bat = m.get("battery") or {}
    vibe = m.get("vibe") or {}
    peak_vals = [_num(v) for v in (vibe.get("peak_z") or {}).values()]
    peak_vals = [v for v in peak_vals if v is not None]
    peak_z = max(peak_vals) if peak_vals else None
    dist = _num(path.get("path_m"))
    fl_txt = f"{len(flights)}" + (f" (+{len(bench)} bench)" if bench else "")
    items = [
        ("Flights", fl_txt),
        ("Air time", _dur(air) if flights else "—"),
        ("Max AGL", _fmt(path.get("peak_agl_m"), 1, "m")),
        ("Distance", _fmt(dist / 1000.0, 2, "km") if dist is not None else "—"),
        ("Min pack", _fmt(bat.get("volt_min"), 2, "V")),
        ("Peak vibration", _fmt(peak_z, 1, "m/s²")),
    ]
    w = (AVAIL_W - 12) / 3
    tiles = [_tile(k, v, st, w) for k, v in items]
    rows = [tiles[0:3], tiles[3:6]]
    t = Table(rows, colWidths=[w + 4, w + 4, w + 4])
    t.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return [t]


def _warnings_callout(warnings: list, st: dict) -> list:
    if not warnings:
        return []
    sty = st["small"].clone("wc", textColor=colors.HexColor("#6B4A0E"))
    body = [Paragraph("NOTES ON THIS LOG", st["h3"].clone("wch", textColor=AMBER, spaceBefore=0))]
    for w in warnings:
        body.append(Paragraph("• " + _esc(w), sty))
    return [Spacer(1, 4), _panel(body, bg=colors.HexColor("#FBF3E2"), border=AMBER, pad=7)]


def _headline_block(a: dict, st: dict) -> list:
    hl = a.get("headline") or {}
    status = str(hl.get("verdict") or "UNKNOWN")
    vals = STATUS.get(status) or STATUS["UNKNOWN"]
    ink, tint = vals[0], vals[1]
    kick = st["kicker"].clone("vk", fontSize=6.8, textColor=ink)
    title = st["h0"].clone("vt", fontSize=15.5, leading=19, spaceBefore=2, spaceAfter=2)
    summary = st["lead"].clone("vs", fontSize=9.2, leading=12.6)
    flow = [
        Paragraph("VERDICT  ·  " + _esc(status), kick),
        Spacer(1, 2),
        Paragraph(_esc(hl.get("title") or ""), title),
    ]
    if hl.get("summary"):
        flow.append(Paragraph(_esc(hl["summary"]), summary))
    inner = _panel(flow, bg=tint, border=RULE, pad=8, width=FRAME_W - 5)
    bar = Table([["", inner]], colWidths=[5, FRAME_W - 5])
    bar.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), ink),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return [bar]


def _scorecard_by_group(a: dict) -> dict[str, str]:
    return {str(s.get("group")): str(s.get("status")) for s in (a.get("scorecard") or [])}


def _group_checks(a: dict, group: str) -> list[dict]:
    return [c for c in (a.get("checks") or []) if c.get("group") == group]


def _group_summary(a: dict, group: str) -> str:
    fs = _group_checks(a, group)
    order = {"FAIL": 0, "CAUTION": 1, "UNKNOWN": 2}
    bad = sorted(
        (c for c in fs if c.get("status") in order), key=lambda c: order[str(c.get("status"))]
    )
    if bad:
        txt = " · ".join(str(c.get("summary") or c.get("title") or "") for c in bad[:2])
        return txt if len(txt) <= 175 else txt[:172].rstrip() + "…"
    if any(c.get("status") == "UNKNOWN" for c in fs):
        return "Limited data — see individual checks."
    return "No issues detected."


def _finding(f: dict, st: dict) -> Table:
    right = [
        Paragraph(
            f"<b>{_esc(f.get('title'))}</b> — {_esc(f.get('summary'))}",
            st["ck"].clone("fk", spaceBefore=0, spaceAfter=1),
        )
    ]
    for ev in f.get("evidence") or []:
        right.append(Paragraph("• " + _esc(ev), st["small"].clone("fev", leading=9.6)))
    chip = _chip(str(f.get("status") or "UNKNOWN"), st)
    t = Table([[chip, right]], colWidths=[58, FRAME_W - 58])
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), 6),
                ("LEFTPADDING", (1, 0), (1, 0), 0),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, -1), 0.35, RULE),
            ]
        )
    )
    return t


def _add_checks(story: list, st: dict, a: dict, group: str) -> None:
    fs = _group_checks(a, group)
    if not fs:
        return
    bad = [c for c in fs if c.get("status") != "PASS"]
    good = [c for c in fs if c.get("status") == "PASS"]
    for f in bad:
        story.append(_finding(f, st))
    story.append(Spacer(1, 4))
    if good:
        titles = "; ".join(str(c.get("title") or c.get("id")) for c in good)
        story.append(Paragraph("<b>Passed:</b> " + _esc(titles), st["small"]))
        story.append(Spacer(1, 2))


def _section(story: list, st: dict, num: int, kicker: str, title: str, status=None) -> None:
    story.append(PageBreak())
    story.append(Paragraph(f"{num:02d}  ·  {_esc(kicker.upper())}", st["kicker"]))
    if status:
        row = Table(
            [[Paragraph(_esc(title), st["h2"]), _chip(str(status), st)]],
            colWidths=[FRAME_W - 58, 58],
        )
        row.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                    ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ]
            )
        )
        story.append(row)
    else:
        story.append(Paragraph(_esc(title), st["h2"]))
    story.append(HRFlowable(width="100%", thickness=0.7, color=RULE, spaceBefore=1, spaceAfter=7))


def _sub(story: list, st: dict, title: str) -> None:
    story.append(Spacer(1, 3))
    story.append(Paragraph(_esc(title), st["h3"]))
    story.append(Spacer(1, 2))


def _chart(story: list, st: dict, img, caption: str | None = None) -> None:
    if img is None:
        return
    story.append(Spacer(1, 3))
    story.append(img)
    if caption:
        story.append(Paragraph(_esc(caption), st["tiny"]))
    story.append(Spacer(1, 5))


def _cover(a: dict, st: dict, imgs: dict) -> list:
    ident = a.get("identity") or {}
    finfo = a.get("file") or {}
    fw = str(ident.get("firmware") or "").split(" (")[0]
    story: list = [Spacer(1, 4)]
    story.append(Paragraph("FORENSIC FLIGHT-LOG REPORT", st["kicker"]))
    story.append(Spacer(1, 2))
    story.append(
        Paragraph(
            _esc(finfo.get("name") or "flight log"),
            st["h0"].clone("ct", fontSize=24, leading=28),
        )
    )
    meta_bits = [
        b
        for b in (
            fw,
            ident.get("board"),
            ident.get("frame"),
            f"{ident.get('utc_start') or 'no UTC'} → {ident.get('utc_end') or '?'}",
            f"span {_dur(ident.get('span_s'))}",
            f"{int(_num(ident.get('records')) or 0):,} records",
        )
        if b
    ]
    story.append(Paragraph("  ·  ".join(_esc(b) for b in meta_bits), st["meta"]))
    story.append(Spacer(1, 9))
    story.extend(_headline_block(a, st))
    story.append(Spacer(1, 8))
    what = (a.get("narrative") or {}).get("what_happened") or ""
    if what:
        story.append(Paragraph(_esc(what), st["lead"]))
    story.extend(_warnings_callout(a.get("warnings") or [], st))
    story.append(Spacer(1, 9))
    story.extend(_kpis(a, st))
    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "SHA-256  "
            + _esc(finfo.get("sha256") or "—")
            + "  ·  generated "
            + _esc(finfo.get("analysed_at") or "")
            + "  ·  FlightLog v"
            + _esc(a.get("engine") or "?"),
            st["tiny"].clone("fp", fontName=fonts.MONO, fontSize=6.5, leading=9),
        )
    )
    return story


def _what_happened(a: dict, st: dict) -> list:
    story: list = []
    what = (a.get("narrative") or {}).get("what_happened") or ""
    if what:
        story.append(Paragraph(_esc(what), st["body"].clone("wh", fontSize=9.4, leading=13.2)))
    checks = a.get("checks") or []
    fails = [c for c in checks if c.get("status") == "FAIL"]
    cautions = [c for c in checks if c.get("status") == "CAUTION"]
    top = fails[:8] + cautions[:4]
    if top:
        _sub(story, st, "Top findings")
        for c in top:
            stt = str(c.get("status"))
            hx = STATUS.get(stt, STATUS["UNKNOWN"])[2]
            story.append(
                Paragraph(
                    f'<font color="{hx}"><b>{_esc(stt)}</b></font>  '
                    f"<b>{_esc(c.get('title'))}</b> — {_esc(c.get('summary'))}",
                    st["fix"],
                )
            )
    story.extend(_warnings_callout(a.get("warnings") or [], st))
    notes = str(a.get("notes") or "").strip()
    if notes:
        _sub(story, st, "Analyst notes")
        story.append(
            _panel(
                [Paragraph(_esc(notes).replace("\n", "<br/>"), st["small"])],
                bg=PANEL,
                border=CYAN,
                pad=7,
            )
        )
    return story


def _scorecard_page(a: dict, st: dict) -> list:
    story: list = []
    rows = []
    for sc in a.get("scorecard") or []:
        rows.append(
            [
                _chip(str(sc.get("status") or "UNKNOWN"), st),
                Paragraph(f"<b>{_esc(sc.get('title'))}</b>", st["body"]),
                Paragraph(_esc(_group_summary(a, str(sc.get("group")))), st["small"]),
            ]
        )
    if rows:
        _sub(story, st, "Group scores")
        story.append(_table(rows, [60, 138, FRAME_W - 198], st))
    fixes = a.get("fixes") or []
    if fixes:
        _sub(story, st, f"Recommended fixes ({len(fixes)})")
        for fx in fixes:
            right = [
                Paragraph(f"<b>{_esc(fx.get('title'))}</b>", st["body"].clone("ft", fontSize=8.6)),
                Paragraph(_esc(fx.get("detail")), st["small"]),
            ]
            if fx.get("from"):
                right.append(Paragraph("from check: " + _esc(fx["from"]), st["tiny"]))
            t = Table(
                [[_pri_chip(str(fx.get("priority") or "MEDIUM"), st), right]],
                colWidths=[60, FRAME_W - 60],
            )
            t.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                        ("LINEBELOW", (0, 0), (-1, -1), 0.35, RULE),
                    ]
                )
            )
            story.append(t)
    return story


def _outcome_cell(outcome: str, st: dict) -> Paragraph:
    hx = {
        "landed": GREEN_HEX,
        "fell": RED_HEX,
        "tip_over": RED_HEX,
        "cut_off": AMBER_HEX,
        "bench": MUTED_HEX,
    }.get(outcome, INK_HEX)
    return Paragraph(
        f'<font color="{hx}"><b>{_esc(outcome.replace("_", " "))}</b></font>',
        st["body"].clone("oc", fontSize=8.2),
    )


def _flights_page(a: dict, st: dict, imgs: dict) -> list:
    story: list = []
    flights = a.get("flights") or []
    _chart(
        story, st, imgs.get("timeline"), "Armed windows (grey) and airborne episodes by outcome."
    )
    if flights:
        rows = []
        for f in flights:
            rows.append(
                [
                    Paragraph(_esc(f.get("label") or f"Flight {f.get('n')}"), st["body"]),
                    Paragraph(_esc(_fmt_t(f.get("start_s"))), st["body"]),
                    Paragraph(_esc(_dur(f.get("duration_s"))), st["body"]),
                    Paragraph(_esc(_fmt(f.get("peak_agl_m"), 1, "m")), st["body"]),
                    Paragraph(_esc(f.get("mode") or "—"), st["body"]),
                    _outcome_cell(str(f.get("outcome") or "unknown"), st),
                ]
            )
        story.append(
            _table(
                rows,
                [78, 58, 68, 64, 62, FRAME_W - 330],
                st,
                header=["Flight", "Start", "Duration", "Peak AGL", "Mode", "Outcome"],
            )
        )
    else:
        story.append(Paragraph("No flights or bench runs were detected in this log.", st["body"]))
    return story


def _nav_page(a: dict, st: dict, imgs: dict, status: str | None) -> list:
    story: list = []
    m = a.get("metrics") or {}
    gps = m.get("gps") or {}
    recs = gps.get("receivers") or []
    if recs:
        _sub(story, st, "GPS receivers")
        rows = []
        for r in recs:
            jumps = r.get("jumps") or []
            max_gap = max((_num(j.get("max_gap_m")) or 0.0 for j in jumps), default=None)
            rows.append(
                [
                    Paragraph(_esc(f"GPS {r.get('i', '?')}"), st["body"].clone("gr", fontSize=7.6)),
                    Paragraph(
                        _esc(f"{int(_num(r.get('samples')) or 0):,}"),
                        st["body"].clone("g1", fontSize=7.6),
                    ),
                    Paragraph(
                        _esc(_fmt(r.get("fix_pct"), 1, "%")), st["body"].clone("g2", fontSize=7.6)
                    ),
                    Paragraph(
                        _esc(f"{r.get('sats_min', '—')}–{r.get('sats_max', '—')}"),
                        st["body"].clone("g3", fontSize=7.6),
                    ),
                    Paragraph(
                        _esc(f"{_fmt(r.get('hdop_min'), 1)}–{_fmt(r.get('hdop_max'), 1)}"),
                        st["body"].clone("g4", fontSize=7.6),
                    ),
                    Paragraph(
                        _esc(_fmt(r.get("hacc_max"), 1, "m")), st["body"].clone("g5", fontSize=7.6)
                    ),
                    Paragraph(
                        _esc(_fmt(r.get("lost_fix_s"), 1, "s")),
                        st["body"].clone("g6", fontSize=7.6),
                    ),
                    Paragraph(
                        _esc(
                            f"{len(jumps)}"
                            + (f" (max {_fmt(max_gap, 0, 'm')})" if max_gap is not None else "")
                        ),
                        st["body"].clone("g7", fontSize=7.6),
                    ),
                ]
            )
        story.append(
            _table(
                rows,
                [42, 54, 42, 46, 56, 50, 50, FRAME_W - 340],
                st,
                header=[
                    "Recv",
                    "Samples",
                    "Fix %",
                    "Sats",
                    "HDOP",
                    "HAcc max",
                    "Lost fix",
                    "Jumps",
                ],
            )
        )
        story.append(Spacer(1, 6))
    inn = gps.get("innovation") or {}
    ekf = m.get("ekf") or {}
    kv = [
        ("Primary changes", str(gps.get("primary_changes", "—"))),
        ("GPS glitch messages", str(gps.get("glitch_msgs", "—"))),
        ("EKF lane switches", str(ekf.get("lane_switches", "—"))),
        ("EKF failsafe events", str(ekf.get("failsafe_events", "—"))),
        (
            "Innovation test ratios",
            f"SV {_fmt(inn.get('sv'), 2)} · SP {_fmt(inn.get('sp'), 2)} · "
            f"SH {_fmt(inn.get('sh'), 2)} · SM {_fmt(inn.get('sm'), 2)}",
        ),
        ("EKF innovation outliers", str(inn.get("outliers", "—"))),
    ]
    story.append(_kv_table(kv, st))
    tr = a.get("track") or {}
    if tr.get("available") and tr.get("t"):
        _sub(story, st, "Flight track")
        _chart(
            story,
            st,
            imgs.get("track"),
            f"Local-plane track ({tr.get('count', 0)} fixes, {tr.get('source', '')}); "
            "distance scale is approximate away from home.",
        )
        est = tr.get("last_estimate")
        if est:
            story.append(
                Paragraph(
                    f"Extrapolated end position: {_fmt(est.get('lat'), 6)}, "
                    f"{_fmt(est.get('lng'), 6)} at t={_fmt_t(est.get('t'))} "
                    f"(±{_fmt(est.get('uncertainty_m'), 0, 'm')}; "
                    f"{_esc(est.get('method', ''))}).",
                    st["small"],
                )
            )
            story.append(Spacer(1, 5))
    mission = a.get("mission") or []
    if mission:
        _sub(story, st, f"Mission waypoints ({len(mission)})")
        rows = []
        for m in mission:
            pos = (
                f"{_fmt(m.get('lat'), 5)}, {_fmt(m.get('lng'), 5)}"
                if m.get("lat") is not None
                else "no position"
            )
            alt = (
                f"{_fmt(m.get('alt_m'), 0, 'm')} {m.get('alt_ref', '')}"
                if m.get("alt_m") is not None
                else "—"
            )
            closest = (
                f"within {_fmt(m.get('closest_m'), 0, 'm')} at {_fmt_t(m.get('closest_t'))}"
                if m.get("closest_m") is not None
                else "—"
            )
            rows.append(
                [
                    Paragraph(_esc(f"{m.get('num')}"), st["body"].clone("mn", fontSize=7.6)),
                    Paragraph(_esc(f"{m.get('label')}"), st["body"].clone("mc", fontSize=7.6)),
                    Paragraph(_esc(pos), st["body"].clone("mp", fontSize=7.4)),
                    Paragraph(_esc(alt), st["body"].clone("ma", fontSize=7.4)),
                    Paragraph(_esc(closest), st["small"].clone("mo", fontSize=7.2)),
                ]
            )
        story.append(
            _table(
                rows,
                [24, 70, 120, 88, FRAME_W - 302],
                st,
                header=["#", "Command", "Lat, Lng", "Alt", "Closest approach"],
            )
        )
        story.append(Spacer(1, 6))
    _chart(story, st, imgs.get("nsats"), "Satellites in view (primary receiver).")
    _chart(story, st, imgs.get("hdop"), "Horizontal dilution of precision.")
    _sub(story, st, "Checks")
    _add_checks(story, st, a, "navigation")
    return story


def _rc_page(a: dict, st: dict, imgs: dict, status: str | None) -> list:
    m = (a.get("metrics") or {}).get("rc") or {}
    kv = [
        ("Receiver protocol", str(m.get("protocol", "—"))),
        ("RCIN samples", str(m.get("rcin_samples", "—"))),
        ("Channel span", _fmt(m.get("rcin_span"), 0)),
        ("Valid input %", _fmt(m.get("rci2_valid_pct"), 1)),
        ("Radio errors", str(m.get("radio_errors", "—"))),
        ("Throttle failsafe", f"enabled={m.get('fs_thr_enable', '—')}"),
        ("GCS failsafe", f"enabled={m.get('fs_gcs_enable', '—')}"),
        ("RSSI type", str(m.get("rssi_type", "—"))),
    ]
    story: list = [_kv_table(kv, st)]
    _chart(story, st, imgs.get("rc"), "RC input channels (µs).")
    _sub(story, st, "Checks")
    _add_checks(story, st, a, "rc")
    return story


def _power_page(a: dict, st: dict, imgs: dict) -> list:
    story: list = []
    m = a.get("metrics") or {}
    b = m.get("battery") or {}
    cfg = (a.get("config") or {}).get("relevant") or {}
    fs = b.get("failsafe_events") or []
    kv = [
        ("Monitor", f"{b.get('monitor', '—')} ({b.get('monitored', '—')})"),
        (
            "Pack start / min / end",
            f"{_fmt(b.get('volt_start'), 2)} / {_fmt(b.get('volt_min'), 2)} / "
            f"{_fmt(b.get('volt_end'), 2)} V",
        ),
        ("Min airborne", _fmt(b.get("volt_min_airborne"), 2, "V")),
        (
            "Current mean / max",
            f"{_fmt(b.get('current_mean'), 1)} / {_fmt(b.get('current_max'), 1)} A",
        ),
        ("Capacity used", _fmt(b.get("mah"), 0, "mAh")),
        ("Remaining % min", _fmt(b.get("rem_pct_min"), 0, "%")),
        (
            "Low / critical threshold",
            f"{_fmt(cfg.get('BATT_LOW_VOLT'), 1)} / {_fmt(cfg.get('BATT_CRT_VOLT'), 1)} V",
        ),
        (
            "Below-threshold runs (low / critical)",
            f"{len(b.get('runs_below_low') or [])} / {len(b.get('runs_below_crt') or [])}",
        ),
        ("Failsafe events", f"{len(fs)}" + (f" (first at {_fmt_t(fs[0].get('t'))})" if fs else "")),
    ]
    story.append(_kv_table(kv, st))
    _chart(story, st, imgs.get("voltage"), "Pack voltage with low / critical thresholds.")
    _chart(story, st, imgs.get("current"), "Pack current draw.")
    _sub(story, st, "Checks")
    _add_checks(story, st, a, "power")
    return story


def _propulsion_page(a: dict, st: dict, imgs: dict) -> list:
    story: list = []
    mo = (a.get("metrics") or {}).get("motors") or {}
    kv = [
        ("Channels", ", ".join(str(c) for c in (mo.get("channels") or [])) or "—"),
        ("Cruise throttle", _fmt(mo.get("cruise_pct"), 1, "%")),
        ("Mean throttle", _fmt(mo.get("mean_pct"), 1, "%")),
        ("Saturation time", _fmt(mo.get("saturation_s"), 1, "s")),
        (
            "Imbalance cruise / final",
            f"{_fmt(mo.get('imbalance_cruise'), 1)}% / {_fmt(mo.get('imbalance_final'), 1)}%",
        ),
        ("Thrust-loss messages", str(mo.get("thrust_loss_msgs", "—"))),
        ("Motor tests", str(mo.get("motor_tests", "—"))),
    ]
    story.append(_kv_table(kv, st))
    _chart(story, st, imgs.get("motors"), "Motor outputs: mean, strongest and weakest channel.")
    final = mo.get("final_pct") or []
    chans = mo.get("channels") or []
    if final:
        _sub(story, st, "Final motor outputs")
        rows = []
        for i, v in enumerate(final):
            name = chans[i] if i < len(chans) else f"C{i + 1}"
            rows.append(
                [
                    Paragraph(_esc(str(name)), st["body"]),
                    Paragraph(_esc(_fmt(v, 1, "%")), st["body"]),
                ]
            )
        story.append(_table(rows, [90, 90], st, header=["Channel", "Final output"]))
    _sub(story, st, "Checks")
    _add_checks(story, st, a, "propulsion")
    return story


def _vibration_page(a: dict, st: dict, imgs: dict) -> list:
    story: list = []
    m = a.get("metrics") or {}
    vb = m.get("vibe") or {}
    per = vb.get("per_imu") or {}
    peakz = vb.get("peak_z") or {}
    cfirst = vb.get("clip_first") or {}
    clast = vb.get("clip_last") or {}
    if per:
        _sub(story, st, "Per-IMU vibration")
        rows = []
        for key in sorted(per, key=lambda x: int(x) if str(x).isdigit() else 99):
            d = per[key] or {}
            pz = peakz.get(key)
            rows.append(
                [
                    Paragraph(_esc(f"IMU {key}"), st["body"]),
                    Paragraph(_esc(_fmt(d.get("mean_x"), 2)), st["body"]),
                    Paragraph(_esc(_fmt(d.get("mean_y"), 2)), st["body"]),
                    Paragraph(_esc(_fmt(d.get("mean_z"), 2)), st["body"]),
                    Paragraph(
                        _esc(_fmt(d.get("max_z") if d.get("max_z") is not None else pz, 1, "m/s²")),
                        st["body"],
                    ),
                    Paragraph(_esc(f"{cfirst.get(key, 0)} → {clast.get(key, 0)}"), st["body"]),
                ]
            )
        story.append(
            _table(
                rows,
                [58, 68, 68, 68, 96, FRAME_W - 358],
                st,
                header=["IMU", "Mean X", "Mean Y", "Mean Z", "Peak Z", "Clip count first → last"],
            )
        )
        story.append(Spacer(1, 6))
    ekf = m.get("ekf") or {}
    story.append(
        _kv_table(
            [
                ("Vibration peak time", _fmt_t(vb.get("peak_t"))),
                ("EKF lane switches", str(ekf.get("lane_switches", "—"))),
                ("EKF failsafe events", str(ekf.get("failsafe_events", "—"))),
            ],
            st,
        )
    )
    _chart(
        story, st, imgs.get("vibe"), "Vibration per IMU with 30 (concern) / 60 (fail) m/s² lines."
    )
    spec = m.get("spectrum") or {}
    if spec.get("series"):
        _sub(story, st, "Raw accelerometer spectrum (Welch, batch samples)")
        _chart(
            story,
            st,
            imgs.get("spectrum"),
            f"Welch spectrum from {spec.get('blocks')} batch blocks at "
            f"{_fmt(spec.get('sample_rate_hz'), 0, 'Hz')} sampling (dominant axis per IMU).",
        )
        peaks = spec.get("peaks") or []
        if peaks:
            prows = []
            for pk in peaks[:6]:
                prows.append(
                    [
                        Paragraph(
                            _esc(f"IMU {pk.get('instance')}"),
                            st["body"].clone("spi", fontSize=7.6),
                        ),
                        Paragraph(_esc(str(pk.get("axis"))), st["body"].clone("spa", fontSize=7.6)),
                        Paragraph(
                            _esc(_fmt(pk.get("freq_hz"), 1, "Hz")),
                            st["body"].clone("spf", fontSize=7.6),
                        ),
                        Paragraph(
                            _esc(_fmt(pk.get("rel_db"), 1, "dB")),
                            st["body"].clone("spd", fontSize=7.6),
                        ),
                    ]
                )
            story.append(
                _table(
                    prows,
                    [80, 60, 100, 100],
                    st,
                    header=["IMU", "Axis", "Peak frequency", "Relative level"],
                )
            )
            story.append(Spacer(1, 5))
        story.append(
            Paragraph(
                "Spectrum peaks are relative (dB to the strongest peak); batch-sampler units are "
                "unscaled, so judge frequency and relative prominence rather than absolute thrust.",
                st["tiny"],
            )
        )
    else:
        story.append(
            Paragraph(
                "No raw IMU batch samples (ISBH/ISBD) in this log — "
                "frequency spectrum not available.",
                st["small"],
            )
        )
    _sub(story, st, "Checks")
    _add_checks(story, st, a, "vibration")
    return story


def _attitude_page(a: dict, st: dict, imgs: dict) -> list:
    story: list = []
    att = (a.get("metrics") or {}).get("attitude") or {}
    fl = att.get("flight") or {}
    rest = att.get("rest")
    if fl:
        story.append(
            _kv_table(
                [
                    (
                        "Flight roll mean / std",
                        f"{_fmt(fl.get('roll_mean'), 1)}° / {_fmt(fl.get('roll_std'), 1)}°",
                    ),
                    (
                        "Flight pitch mean / std",
                        f"{_fmt(fl.get('pitch_mean'), 1)}° / {_fmt(fl.get('pitch_std'), 1)}°",
                    ),
                    (
                        "Yaw mean / std",
                        f"{_fmt(fl.get('yaw_mean'), 1)}° / {_fmt(fl.get('yaw_std'), 1)}°",
                    ),
                    ("Max tilt", _fmt(fl.get("tilt_max"), 1, "°")),
                ],
                st,
            )
        )
    if isinstance(rest, dict):
        _sub(story, st, "Rest pose")
        story.append(
            _kv_table(
                [
                    (
                        "Roll / pitch / yaw",
                        f"{_fmt(rest.get('roll'), 1)}° / {_fmt(rest.get('pitch'), 1)}° / "
                        f"{_fmt(rest.get('yaw'), 0)}°",
                    ),
                    ("Tilt", _fmt(rest.get("tilt"), 1, "°")),
                    ("Attitude std", _fmt(rest.get("std"), 2)),
                ],
                st,
            )
        )
    _chart(story, st, imgs.get("att"), "Roll and pitch through the log.")
    _sub(story, st, "Checks")
    _add_checks(story, st, a, "attitude")
    return story


def _integrity_page(a: dict, st: dict) -> list:
    story: list = []
    lid = (a.get("metrics") or {}).get("lidar") or {}
    ident = a.get("identity") or {}
    rows = [
        ("UTC source", str(ident.get("utc_source") or "—")),
        ("Boot banners", str(ident.get("boot_banners", "—"))),
        ("Timer resets", str(ident.get("timer_resets", "—"))),
    ]
    if lid.get("baseline_m") is not None:
        rows.append(("Lidar at-rest baseline", _fmt(lid.get("baseline_m"), 2, "m")))
    story.append(_kv_table(rows, st))
    story.append(Spacer(1, 6))
    _sub(story, st, "Integrity checks")
    _add_checks(story, st, a, "integrity")
    return story


def _is_highlight(e: dict) -> bool:
    kind = e.get("kind")
    sev = e.get("severity")
    txt = str(e.get("text") or "").lower()
    if kind in ("mode", "arm"):
        return True
    if sev == "failsafe":
        return True
    if kind == "err":
        return not str(e.get("code") or "").startswith("EKF_PRIMARY")
    if kind == "msg":
        return any(
            word in txt
            for word in (
                "fail",
                "crash",
                "thrust",
                "glitch",
                "prearm",
                "disarm",
                "critical",
                "low ",
            )
        )
    return False


def _event_highlights(a: dict) -> tuple[list[tuple[float, str, str, int]], int]:
    base = _utc_base(a)
    evs = a.get("events") or []
    out: list[list] = []
    for e in evs:
        if not _is_highlight(e):
            continue
        t = _num(e.get("t")) or 0.0
        kind = str(e.get("kind") or "")
        text = str(e.get("text") or "")
        if out and out[-1][1] == kind and out[-1][2] == text:
            out[-1][3] += 1
            continue
        out.append([t, kind, text, 1])
    total = len(out)
    rows = []
    for t, kind, text, count in out[:_MAX_EVENT_ROWS]:
        utc = "—"
        if base is not None:
            utc = (base + _dt.timedelta(seconds=t)).strftime("%H:%M:%S")
        label = text + (f"  (×{count})" if count > 1 else "")
        rows.append((t, utc, kind, label))
    return rows, total


def _events_page(a: dict, st: dict) -> list:
    story: list = []
    rows, total = _event_highlights(a)
    if not rows:
        story.append(Paragraph("No notable events were logged.", st["body"]))
        return story
    body_style = st["body"].clone("eb", fontSize=7.6, leading=9.8)
    data = []
    for t, utc, kind, label in rows:
        sev = "error" if kind == "err" else kind
        hx = {
            "err": RED_HEX,
            "mode": NAVY_HEX,
            "arm": CYAN_HEX,
            "ev": MUTED_HEX,
            "msg": MUTED_HEX,
            "ver": MUTED_HEX,
        }.get(sev, MUTED_HEX)
        data.append(
            [
                Paragraph(_esc(_hms(t)), body_style),
                Paragraph(_esc(utc), body_style),
                Paragraph(
                    f'<font color="{hx}"><b>{_esc(_KIND_LABEL.get(kind, kind.upper()))}</b></font>',
                    body_style,
                ),
                Paragraph(_esc(label), body_style),
            ]
        )
    story.append(
        _table(data, [58, 58, 40, FRAME_W - 156], st, header=["Elapsed", "UTC", "Kind", "Event"])
    )
    if total > len(rows):
        story.append(
            Paragraph(
                f"Showing the first {len(rows)} of {total} notable event groups; "
                "full list in the Analysis JSON.",
                st["small"],
            )
        )
    return story


def _safety_params(a: dict) -> list[tuple[str, str]]:
    cfg = (a.get("config") or {}).get("relevant") or {}
    keys = [k for k in sorted(cfg) if str(k).startswith(_PARAM_PREFIXES)]
    out = []
    for k in keys:
        v = cfg[k]
        if isinstance(v, float):
            txt = f"{v:g}"
        else:
            txt = str(v)
        out.append((str(k), txt))
    return out


def _quality_page(a: dict, st: dict) -> list:
    q = a.get("data_quality") or {}
    if not q:
        return [Paragraph("No data-quality summary was produced for this log.", st["body"])]
    story: list = []
    cks = q.get("checks") or {}
    story.append(
        _kv_table(
            [
                ("Records / span", f"{int(q.get('records') or 0):,} / {_dur(q.get('span_s'))}"),
                (
                    "Logged streams present",
                    f"{q.get('streams_present', 0)} of {q.get('streams_checked', 0)} checked",
                ),
                (
                    "Checks",
                    f"{cks.get('total', 0)} total · {cks.get('FAIL', 0)} fail · "
                    f"{cks.get('CAUTION', 0)} caution · {cks.get('PASS', 0)} pass · "
                    f"{cks.get('UNKNOWN', 0)} unknown",
                ),
                (
                    "Recording gaps",
                    f"{len(q.get('gaps') or [])} stream(s) with dropouts; "
                    f"{len(q.get('frozen') or [])} frozen stream(s)",
                ),
                (
                    "Raw IMU spectrum",
                    "available"
                    if (q.get("spectrum") or {}).get("available")
                    else "not logged (ISBH/ISBD missing)",
                ),
            ],
            st,
        )
    )
    _sub(story, st, "Stream coverage")
    rows = []
    for item in q.get("streams") or []:
        n = int(item.get("count") or 0)
        rows.append(
            [
                Paragraph(_esc(item.get("label")), st["body"].clone("ql", fontSize=7.6)),
                Paragraph(_esc(item.get("key")), st["small"].clone("qk", fontSize=7.2)),
                Paragraph(
                    _esc(f"{n:,}" if n else "not logged"),
                    st["body"].clone("qn", fontSize=7.6),
                ),
            ]
        )
    if rows:
        half = (len(rows) + 1) // 2
        grid = []
        for i in range(half):
            r1 = rows[i]
            if i + half < len(rows):
                r2 = rows[i + half]
                grid.append(r1[:2] + [r2[0]] + [r2[2]])
            else:
                grid.append(r1[:2] + [Paragraph("", st["body"]), Paragraph("", st["body"])])
        story.append(
            _table(
                grid,
                [92, 40, 92, FRAME_W - 224],
                st,
                header=["Stream", "Key", "Stream", "Samples"],
            )
        )
    missing = q.get("missing") or []
    if missing:
        story.append(Spacer(1, 3))
        story.append(Paragraph("Not logged: " + _esc(", ".join(missing)) + ".", st["small"]))
    gaps = q.get("gaps") or []
    if gaps:
        _sub(story, st, "Recording gaps (dropouts)")
        grows = []
        for g in gaps:
            grows.append(
                [
                    Paragraph(_esc(g.get("message")), st["body"].clone("gm", fontSize=7.6)),
                    Paragraph(
                        _esc(_fmt(g.get("normal_s"), 2, "s")),
                        st["body"].clone("gn", fontSize=7.6),
                    ),
                    Paragraph(_esc(str(g.get("gaps"))), st["body"].clone("gg", fontSize=7.6)),
                    Paragraph(
                        _esc(_fmt(g.get("max_gap_s"), 1, "s")),
                        st["body"].clone("gx", fontSize=7.6),
                    ),
                    Paragraph(_esc(_fmt_t(g.get("at_t"))), st["body"].clone("gt", fontSize=7.6)),
                ]
            )
        story.append(
            _table(
                grows,
                [70, 90, 60, 90, 100],
                st,
                header=["Message", "Normal interval", "Gaps", "Max gap", "First max at"],
            )
        )
        story.append(Spacer(1, 4))
    frozen = q.get("frozen") or []
    if frozen:
        _sub(story, st, "Frozen streams")
        for f in frozen:
            story.append(Paragraph("• " + _esc(f), st["small"]))
    unknown = cks.get("unknown_items") or []
    if unknown:
        _sub(story, st, f"Not assessable from this log ({len(unknown)})")
        urows = []
        for u in unknown:
            urows.append(
                [
                    Paragraph(_esc(u.get("title")), st["body"].clone("ut", fontSize=7.6)),
                    Paragraph(_esc(u.get("id")), st["small"].clone("ui", fontSize=7.0)),
                    Paragraph(_esc(u.get("reason")), st["small"].clone("ur", fontSize=7.2)),
                ]
            )
        story.append(
            _table(
                urows,
                [120, 120, FRAME_W - 240],
                st,
                header=["Check", "Id", "Why it cannot be judged"],
            )
        )
    return story


def _appendix(a: dict, st: dict) -> list:
    story: list = []
    ident = a.get("identity") or {}
    finfo = a.get("file") or {}
    _sub(story, st, "Identity")
    id_rows = [
        ("File", str(finfo.get("name") or "—")),
        ("Size", f"{int(_num(finfo.get('size')) or 0):,} bytes"),
        ("SHA-256", str(finfo.get("sha256") or "—")),
        ("Analysed at", str(finfo.get("analysed_at") or "—")),
        ("Firmware", str(ident.get("firmware") or "—")),
        ("Board", str(ident.get("board") or "—")),
        ("Frame", str(ident.get("frame") or "—")),
        ("Vehicle profile", str(ident.get("profile") or "—")),
        (
            "UTC start → end",
            f"{ident.get('utc_start') or '—'} → {ident.get('utc_end') or '—'} "
            f"({ident.get('utc_source') or 'unknown source'})",
        ),
        (
            "Span / records",
            f"{_dur(ident.get('span_s'))} / {int(_num(ident.get('records')) or 0):,}",
        ),
    ]
    env = (a.get("metrics") or {}).get("environment") or {}
    if env:
        id_rows.append(("Pressure", _fmt(env.get("pressure_pa"), 0, "Pa")))
        id_rows.append(("Board temperature", _fmt(env.get("board_temp_c"), 1, "°C")))
        id_rows.append(("Pressure altitude", _fmt(env.get("pressure_altitude_m"), 0, "m")))
        id_rows.append(("Density altitude", _fmt(env.get("density_altitude_m"), 0, "m")))
        if env.get("note"):
            id_rows.append(("Environment note", str(env["note"])))
    story.append(_kv_table(id_rows, st))

    counts = ident.get("record_counts") or {}
    if counts:
        top = sorted(counts.items(), key=lambda kv: (-(_num(kv[1]) or 0), kv[0]))[:12]
        _sub(story, st, "Top record types")
        rows = [
            [
                Paragraph(_esc(str(k)), st["body"].clone("rc", fontSize=7.6)),
                Paragraph(_esc(f"{int(_num(v) or 0):,}"), st["body"].clone("rv", fontSize=7.6)),
            ]
            for k, v in top
        ]
        story.append(_table(rows, [110, 110], st, header=["Record", "Count"]))

    checks = a.get("checks") or []
    if checks:
        _sub(story, st, f"All checks ({len(checks)})")
        rows = []
        for c in checks:
            rows.append(
                [
                    _chip(str(c.get("status") or "UNKNOWN"), st, width=50),
                    Paragraph(
                        _esc(str(c.get("title") or "")),
                        st["body"].clone("ac", fontSize=7.6, leading=9.6),
                    ),
                    Paragraph(
                        _esc(str(c.get("summary") or "")),
                        st["small"].clone("as", fontSize=7.4, leading=9.4),
                    ),
                ]
            )
        story.append(_table(rows, [54, 138, FRAME_W - 192], st))

    params = _safety_params(a)
    if params:
        _sub(story, st, f"Safety-relevant parameters ({len(params)})")
        half = (len(params) + 1) // 2
        rows = []
        small = st["body"].clone("pm", fontSize=7.2, leading=9.2)
        for i in range(half):
            a1 = params[i]
            row = [Paragraph(_esc(a1[0]), small), Paragraph(_esc(a1[1]), small)]
            if i + half < len(params):
                b1 = params[i + half]
                row += [Paragraph(_esc(b1[0]), small), Paragraph(_esc(b1[1]), small)]
            else:
                row += [Paragraph("", small), Paragraph("", small)]
            rows.append(row)
        story.append(_table(rows, [98, 54, 98, FRAME_W - 250], st))

    _sub(story, st, "Method")
    story.append(
        Paragraph(
            "DataFlash records are decoded with pymavlink and segmented into armed windows and "
            "airborne episodes. Metrics are computed deterministically from the decoded streams; "
            "checks apply fixed thresholds and emit PASS / CAUTION / FAIL / UNKNOWN with the "
            "evidence behind each outcome. No network access or language model is involved. "
            "Identical input bytes always produce the same findings.",
            st["small"],
        )
    )
    return story


def build_pdf(analysis: dict, path: str) -> None:
    """Render the Analysis JSON to a light 'dossier' PDF at path."""
    a = analysis or {}
    st = make_styles()
    imgs = charts.for_analysis(a)
    finfo = a.get("file") or {}
    ident = a.get("identity") or {}
    header_right = " · ".join(
        str(x)
        for x in (
            finfo.get("name"),
            str(ident.get("firmware") or "").split(" (")[0],
            ident.get("frame"),
            f"{str(ident.get('utc_start') or '')[:19]}".replace("T", " "),
        )
        if x
    )
    doc = SimpleDocTemplate(
        path,
        pagesize=A4,
        leftMargin=LM,
        rightMargin=RM,
        topMargin=TM,
        bottomMargin=BM,
        title=f"FlightLog report — {finfo.get('name') or 'flight log'}",
        author="FlightLog",
    )
    story: list = _cover(a, st, imgs)

    scores = _scorecard_by_group(a)
    n = 0

    def sec(kicker: str, title: str, status=None):
        nonlocal n
        n += 1
        _section(story, st, n, kicker, title, status)

    sec("Summary", "What happened")
    story.extend(_what_happened(a, st))

    sec("Scorecard", "Scorecard & fixes")
    story.extend(_scorecard_page(a, st))

    if a.get("flights") or (a.get("segments") or {}).get("armed_windows"):
        sec("Timeline", "Flights", scores.get("flight"))
        story.extend(_flights_page(a, st, imgs))
        if _group_checks(a, "flight"):
            _sub(story, st, "Flight checks")
            _add_checks(story, st, a, "flight")

    sec("Altitude & speed", "Altitude & speed")
    story.extend(_alt_speed_page(a, st, imgs))

    sec("Navigation", "GPS / navigation", scores.get("navigation"))
    story.extend(_nav_page(a, st, imgs, scores.get("navigation")))

    sec("RC link", "RC link", scores.get("rc"))
    story.extend(_rc_page(a, st, imgs, scores.get("rc")))

    sec("Power & safety net", "Power & safety net", scores.get("power"))
    story.extend(_power_page(a, st, imgs))

    sec("Propulsion", "Propulsion", scores.get("propulsion"))
    story.extend(_propulsion_page(a, st, imgs))

    sec("Vibration & EKF", "Vibration & EKF", scores.get("vibration"))
    story.extend(_vibration_page(a, st, imgs))

    sec("Attitude & control", "Attitude & control", scores.get("attitude"))
    story.extend(_attitude_page(a, st, imgs))

    sec("Recording integrity", "Recording integrity", scores.get("integrity"))
    story.extend(_integrity_page(a, st))

    sec("Data quality", "Data quality & coverage")
    story.extend(_quality_page(a, st))

    if a.get("events"):
        sec("Events", "Notable events")
        story.extend(_events_page(a, st))

    sec("Appendix", "Appendix & method")
    story.extend(_appendix(a, st))

    footer = "FlightLog — Forensic flight-log analyser"
    doc.build(
        story,
        onFirstPage=lambda c, d: _record_page(c, d, header_right),
        onLaterPages=lambda c, d: _record_page(c, d, header_right),
        canvasmaker=lambda *args, **kw: _NumberedCanvas(*args, footer_left=footer, **kw),
    )


def _alt_speed_page(a: dict, st: dict, imgs: dict) -> list:
    story: list = []
    m = a.get("metrics") or {}
    path = m.get("path") or {}
    rows = [
        ("Peak AGL", _fmt(path.get("peak_agl_m"), 1, "m")),
        (
            "Distance flown",
            _fmt((_num(path.get("path_m")) or 0.0) / 1000.0, 2, "km")
            if path.get("path_m") is not None
            else "—",
        ),
        ("Max distance from start", _fmt(path.get("max_out_m"), 1, "m")),
        ("Max ground speed", _fmt(path.get("max_speed_ms"), 1, "m/s")),
        ("Cruise ground speed", _fmt(path.get("cruise_speed_ms"), 1, "m/s")),
    ]
    fall = m.get("fall")
    if isinstance(fall, dict):
        rows.append(
            (
                "Fall",
                f"{_fmt(fall.get('height_m'), 0, 'm')} over {_fmt(fall.get('duration_s'), 1, 's')} "
                f"(mean {_fmt(fall.get('mean_vs'), 1, 'm/s')})",
            )
        )
    imp = m.get("impact")
    if isinstance(imp, dict) and imp:
        rows.append(
            (
                "Impact metrics",
                ", ".join(f"{k}: {_fmt(v, 1)}" for k, v in imp.items() if _num(v) is not None)
                or "—",
            )
        )
    site = m.get("site") or {}
    if site.get("lat") is not None:
        rows.append(
            (
                "Site",
                f"{_fmt(site.get('lat'), 6)}, {_fmt(site.get('lng'), 6)} "
                f"(ground {_fmt(site.get('ground_amsl_m'), 1)} m AMSL)",
            )
        )
    story.append(_kv_table(rows, st))
    _chart(story, st, imgs.get("alt"), "Altitude: baro AMSL, GPS AMSL and lidar AGL (when fitted).")
    _chart(story, st, imgs.get("speed"), "Ground speed and vertical speed (down positive).")
    return story
