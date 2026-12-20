"""GPS track, mission waypoints and offline geospatial exports for the Analysis JSON."""

from __future__ import annotations

import datetime as _dt
import json
import math
from xml.sax.saxutils import escape

import numpy as np

from .model import ParsedLog

CMD_LABELS = {
    16: "Waypoint",
    17: "Loiter",
    18: "Loiter turns",
    19: "Loiter time",
    20: "RTL",
    21: "Land",
    22: "Takeoff",
    82: "Spline waypoint",
    177: "Spline waypoint",
}
_MAX_TRACK_POINTS = 1500
_M_PER_DEG_LAT = 110540.0
_M_PER_DEG_LNG_EQ = 111320.0


def _cmd_label(cmd: int) -> str:
    return CMD_LABELS.get(int(cmd), f"Command {int(cmd)}")


def mission_from_parsed(p: ParsedLog) -> list[dict]:
    if not p.has("CMD"):
        return []
    c = p.columns["CMD"]
    n = len(c.get("sec", []))
    if n == 0:
        return []
    rows: dict[int, dict] = {}
    for i in range(n):
        cmd = _f(c.get("CId"), i)
        num = _f(c.get("CNum"), i)
        if cmd is None or num is None:
            continue
        lat = _f(c.get("Lat"), i)
        lng = _f(c.get("Lng"), i)
        alt = _f(c.get("Alt"), i)
        frame = _f(c.get("Frame"), i)
        has_pos = (
            lat is not None
            and lng is not None
            and -90.0 <= lat <= 90.0
            and -180.0 <= lng <= 180.0
            and abs(lat) > 1e-6
            and abs(lng) > 1e-6
        )
        fi = int(frame) if frame is not None else 0
        alt_ref = "AMSL" if fi == 0 else ("above home" if fi in (3, 10) else f"frame {fi}")
        rows[int(num)] = {
            "num": int(num),
            "cmd": int(cmd),
            "label": _cmd_label(int(cmd)),
            "lat": round(float(lat), 7) if has_pos else None,
            "lng": round(float(lng), 7) if has_pos else None,
            "alt_m": round(float(alt), 1) if (has_pos and alt is not None) else None,
            "frame": fi,
            "alt_ref": alt_ref,
        }
    return [rows[k] for k in sorted(rows)]


def _f(arr, i: int) -> float | None:
    if arr is None or i >= len(arr):
        return None
    v = float(arr[i])
    return v if math.isfinite(v) else None


def _to_local(lat0: float, lng0: float, lat, lng):
    lat = np.asarray(lat, dtype=float)
    lng = np.asarray(lng, dtype=float)
    x = (lng - lng0) * _M_PER_DEG_LNG_EQ * math.cos(math.radians(lat0))
    y = (lat - lat0) * _M_PER_DEG_LAT
    return x, y


