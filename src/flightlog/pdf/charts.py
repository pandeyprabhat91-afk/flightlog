"""Matplotlib chart rendering for the PDF report (light theme, embedded PNG)."""

from __future__ import annotations

import io
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image as PILImage  # noqa: E402
from reportlab.platypus import Image as RLImage  # noqa: E402

from .fonts import register_matplotlib  # noqa: E402
from .style import AVAIL_W  # noqa: E402

_FONT_FAMILY = register_matplotlib()
if _FONT_FAMILY:
    plt.rcParams["font.family"] = _FONT_FAMILY
    plt.rcParams["axes.unicode_minus"] = False

PAL = {
    "brand": "#1D7F93",
    "teal": "#2E8C7E",
    "green": "#1E7A4C",
    "amber": "#A66A12",
    "red": "#B03A2E",
    "violet": "#5B4B8A",
    "gray": "#8A97A3",
    "light": "#C8D2D8",
}
_MK = {
    "takeoff": "#1E7A4C",
    "impact": "#B03A2E",
    "fall_start": "#B03A2E",
    "crash_disarm": "#B03A2E",
    "disarm": "#8A97A3",
}


def _pairs(line: dict | None):
    if not line:
        return [], []
    ts = line.get("t") or []
    vs = line.get("v") or []
    t2, v2 = [], []
    for i in range(min(len(ts), len(vs))):
        if ts[i] is not None and vs[i] is not None:
            try:
                tf, vf = float(ts[i]), float(vs[i])
            except (TypeError, ValueError):
                continue
            if tf == tf and vf == vf:
                t2.append(tf)
                v2.append(vf)
    return t2, v2


def _clip(t, v, wins):
    if not wins:
        return t, v
    t2, v2 = [], []
    for a, b in zip(t, v, strict=False):
        if any(w[0] - 1 <= a <= w[1] + 1 for w in wins):
            t2.append(a)
            v2.append(b)
    return t2, v2


def chart(
    lines: list[dict],
    *,
    markers: list[dict] | None = None,
    thresholds: list[dict] | None = None,
    wins: list[list[float]] | None = None,
    height: float = 2.25,
) -> RLImage | None:
    """Return a ReportLab Image for the given chart spec, or None when there is no data."""
    data = []
    for ln in lines:
        t, v = _pairs(ln.get("line"))
        t, v = _clip(t, v, wins)
        if len(t) >= 2:
            data.append(
                (t, v, ln.get("name", ""), ln.get("color", PAL["brand"]), ln.get("dash", False))
            )
    if not data:
        return None
    fig_w = 7.4
    fig, ax = plt.subplots(figsize=(fig_w, height), dpi=150)
    fig.patch.set_facecolor("#F5F7F5")
    ax.set_facecolor("#FBFCFB")
    for t, v, name, col, dash in data:
        ax.plot(
            t,
            v,
            label=name,
            color=col,
            lw=1.55,
            ls=(0, (4, 3)) if dash else "-",
            solid_capstyle="round",
        )
    xmin, xmax = min(min(d[0]) for d in data), max(max(d[0]) for d in data)
    if xmax <= xmin:
        xmax = xmin + 1
    for th in thresholds or []:
        ax.axhline(th["y"], color=th.get("color", PAL["amber"]), lw=1.0, ls=(0, (4, 3)), alpha=0.9)
        ax.text(
            xmin + 0.01 * (xmax - xmin),
            th["y"],
            th.get("label", ""),
            color=th.get("color", PAL["amber"]),
            fontsize=5.6,
            va=th.get("va", "bottom"),
            ha="left",
        )
    for mk in markers or []:
        t = mk.get("t")
        if t is None or t < xmin or t > xmax:
            continue
        ax.axvline(t, color=_MK.get(mk.get("kind"), "#8A97A3"), lw=0.9, ls=(0, (3, 4)), alpha=0.75)
    ax.set_xlim(xmin, xmax)
    ax.grid(True, color="#E3E8E5", lw=0.55)
    ax.tick_params(labelsize=6.2, colors="#5A6672", length=2.2, width=0.6)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#C9D2D8")
        ax.spines[side].set_linewidth(0.7)
    names = [d[2] for d in data]
    if any(names):
        ax.legend(
            loc="upper center",
            bbox_to_anchor=(0.5, -0.16),
            ncol=min(4, len(data)),
            fontsize=6.0,
            frameon=False,
            handlelength=1.6,
            columnspacing=1.2,
        )
    fig.tight_layout(pad=0.35)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    w_px, h_px = PILImage.open(buf).size
    buf.seek(0)
    width = AVAIL_W - 4
    return RLImage(buf, width=width, height=width * h_px / max(w_px, 1))


