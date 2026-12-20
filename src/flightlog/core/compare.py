"""Compare two Analysis JSON documents (before/after repair, tuning or incident)."""

from __future__ import annotations

import math

_LEARNED_PREFIXES = (
    "COMPASS_OFS",
    "COMPASS_DIA",
    "COMPASS_ODI",
    "COMPASS_MOT",
    "COMPASS_SCALE",
    "COMPASS_LEARN",
    "MOT_THST_HOVER",
    "BARO_ALT_OFFSET",
    "BARO_GND_TEMP",
)

_SEV = {"PASS": 0, "UNKNOWN": 1, "CAUTION": 2, "FAIL": 3}


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)) and math.isfinite(float(v)):
        return float(v)
    return None


def _max_dict(d) -> float | None:
    vals = [_num(v) for v in (d or {}).values()]
    vals = [v for v in vals if v is not None]
    return max(vals) if vals else None


def _sum_dict(d) -> float | None:
    vals = [_num(v) for v in (d or {}).values()]
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


def _values(a: dict) -> dict[str, float | None]:
    m = a.get("metrics") or {}
    path = m.get("path") or {}
    bat = m.get("battery") or {}
    vibe = m.get("vibe") or {}
    mo = m.get("motors") or {}
    flights = [f for f in (a.get("flights") or []) if f.get("kind") == "flight"]
    recs = (m.get("gps") or {}).get("receivers") or []
    fix = min(
        (_num(r.get("fix_pct")) for r in recs if _num(r.get("fix_pct")) is not None), default=None
    )
    hdop = max(
        (_num(r.get("hdop_max")) for r in recs if _num(r.get("hdop_max")) is not None), default=None
    )
    eco = m.get("environment") or {}
    dq = a.get("data_quality") or {}
    return {
        "span_s": _num((a.get("identity") or {}).get("span_s")),
        "flights": float(len(flights)),
        "max_agl_m": _num(path.get("peak_agl_m")),
        "distance_km": (_num(path.get("path_m")) or 0.0) / 1000.0
        if _num(path.get("path_m")) is not None
        else None,
        "max_speed_ms": _num(path.get("max_speed_ms")),
        "min_pack_v": _num(bat.get("volt_min")),
        "peak_vibe_ms2": _max_dict(vibe.get("peak_z")),
        "clip_total": _sum_dict(vibe.get("clip_delta")),
        "motor_imbalance_pct": _num(mo.get("imbalance_final")),
        "gps_fix_pct": fix,
        "hdop_max": hdop,
        "density_alt_m": _num(eco.get("density_altitude_m")),
        "stream_gaps": float(len(dq.get("gaps") or [])) if dq else None,
    }


_SPECS = [
    ("span_s", "Span", 1, "s", None),
    ("flights", "Flights", 0, "", None),
    ("max_agl_m", "Max AGL", 1, "m", None),
    ("distance_km", "Distance", 2, "km", None),
    ("max_speed_ms", "Max speed", 1, "m/s", None),
    ("min_pack_v", "Min pack voltage", 2, "V", "lower_worse"),
    ("peak_vibe_ms2", "Peak vibration", 1, "m/s²", "higher_worse"),
    ("clip_total", "Accel clip count", 0, "", "higher_worse"),
    ("motor_imbalance_pct", "Motor imbalance", 1, "%", "higher_worse"),
    ("gps_fix_pct", "GPS fix %", 1, "%", "lower_worse"),
    ("hdop_max", "Worst HDOP", 2, "", "higher_worse"),
    ("density_alt_m", "Density altitude", 0, "m", None),
]