def track_from_parsed(p: ParsedLog) -> dict:
    src = None
    sec = lat = lng = alt = rel = spd = None
    if p.has("POS"):
        c = p.columns["POS"]
        s = c.get("sec")
        la, ln = c.get("Lat"), c.get("Lng")
        if s is not None and la is not None and ln is not None:
            la = np.asarray(la, dtype=float)
            ln = np.asarray(ln, dtype=float)
            ok = (
                np.isfinite(s)
                & np.isfinite(la)
                & np.isfinite(ln)
                & (np.abs(la) > 1e-6)
                & (np.abs(ln) > 1e-6)
            )
            if ok.sum() >= 10:
                sec, lat, lng = np.asarray(s, float)[ok], la[ok], ln[ok]
                alt = np.asarray(c.get("Alt", np.full(len(la), np.nan)), float)[ok]
                alt = np.where(np.isfinite(alt) & (alt > -200.0) & (alt < 20000.0), alt, np.nan)
                base_alt = (
                    float(np.nanmedian(alt[: min(20, alt.size)]))
                    if np.isfinite(alt).any()
                    else np.nan
                )
                rel = alt - base_alt
                src = "POS (EKF fused position)"
    if src is None and p.has("GPS"):
        c = p.columns["GPS"]
        s = c.get("sec")
        la, ln = c.get("Lat"), c.get("Lng")
        if s is not None and la is not None and ln is not None:
            la = np.asarray(la, dtype=float)
            ln = np.asarray(ln, dtype=float)
            inst = c.get("I")
            base = np.ones(len(la), dtype=bool)
            if inst is not None:
                vals, cnts = np.unique(np.nan_to_num(inst, nan=0.0), return_counts=True)
                base = np.nan_to_num(inst, nan=0.0) == vals[int(np.argmax(cnts))]
            ok = (
                base
                & np.isfinite(s)
                & np.isfinite(la)
                & np.isfinite(ln)
                & (np.abs(la) > 1e-6)
                & (np.abs(ln) > 1e-6)
            )
            if ok.sum() >= 10:
                sec, lat, lng = np.asarray(s, float)[ok], la[ok], ln[ok]
                alt = np.asarray(c.get("Alt", np.full(len(la), np.nan)), float)[ok]
                alt = np.where(np.isfinite(alt) & (alt > -200.0) & (alt < 20000.0), alt, np.nan)
                rs = c.get("Spd")
                spd = np.asarray(rs, float)[ok] if rs is not None else None
                base_alt = (
                    float(np.nanmedian(alt[: min(20, alt.size)]))
                    if np.isfinite(alt).any()
                    else np.nan
                )
                rel = alt - base_alt
                src = "GPS primary receiver"
    if src is None or sec is None or len(sec) < 2:
        return {"available": False, "points": {}, "count": 0, "source": None}
    order = np.argsort(sec)
    sec, lat, lng, alt, rel = sec[order], lat[order], lng[order], alt[order], rel[order]
    if spd is not None:
        spd = spd[order]
    x, y = _to_local(float(lat[0]), float(lng[0]), lat, lng)
    if spd is None:
        dt = np.diff(sec, prepend=sec[0] - 1.0)
        dx = np.diff(x, prepend=x[0])
        dy = np.diff(y, prepend=y[0])
        with np.errstate(invalid="ignore", divide="ignore"):
            spd = np.hypot(dx, dy) / np.where(dt > 1e-3, dt, np.nan)
        spd[0] = spd[1] if len(spd) > 1 else 0.0
    # local metres -> track arrays
    idx = np.arange(len(sec))
    if len(idx) > _MAX_TRACK_POINTS:
        idx = np.unique(np.linspace(0, len(idx) - 1, _MAX_TRACK_POINTS).astype(int))
    out = {
        "available": True,
        "source": src,
        "count": int(len(sec)),
        "start_s": round(float(sec[0]), 2),
        "end_s": round(float(sec[-1]), 2),
        "t": [round(float(sec[i]), 2) for i in idx],
        "lat": [round(float(lat[i]), 6) for i in idx],
        "lng": [round(float(lng[i]), 6) for i in idx],
        "alt_m": [round(float(alt[i]), 1) if math.isfinite(alt[i]) else None for i in idx],
        "rel_m": [round(float(rel[i]), 1) if math.isfinite(rel[i]) else None for i in idx],
        "spd_ms": [round(float(spd[i]), 2) if math.isfinite(spd[i]) else None for i in idx],
        "home": {"lat": round(float(lat[0]), 6), "lng": round(float(lng[0]), 6)},
    }
    dt_end = float(p.span_s) - float(sec[-1])
    if dt_end > 1.5 and len(sec) >= 3:
        # direction from the last ~5 seconds of valid motion
        back = max(0, int(np.searchsorted(sec, sec[-1] - 5.0)))
        dx, dy = float(x[-1] - x[back]), float(y[-1] - y[back])
        dtv = float(sec[-1] - sec[back])
        vx, vy = (dx / dtv, dy / dtv) if dtv > 0.2 else (0.0, 0.0)
        v = math.hypot(vx, vy)
        if v > 0.5:
            ex = float(x[-1] + vx * dt_end)
            ey = float(y[-1] + vy * dt_end)
            coslat = math.cos(math.radians(float(lat[0])))
            elat = float(lat[0]) + ey / _M_PER_DEG_LAT
            elng = float(lng[0]) + ex / (_M_PER_DEG_LNG_EQ * coslat)
            out["last_estimate"] = {
                "t": round(float(p.span_s), 2),
                "from_t": round(float(sec[-1]), 2),
                "dt_s": round(dt_end, 1),
                "speed_ms": round(v, 2),
                "lat": round(elat, 6),
                "lng": round(elng, 6),
                "uncertainty_m": round(50.0 + 0.5 * v * dt_end, 0),
                "method": "constant-velocity extrapolation of the last 5 s of ground track",
            }
    return out