def _series_lines(s: dict, key: str, specs: list[tuple[str, str, str, bool]]) -> list[dict]:
    src = s.get(key) or {}
    out = []
    for field, name, color, dash in specs:
        if src.get(field):
            out.append({"line": src[field], "name": name, "color": color, "dash": dash})
    return out


def timeline(a: dict) -> RLImage | None:
    """Horizontal strip of armed windows and airborne episodes across the whole log."""
    seg = a.get("segments") or {}
    armed = seg.get("armed_windows") or []
    air = seg.get("airborne") or []
    if not armed and not air:
        return None
    ends = [float(w.get("end_s") or 0.0) for w in armed + air]
    xmax = max(ends + [1.0])
    fig, ax = plt.subplots(figsize=(7.4, 0.9), dpi=150)
    fig.patch.set_facecolor("#F5F7F5")
    ax.set_facecolor("#FBFCFB")
    for w in armed:
        w0, w1 = float(w.get("start_s") or 0.0), float(w.get("end_s") or 0.0)
        ax.barh([1], [max(w1 - w0, xmax * 0.001)], left=w0, height=0.5, color="#C8D2D8")
    for w in air:
        w0, w1 = float(w.get("start_s") or 0.0), float(w.get("end_s") or 0.0)
        col = (
            PAL["brand"]
            if w.get("outcome") == "landed"
            else (PAL["amber"] if w.get("outcome") == "cut_off" else PAL["red"])
        )
        ax.barh([0], [max(w1 - w0, xmax * 0.001)], left=w0, height=0.5, color=col)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["Airborne", "Armed"], fontsize=6.0, color="#5A6672")
    ax.set_xlim(0, xmax)
    ax.set_ylim(-0.6, 1.6)
    ax.grid(True, axis="x", color="#E3E8E5", lw=0.55)
    ax.tick_params(axis="x", labelsize=6.0, colors="#5A6672", length=2.2, width=0.6)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#C9D2D8")
    ax.spines["bottom"].set_linewidth(0.7)
    fig.tight_layout(pad=0.25)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    w_px, h_px = PILImage.open(buf).size
    buf.seek(0)
    width = AVAIL_W - 4
    return RLImage(buf, width=width, height=width * h_px / max(w_px, 1))


