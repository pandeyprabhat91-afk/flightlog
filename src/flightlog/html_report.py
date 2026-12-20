# ruff: noqa: E501
"""Self-contained offline HTML report generated from the Analysis JSON."""

from __future__ import annotations

import datetime as _dt
import html

_EMBED_CSS = """
:root{--ink:#1B2A38;--muted:#55606C;--faint:#7F8B98;--line:#E4E8EC;--bg:#F5F7F5;--brand:#F07A12;--red:#B03A2E;--green:#1E7A4C;--amber:#A66A12;--navy:#23405B}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1040px;margin:0 auto;padding:26px 22px 60px}
.kicker{font-size:11px;font-weight:800;letter-spacing:1.4px;text-transform:uppercase;color:#1D7F93}
h1{font-size:30px;margin:4px 0 2px}h2{font-size:20px;color:var(--navy);margin:28px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{font-size:14px;color:#1D7F93;margin:18px 0 6px}
.meta{color:var(--muted);font-size:12px}.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11.5px}
.banner{border-radius:12px;padding:16px 18px;margin:16px 0;border:1px solid var(--line);background:#fff;border-left:6px solid var(--faint)}
.banner.fail{background:#FBEDEA;border-color:#E8C2BC;border-left-color:var(--red)}
.banner.caution{background:#FBF3E2;border-color:#EAD7B3;border-left-color:var(--amber)}
.banner.pass{background:#EAF5EE;border-color:#BFDCCB;border-left-color:var(--green)}
.banner .v{font-weight:800;font-size:12px;letter-spacing:.8px;text-transform:uppercase}
.banner h2{border:0;margin:2px 0;padding:0;font-size:23px;color:var(--ink)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:12px 0}
.kpi{background:#fff;border:1px solid var(--line);border-radius:10px;padding:9px 11px}.kpi b{display:block;font-size:16px}.kpi span{font-size:11px;color:var(--muted)}
.panel{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:10px 0}
.note{background:#EEF6F8;border:1px solid #CBE3E8;border-radius:10px;padding:10px 12px;margin:10px 0;font-size:13px}
.warn{background:#FBF3E2;border:1px solid #EAD7B3;border-radius:10px;padding:10px 12px;margin:10px 0;font-size:13px}
table{width:100%;border-collapse:collapse;font-size:12px;margin:8px 0;background:#fff}
th,td{padding:6px 8px;border:1px solid var(--line);text-align:left;vertical-align:top}th{background:#EEF2F5;color:var(--muted);font-size:10.5px;text-transform:uppercase;letter-spacing:.4px}
.num{text-align:right;font-variant-numeric:tabular-nums}
.chip{display:inline-block;border-radius:999px;padding:1px 7px;font-size:10px;font-weight:800;letter-spacing:.4px;border:1px solid}
.st-fail{background:#F9E6E3;color:#B03A2E;border-color:#E2B8B1}.st-caution{background:#FBF0DC;color:#A66A12;border-color:#E6D1AB}.st-pass{background:#E4F2E8;color:#1E7A4C;border-color:#B9D8C4}.st-unknown{background:#EEF1F4;color:#5A6672;border-color:#D5DDE3}
.check{padding:7px 0;border-bottom:1px solid #EEF1F4}.check ul{margin:4px 0 0 16px;padding:0;color:var(--muted);font-size:11.5px}
details{background:#fff;border:1px solid var(--line);border-radius:10px;padding:8px 11px;margin:6px 0}
summary{cursor:pointer;font-weight:650}
.tools{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.tools button{border:1px solid var(--line);background:#fff;border-radius:7px;padding:4px 9px;font:inherit;font-size:12px;cursor:pointer}
.tools button.on{background:#FFF1E5;border-color:var(--brand);color:#B85C0C}
.hidden{display:none}
footer{margin-top:30px;color:var(--faint);font-size:11px}
@media print{.tools{display:none}body{background:#fff}.wrap{max-width:none;padding:0}details{page-break-inside:avoid}}
"""


def _esc(v) -> str:
    return html.escape(str("" if v is None else v))


def _fmt(v, d=1, unit=""):
    if isinstance(v, bool) or v is None:
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return _esc(v)
    if f != f:
        return "—"
    s = f"{f:,.{d}f}"
    return _esc(s + ((" " + unit) if unit else ""))


def _chip(st) -> str:
    s = str(st or "UNKNOWN")
    return f'<span class="chip st-{s.lower()}">{_esc(s)}</span>'


def _tbl(headers, rows) -> str:
    if not rows:
        return ""
    h = "".join(f"<th>{_esc(x)}</th>" for x in headers)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