def annotate_mission(tr: dict, mission: list[dict]) -> None:
    """Add closest-approach distance/time for each planned waypoint to the mission list."""
    if not mission or not tr.get("available") or not tr.get("t"):
        return
    lat = np.asarray(tr.get("lat") or [], dtype=float)
    lng = np.asarray(tr.get("lng") or [], dtype=float)
    ts = np.asarray(tr.get("t") or [], dtype=float)
    ok = np.isfinite(lat) & np.isfinite(lng) & (np.abs(lat) > 1e-6) & (np.abs(lng) > 1e-6)
    if not ok.any():
        return
    home = tr.get("home") or {"lat": float(lat[ok][0]), "lng": float(lng[ok][0])}
    hlat, hlng = float(home["lat"]), float(home["lng"])
    for w in mission:
        if w.get("lat") is None or w.get("lng") is None:
            continue
        wx, wy = _to_local(hlat, hlng, w["lat"], w["lng"])
        px, py = _to_local(hlat, hlng, lat[ok], lng[ok])
        d = np.hypot(px - float(wx), py - float(wy))
        i = int(np.argmin(d))
        w["closest_m"] = round(float(d[i]), 1)
        w["closest_t"] = round(float(ts[ok][i]), 2)
        w["reached"] = bool(d[i] <= 30.0)


def _iso_time(utc_start: str | None, t: float) -> str | None:
    if not utc_start:
        return None
    try:
        base = _dt.datetime.fromisoformat(str(utc_start).replace("Z", "+00:00"))
        return (base + _dt.timedelta(seconds=float(t))).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


def _marker_list(a: dict) -> list[dict]:
    return [
        {
            "t": round(float(m.get("t", 0.0)), 2),
            "kind": str(m.get("kind") or "marker"),
            "label": str(m.get("label") or m.get("kind") or ""),
        }
        for m in (a.get("markers") or [])
        if m.get("t") is not None
    ]


def export_kml(a: dict) -> str:
    tr = a.get("track") or {}
    name = (a.get("file") or {}).get("name") or "FlightLog"
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
        f"<name>{escape(str(name))} — FlightLog track</name>",
        '<Style id="track"><LineStyle><color>ff1980fc</color><width>3</width></LineStyle></Style>',
        '<Style id="wp"><IconStyle><color>ff1980fc</color></IconStyle></Style>',
        '<Style id="event"><IconStyle><color>ff2a2ac9</color></IconStyle></Style>',
    ]
    if tr.get("available") and tr.get("t"):
        coords = []
        for lat, lng, alt in zip(
            tr.get("lat") or [], tr.get("lng") or [], tr.get("alt_m") or [], strict=False
        ):
            if lat is None or lng is None:
                continue
            al = alt if alt is not None else 0.0
            coords.append(f"{lng},{lat},{al}")
        if coords:
            joined = " ".join(coords)
            out.append(
                "<Placemark><name>Flight track</name><styleUrl>#track</styleUrl>"
                f"<LineString><tessellate>1</tessellate><coordinates>{joined}</coordinates>"
                "</LineString></Placemark>"
            )
    for m in a.get("mission") or []:
        if m.get("lat") is None or m.get("lng") is None:
            continue
        desc = f"{m.get('label')} #{m.get('num')}"
        if m.get("alt_m") is not None:
            desc += f" · {m['alt_m']} m {m.get('alt_ref', '')}"
        coords_xml = f"{m['lng']},{m['lat']},{m.get('alt_m') or 0}"
        out.append(
            f"<Placemark><name>{escape(desc)}</name><styleUrl>#wp</styleUrl>"
            f"<Point><coordinates>{coords_xml}</coordinates></Point></Placemark>"
        )
    for mk in _marker_list(a):
        # nearest track point to the marker time
        if not tr.get("t"):
            continue
        ts = np.asarray(tr["t"], dtype=float)
        i = int(np.argmin(np.abs(ts - mk["t"])))
        lat = (tr.get("lat") or [None])[i]
        lng = (tr.get("lng") or [None])[i]
        if lat is None or lng is None:
            continue
        out.append(
            f"<Placemark><name>{escape(mk['label'])} (t={mk['t']:.1f} s)</name>"
            f"<styleUrl>#event</styleUrl><Point><coordinates>{lng},{lat},0</coordinates></Point></Placemark>"
        )
    est = tr.get("last_estimate")
    if est:
        out.append(
            "<Placemark><name>Estimated final position (extrapolated)</name>"
            f"<description>±{est['uncertainty_m']:.0f} m · {escape(est['method'])}</description>"
            f"<Point><coordinates>{est['lng']},{est['lat']},0</coordinates></Point></Placemark>"
        )
    out.append("</Document></kml>")
    return "\n".join(out) + "\n"