def compare_analyses(a: dict, b: dict) -> dict:
    va, vb = _values(a), _values(b)
    measurements = []
    for key, label, dec, unit, direction in _SPECS:
        x, y = va.get(key), vb.get(key)
        item = {
            "key": key,
            "label": label,
            "unit": unit,
            "decimals": dec,
            "a": round(x, dec + 2) if x is not None else None,
            "b": round(y, dec + 2) if y is not None else None,
            "direction": direction,
        }
        if x is None or y is None:
            item["delta"] = None
            item["change"] = "not_comparable"
            item["reason"] = "not recorded in " + ("earlier log" if x is None else "later log")
        else:
            delta = y - x
            item["delta"] = round(delta, dec + 2)
            pct = (delta / abs(x) * 100.0) if x not in (0, 0.0) else None
            item["pct"] = round(pct, 1) if pct is not None else None
            tol = max(0.01, 0.02 * max(abs(x), abs(y)))
            changed = abs(delta) > tol
            change = "same"
            if changed:
                if direction == "higher_worse":
                    change = "worse" if delta > 0 else "better"
                elif direction == "lower_worse":
                    change = "worse" if delta < 0 else "better"
                else:
                    change = "changed"
            item["change"] = change
        measurements.append(item)

    ca = (a.get("config") or {}).get("relevant") or {}
    cb = (b.get("config") or {}).get("relevant") or {}
    params = []
    for k in sorted(set(ca) | set(cb)):
        if str(k).startswith(_LEARNED_PREFIXES):
            continue
        x, y = ca.get(k), cb.get(k)
        if x is None and y is not None:
            params.append({"key": k, "a": None, "b": round(float(y), 6), "change": "added"})
        elif y is None and x is not None:
            params.append({"key": k, "a": round(float(x), 6), "b": None, "change": "removed"})
        elif x is not None and y is not None and abs(float(x) - float(y)) > 1e-6:
            params.append(
                {"key": k, "a": round(float(x), 6), "b": round(float(y), 6), "change": "changed"}
            )

    def _checks(doc):
        out = {}
        for c in doc.get("checks") or []:
            key = (c.get("id"), c.get("title"))
            out[key] = c
        return out

    fa, fb = _checks(a), _checks(b)
    checks = []
    appeared, resolved = [], []
    for key in sorted(set(fa) | set(fb), key=lambda x: str(x)):
        x, y = fa.get(key), fb.get(key)
        sa = x.get("status") if x else None
        sb = y.get("status") if y else None
        if sa == sb:
            change = "same"
        elif sb in ("FAIL", "CAUTION") and (sa is None or sa in ("PASS", "UNKNOWN")):
            change = "appeared"
        elif sa in ("FAIL", "CAUTION") and (sb is None or sb in ("PASS", "UNKNOWN")):
            change = "resolved"
        elif _SEV.get(str(sb), 0) > _SEV.get(str(sa), 0):
            change = "worsened"
        else:
            change = "improved"
        row = {
            "id": key[0],
            "title": (y or x or {}).get("title"),
            "a": sa,
            "b": sb,
            "change": change,
            "summary_a": (x or {}).get("summary"),
            "summary_b": (y or {}).get("summary"),
        }
        checks.append(row)
        if change == "appeared":
            appeared.append(row)
        elif change == "resolved":
            resolved.append(row)

    ia, ib = a.get("identity") or {}, b.get("identity") or {}
    return {
        "a": {
            "id": a.get("id"),
            "name": (a.get("file") or {}).get("name"),
            "analysed_at": (a.get("file") or {}).get("analysed_at"),
            "verdict": (a.get("headline") or {}).get("verdict"),
            "headline": (a.get("headline") or {}).get("title"),
        },
        "b": {
            "id": b.get("id"),
            "name": (b.get("file") or {}).get("name"),
            "analysed_at": (b.get("file") or {}).get("analysed_at"),
            "verdict": (b.get("headline") or {}).get("verdict"),
            "headline": (b.get("headline") or {}).get("title"),
        },
        "identity": {
            "firmware_a": ia.get("firmware"),
            "firmware_b": ib.get("firmware"),
            "firmware_same": ia.get("firmware") == ib.get("firmware"),
            "frame_a": ia.get("frame"),
            "frame_b": ib.get("frame"),
            "frame_same": ia.get("frame") == ib.get("frame"),
            "vehicle_a": ia.get("vehicle"),
            "vehicle_b": ib.get("vehicle"),
            "vehicle_same": ia.get("vehicle") == ib.get("vehicle"),
        },
        "measurements": measurements,
        "parameters": params,
        "checks": checks,
        "summary": {
            "worse": sum(1 for m in measurements if m["change"] == "worse"),
            "better": sum(1 for m in measurements if m["change"] == "better"),
            "changed": sum(1 for m in measurements if m["change"] == "changed"),
            "appeared": len(appeared),
            "resolved": len(resolved),
            "params_changed": len(params),
        },
    }