def build_html(a: dict, notes: str = "") -> str:
    hl = a.get("headline") or {}
    verdict = str(hl.get("verdict") or "UNKNOWN")
    ident = a.get("identity") or {}
    fileinfo = a.get("file") or {}
    metrics = a.get("metrics") or {}
    path = metrics.get("path") or {}
    flights = [f for f in (a.get("flights") or []) if f.get("kind") == "flight"]
    air = sum(float(f.get("duration_s") or 0) for f in flights)
    parts = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>FlightLog report — {_esc(fileinfo.get('name'))}</title>",
        f"<style>{_EMBED_CSS}</style></head><body><div class='wrap'>",
        "<div class='kicker'>FlightLog · offline forensic flight-log report</div>",
        f"<h1>{_esc(fileinfo.get('name'))}</h1>",
        "<div class='meta'>"
        + _esc(
            " · ".join(
                str(x)
                for x in (
                    ident.get("firmware"),
                    ident.get("board"),
                    ident.get("frame"),
                    f"UTC {ident.get('utc_start')} → {ident.get('utc_end')}",
                    f"{_esc(fileinfo.get('sha256', ''))}",
                )
                if x
            )
        )
        + "</div>",
        f"<div class='banner {verdict.lower()}'><div class='v'>{_esc(verdict)} · overall verdict</div>"
        f"<h2>{_esc(hl.get('title'))}</h2><div>{_esc(hl.get('summary'))}</div></div>",
        f"<p>{(a.get('narrative') or {}).get('what_happened', '')}</p>",
    ]
    if a.get("warnings"):
        parts.append(
            "<div class='warn'><b>Notes on this log</b><ul>"
            + "".join(f"<li>{_esc(w)}</li>" for w in a["warnings"])
            + "</ul></div>"
        )
    if notes.strip():
        parts.append(
            f"<div class='panel'><h3>Analyst notes</h3>{_esc(notes).replace(chr(10), '<br>')}</div>"
        )
    parts.append(
        "<div class='grid'>"
        + "".join(
            f"<div class='kpi'><b>{v}</b><span>{_esc(lab)}</span></div>"
            for v, lab in [
                (str(len(flights)), "flights"),
                (_fmt(air / 60.0, 1, "min"), "airborne"),
                (_fmt(path.get("peak_agl_m"), 1, "m"), "peak AGL"),
                (
                    _fmt(
                        (path.get("path_m") or 0) / 1000.0
                        if path.get("path_m") is not None
                        else None,
                        2,
                        "km",
                    ),
                    "path",
                ),
                (_fmt(path.get("max_speed_ms"), 1, "m/s"), "max speed"),
                (_fmt((metrics.get("battery") or {}).get("volt_min"), 2, "V"), "min pack voltage"),
            ]
        )
        + "</div>"
    )
    # fixes
    fixes = a.get("fixes") or []
    if fixes:
        parts.append("<h2>Ranked fixes</h2>")
        parts.append(
            _tbl(
                ["Priority", "Fix", "Detail", "Check"],
                [
                    [
                        _esc(f.get("priority")),
                        f"<b>{_esc(f.get('title'))}</b>",
                        _esc(f.get("detail")),
                        f"<span class='mono'>{_esc(f.get('from'))}</span>",
                    ]
                    for f in fixes
                ],
            )
        )
    # checks
    checks = a.get("checks") or []
    parts.append("<h2>Checks</h2>")
    parts.append(
        "<div class='tools'><button class='on' data-f='ALL'>All "
        + str(len(checks))
        + "</button>"
        + "".join(
            f"<button data-f='{st}'>{st} {sum(1 for c in checks if c.get('status') == st)}</button>"
            for st in ("FAIL", "CAUTION", "UNKNOWN", "PASS")
        )
        + "</div>"
    )
    for c in checks:
        ev = "".join(f"<li>{_esc(e)}</li>" for e in (c.get("evidence") or []))
        parts.append(
            f"<div class='check' data-status='{_esc(c.get('status'))}'>"
            f"{_chip(c.get('status'))} <b>{_esc(c.get('title'))}</b> "
            f"<span class='mono'>{_esc(c.get('id'))}</span>"
            f"<div>{_esc(c.get('summary'))}</div>" + (f"<ul>{ev}</ul>" if ev else "") + "</div>"
        )
    # data quality
    q = a.get("data_quality") or {}
    if q:
        parts.append("<h2>Data quality &amp; coverage</h2>")
        parts.append(
            f"<p>{_fmt(q.get('records'), 0)} records over {_fmt(q.get('span_s'), 1, 's')}; "
            f"{q.get('streams_present', 0)}/{q.get('streams_checked', 0)} key streams logged; "
            f"{len(q.get('gaps') or [])} stream(s) with gaps; {len(q.get('frozen') or [])} frozen.</p>"
        )
        if q.get("missing"):
            parts.append(f"<div class='note'>Not logged: {_esc(', '.join(q['missing']))}</div>")
        if q.get("gaps"):
            parts.append(
                _tbl(
                    ["Message", "Normal interval (s)", "Gaps", "Max gap (s)", "At t (s)"],
                    [
                        [
                            _esc(g.get("message")),
                            _fmt(g.get("normal_s"), 2),
                            _esc(g.get("gaps")),
                            _fmt(g.get("max_gap_s"), 1),
                            _fmt(g.get("at_t"), 1),
                        ]
                        for g in q["gaps"]
                    ],
                )
            )
        unk = (q.get("checks") or {}).get("unknown_items") or []
        if unk:
            parts.append("<h3>Not assessable from this log</h3>")
            parts.append(
                _tbl(
                    ["Check", "Id", "Reason"],
                    [[_esc(u.get("title")), _esc(u.get("id")), _esc(u.get("reason"))] for u in unk],
                )
            )
    # flight table & mission
    if a.get("flights"):
        parts.append("<h2>Flights</h2>")
        parts.append(
            _tbl(
                ["Flight", "Start (s)", "Duration (s)", "Peak AGL (m)", "Mode", "Outcome"],
                [
                    [
                        _esc(f.get("label")),
                        _fmt(f.get("start_s"), 1),
                        _fmt(f.get("duration_s"), 1),
                        _fmt(f.get("peak_agl_m"), 1),
                        _esc(f.get("mode") or "—"),
                        _esc(f.get("outcome")),
                    ]
                    for f in (a.get("flights") or [])
                ],
            )
        )
    tr = a.get("track") or {}
    if tr.get("available"):
        parts.append("<h2>Flight track</h2>")
        parts.append(
            f"<p>{_esc(tr.get('source'))} · {_fmt(tr.get('count'), 0)} fixes · "
            f"home {_fmt((tr.get('home') or {}).get('lat'), 5)}, {_fmt((tr.get('home') or {}).get('lng'), 5)}.</p>"
        )
        est = tr.get("last_estimate")
        if est:
            parts.append(
                f"<div class='note'>Extrapolated end position: {_fmt(est.get('lat'), 6)}, "
                f"{_fmt(est.get('lng'), 6)} (±{_fmt(est.get('uncertainty_m'), 0, 'm')}).</div>"
            )
    if a.get("mission"):
        parts.append("<h2>Mission waypoints</h2>")
        parts.append(
            _tbl(
                ["#", "Command", "Lat, Lng", "Alt", "Closest approach"],
                [
                    [
                        _esc(m.get("num")),
                        _esc(m.get("label")),
                        f"{_fmt(m.get('lat'), 5)}, {_fmt(m.get('lng'), 5)}"
                        if m.get("lat") is not None
                        else "—",
                        f"{_fmt(m.get('alt_m'), 0, 'm')} {_esc(m.get('alt_ref', ''))}"
                        if m.get("alt_m") is not None
                        else "—",
                        f"within {_fmt(m.get('closest_m'), 0, 'm')} at {_fmt(m.get('closest_t'), 1, 's')}"
                        if m.get("closest_m") is not None
                        else "—",
                    ]
                    for m in a["mission"]
                ],
            )
        )
    env = metrics.get("environment") or {}
    if env:
        parts.append("<h2>Environment</h2>")
        parts.append(
            _tbl(
                ["Measurement", "Value"],
                [
                    ["Pressure", _fmt(env.get("pressure_pa"), 0, "Pa")],
                    ["Board temperature", _fmt(env.get("board_temp_c"), 1, "°C")],
                    ["Pressure altitude", _fmt(env.get("pressure_altitude_m"), 0, "m")],
                    ["Density altitude", _fmt(env.get("density_altitude_m"), 0, "m")],
                ],
            )
        )
    parts.append(
        "<footer>Generated locally by FlightLog — deterministic rules, no network or LLM. "
        f"Source SHA-256: <span class='mono'>{_esc(fileinfo.get('sha256'))}</span> · "
        f"engine {_esc(a.get('engine'))} · {_dt.datetime.now(_dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}</footer>"
    )
    script = """
<script>
(function(){
  var btns=[].slice.call(document.querySelectorAll('.tools button'));
  btns.forEach(function(b){b.addEventListener('click',function(){
    btns.forEach(function(x){x.classList.remove('on')});b.classList.add('on');
    var f=b.getAttribute('data-f');
    [].forEach.call(document.querySelectorAll('.check[data-status]'),function(c){
      c.classList.toggle('hidden', f!=='ALL' && c.getAttribute('data-status')!==f);
    });
  });});
})();
</script>"""
    parts.append(script + "</div></body></html>")
    return "\n".join(parts)