def export_gpx(a: dict) -> str:
    tr = a.get("track") or {}
    utc = (a.get("identity") or {}).get("utc_start")
    name = (a.get("file") or {}).get("name") or "FlightLog"
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="FlightLog" xmlns="http://www.topografix.com/GPX/1/1">',
        f"<metadata><name>{escape(str(name))} — FlightLog track</name></metadata>",
    ]
    if tr.get("available") and tr.get("t"):
        out.append("<trk><name>Flight track</name><trkseg>")
        for t, lat, lng, alt in zip(
            tr["t"], tr.get("lat") or [], tr.get("lng") or [], tr.get("alt_m") or [], strict=False
        ):
            if lat is None or lng is None:
                continue
            ele = f"<ele>{alt}</ele>" if alt is not None else ""
            tm = _iso_time(utc, t)
            tm = f"<time>{tm}</time>" if tm else ""
            out.append(f'<trkpt lat="{lat}" lon="{lng}">{ele}{tm}</trkpt>')
        out.append("</trkseg></trk>")
    for m in a.get("mission") or []:
        if m.get("lat") is None or m.get("lng") is None:
            continue
        wname = f"{escape(m.get('label', ''))} #{m.get('num')}"
        wdesc = f"{escape(str(m.get('alt_m') or ''))} m {escape(m.get('alt_ref', ''))}"
        out.append(
            f'<wpt lat="{m["lat"]}" lon="{m["lng"]}"><name>{wname}</name><desc>{wdesc}</desc></wpt>'
        )
    out.append("</gpx>")
    return "\n".join(out) + "\n"


def export_geojson(a: dict) -> str:
    tr = a.get("track") or {}
    utc = (a.get("identity") or {}).get("utc_start")
    feats = []
    if tr.get("available") and tr.get("t"):
        coords = []
        times = []
        for t, lat, lng, alt in zip(
            tr["t"], tr.get("lat") or [], tr.get("lng") or [], tr.get("alt_m") or [], strict=False
        ):
            if lat is None or lng is None:
                continue
            coords.append([lng, lat, alt])
            tm = _iso_time(utc, t)
            times.append(tm or round(float(t), 2))
        feats.append(
            {
                "type": "Feature",
                "properties": {"name": "flight_track", "source": tr.get("source"), "times": times},
                "geometry": {"type": "LineString", "coordinates": coords},
            }
        )
    for m in a.get("mission") or []:
        if m.get("lat") is None or m.get("lng") is None:
            continue
        feats.append(
            {
                "type": "Feature",
                "properties": {
                    "kind": "mission",
                    "num": m.get("num"),
                    "label": m.get("label"),
                    "alt_m": m.get("alt_m"),
                    "alt_ref": m.get("alt_ref"),
                },
                "geometry": {"type": "Point", "coordinates": [m["lng"], m["lat"], m.get("alt_m")]},
            }
        )
    for mk in _marker_list(a):
        feats.append(
            {
                "type": "Feature",
                "properties": {
                    "kind": "marker",
                    "marker": mk["kind"],
                    "label": mk["label"],
                    "t": mk["t"],
                },
                "geometry": {"type": "Point", "coordinates": []},
            }
        )
    est = tr.get("last_estimate")
    if est:
        feats.append(
            {
                "type": "Feature",
                "properties": {
                    "kind": "estimated_end",
                    "uncertainty_m": est["uncertainty_m"],
                    "method": est["method"],
                    "t": est["t"],
                },
                "geometry": {"type": "Point", "coordinates": [est["lng"], est["lat"], None]},
            }
        )
    return json.dumps({"type": "FeatureCollection", "features": feats}, indent=1)


def export_series_csv(a: dict) -> str:
    rows = ["group,field,t,v"]
    s = a.get("series") or {}

    def walk(prefix: str, obj):
        if isinstance(obj, dict) and ("t" in obj or "v" in obj):
            ts = obj.get("t") or []
            vs = obj.get("v") or []
            for t, v in zip(ts, vs, strict=False):
                rows.append(f"{prefix},{t if t is not None else ''},{v if v is not None else ''}")
        elif isinstance(obj, dict):
            for k, v in obj.items():
                walk(prefix + ("." if prefix else "") + str(k), v)

    if isinstance(s, dict):
        for key, val in s.items():
            if key == "t_unit":
                continue
            walk(str(key), val)
    return "\n".join(rows) + "\n"