def track_map(a: dict) -> RLImage | None:
    """Offline local-plane flight track map with mission waypoints and end estimate."""
    tr = a.get("track") or {}
    if not tr.get("available") or len(tr.get("t") or []) < 2:
        return None
    lat = np.asarray(tr.get("lat") or [], dtype=float)
    lng = np.asarray(tr.get("lng") or [], dtype=float)
    ok = np.isfinite(lat) & np.isfinite(lng)
    if ok.sum() < 2:
        return None
    home = tr.get("home") or {}
    lat0 = float(home.get("lat") or lat[ok][0])
    lng0 = float(home.get("lng") or lng[ok][0])
    kx = 111320.0 * math.cos(math.radians(lat0))
    x = (lng - lng0) * kx
    y = (lat - lat0) * 110540.0
    rel = tr.get("rel_m") or []
    relv = np.array([float(v) if v is not None else np.nan for v in rel], dtype=float)
    segs = [[(x[i], y[i]), (x[i + 1], y[i + 1])] for i in range(len(x) - 1)]
    fig, ax = plt.subplots(figsize=(7.4, 3.5), dpi=150)
    fig.patch.set_facecolor("#F5F7F5")
    ax.set_facecolor("#FBFCFB")
    if np.isfinite(relv).sum() >= 2 and len(segs):
        mids = []
        for i in range(len(segs)):
            vals = [relv[j] for j in (i, i + 1) if j < len(relv) and np.isfinite(relv[j])]
            mids.append(float(np.mean(vals)) if vals else np.nan)
        mid = np.array(mids, dtype=float)
        if np.isfinite(mid).any():
            from matplotlib.collections import LineCollection

            lc = LineCollection(segs, cmap="viridis", linewidth=1.5)
            rel_finite = relv[np.isfinite(relv)]
            if rel_finite.size >= 10:
                lo, hi = (float(v) for v in np.percentile(rel_finite, [2, 98]))
                lc.set_clim(lo, hi)
            lc.set_array(np.nan_to_num(mid, nan=float(np.nanmedian(relv))))
            ax.add_collection(lc)
            ax.autoscale()
            cb = fig.colorbar(lc, ax=ax, fraction=0.025, pad=0.015)
            cb.set_label("height above home (m)", fontsize=5.8)
            cb.ax.tick_params(labelsize=5.2)
        else:
            ax.plot(x, y, color=PAL["brand"], lw=1.4)
    else:
        ax.plot(x, y, color=PAL["brand"], lw=1.4)
    ax.scatter([0], [0], marker="o", s=18, color=PAL["green"], zorder=5, label="home")
    mission = a.get("mission") or []
    if mission:
        mx, my, labels = [], [], []
        for m in mission:
            if m.get("lat") is None or m.get("lng") is None:
                continue
            mx.append((m["lng"] - lng0) * kx)
            my.append((m["lat"] - lat0) * 110540.0)
            labels.append(str(m.get("num")))
        if mx:
            ax.scatter(
                mx, my, marker="s", s=22, color=PAL["violet"], zorder=5, label="planned waypoint"
            )
            for px, py, lab in zip(mx, my, labels, strict=False):
                ax.text(px, py, lab, fontsize=5.5, color=PAL["violet"], ha="left", va="bottom")
    est = tr.get("last_estimate")
    if est:
        ex = (float(est["lng"]) - lng0) * kx
        ey = (float(est["lat"]) - lat0) * 110540.0
        ax.scatter(
            [ex], [ey], marker="X", s=32, color=PAL["red"], zorder=6, label="extrapolated end"
        )
    ax.set_xlabel("east from home (m)", fontsize=6.0, color="#5A6672")
    ax.set_ylabel("north from home (m)", fontsize=6.0, color="#5A6672")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(True, color="#E3E8E5", lw=0.55)
    ax.tick_params(labelsize=5.6, colors="#5A6672", length=2.0, width=0.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#C9D2D8")
        ax.spines[side].set_linewidth(0.6)
    ax.legend(loc="upper right", fontsize=5.6, frameon=False)
    fig.tight_layout(pad=0.3)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    w_px, h_px = PILImage.open(buf).size
    buf.seek(0)
    width = AVAIL_W - 4
    return RLImage(buf, width=width, height=width * h_px / max(w_px, 1))


def spectrum_lines(a: dict) -> list[dict]:
    spec = ((a.get("metrics") or {}).get("spectrum")) or {}
    freq = spec.get("freq_hz") or []
    series = spec.get("series") or {}
    if not freq or not series:
        return []
    peaks = spec.get("peaks") or []
    axis_by_inst = {}
    for pk in peaks:
        inst = str(pk.get("instance"))
        if inst not in axis_by_inst:
            axis_by_inst[inst] = pk.get("axis") or "z"
    out = []
    colors = [PAL["brand"], PAL["amber"], PAL["violet"], PAL["green"]]
    for i, inst in enumerate(sorted(series, key=lambda x: (len(x), x))):
        axes = series.get(inst) or {}
        axis = axis_by_inst.get(inst) or "z"
        if axis not in axes and axes:
            axis = next(iter(axes))
        vals = axes.get(axis) if axes else None
        if vals:
            out.append(
                {
                    "line": {"t": freq, "v": vals},
                    "name": f"IMU {inst} {axis}",
                    "color": colors[i % len(colors)],
                }
            )
    return out


def for_analysis(a: dict) -> dict[str, RLImage]:
    """Build every chart the report can show from the Analysis JSON."""
    s = a.get("series") or {}
    wins = [
        [f["start_s"], f["end_s"]] for f in (a.get("flights") or []) if f.get("kind") == "flight"
    ]
    wins = wins or None
    markers = a.get("markers") or []
    cfg = (a.get("config") or {}).get("relevant") or {}
    out: dict[str, RLImage] = {}

    def add(key, lines, **kw):
        img = chart(lines, **kw)
        if img is not None:
            out[key] = img

    tl = timeline(a)
    if tl is not None:
        out["timeline"] = tl
    tm = track_map(a)
    if tm is not None:
        out["track"] = tm

    add(
        "alt",
        _series_lines(
            s,
            "alt",
            [
                ("baro_amsl", "baro AMSL", PAL["brand"], False),
                ("gps_amsl", "GPS AMSL", PAL["green"], False),
                ("lidar_agl", "lidar AGL", PAL["teal"], False),
            ],
        ),
        markers=markers,
        wins=wins,
    )

    add(
        "speed",
        _series_lines(
            s,
            "speed",
            [
                ("ground", "ground speed", PAL["teal"], False),
                ("vertical", "vertical speed (down +)", PAL["violet"], False),
            ],
        ),
        markers=markers,
        wins=wins,
    )

    thr = []
    if isinstance(cfg.get("BATT_LOW_VOLT"), (int, float)) and cfg["BATT_LOW_VOLT"] > 0:
        thr.append(
            {
                "y": cfg["BATT_LOW_VOLT"],
                "label": f"low {cfg['BATT_LOW_VOLT']:g} V",
                "color": PAL["amber"],
                "va": "bottom",
            }
        )
    if isinstance(cfg.get("BATT_CRT_VOLT"), (int, float)) and cfg["BATT_CRT_VOLT"] > 0:
        thr.append(
            {
                "y": cfg["BATT_CRT_VOLT"],
                "label": f"critical {cfg['BATT_CRT_VOLT']:g} V",
                "color": PAL["red"],
                "va": "top",
            }
        )
    add(
        "voltage",
        _series_lines(
            s,
            "voltage",
            [
                ("measured", "measured", PAL["brand"], False),
                ("resting", "resting estimate (failsafe source)", PAL["gray"], True),
            ],
        ),
        thresholds=thr,
        wins=wins,
    )

    add(
        "current",
        _series_lines(
            s,
            "current",
            [
                ("amps", "current", PAL["violet"], False),
            ],
        ),
        wins=wins,
    )

    add(
        "motors",
        _series_lines(
            s,
            "motors",
            [
                ("max", "strongest", "#B9D9DF", False),
                ("mean", "mean", PAL["brand"], False),
                ("min", "weakest", PAL["light"], False),
            ],
        ),
        wins=wins,
    )

    vb = s.get("vibe") or {}
    vlines = []
    for i, k in enumerate(sorted(vb)):
        vlines.append(
            {
                "line": vb[k],
                "name": k.replace("imu", "IMU "),
                "color": [PAL["brand"], PAL["amber"], PAL["violet"], PAL["green"]][i % 4],
            }
        )
    add(
        "vibe",
        vlines,
        thresholds=[
            {"y": 30, "label": "30 concern", "color": PAL["amber"]},
            {"y": 60, "label": "60 fail", "color": PAL["red"]},
        ],
        wins=wins,
    )

    add(
        "att",
        _series_lines(
            s,
            "att",
            [
                ("roll", "roll", PAL["brand"], False),
                ("pitch", "pitch", PAL["teal"], False),
            ],
        ),
        wins=wins,
    )

    add(
        "nsats",
        _series_lines(
            s,
            "gps",
            [
                ("nsats", "satellites", PAL["teal"], False),
            ],
        ),
        wins=wins,
    )

    add(
        "hdop",
        _series_lines(
            s,
            "gps",
            [
                ("hdop", "HDOP", PAL["amber"], False),
            ],
        ),
        wins=wins,
    )

    add(
        "rc",
        _series_lines(
            s,
            "rc",
            [
                ("c1", "RCIN C1", PAL["brand"], False),
                ("c2", "RCIN C2", PAL["teal"], False),
                ("c3", "RCIN C3", PAL["violet"], False),
                ("c4", "RCIN C4", PAL["amber"], False),
            ],
        ),
        wins=wins,
    )

    spec = spectrum_lines(a)
    if spec:
        img = chart(spec, height=2.0)
        if img is not None:
            out["spectrum"] = img
    return out
