"""Log quality metrics and per-check coverage ("what this log can and cannot prove")."""

from __future__ import annotations

import numpy as np

from .model import ParsedLog

KEY_STREAMS = [
    ("ATT", "Attitude"),
    ("BARO", "Barometer"),
    ("BAT", "Battery"),
    ("GPS", "GPS"),
    ("MAG", "Magnetometer"),
    ("POWR", "Board power"),
    ("RCIN", "RC input"),
    ("RCOU", "Motor outputs"),
    ("VIBE", "Vibration"),
    ("IMU", "IMU"),
    ("ESC", "ESC telemetry"),
    ("CMD", "Mission commands"),
    ("RFND", "Rangefinder"),
]

_GAP_STREAMS = ("ATT", "BARO", "BAT", "GPS", "IMU", "MAG", "POWR", "RCOU", "VIBE")


def _stream_gaps(p: ParsedLog) -> list[dict]:
    out = []
    for msg in _GAP_STREAMS:
        if not p.has(msg):
            continue
        sec = p.col(msg, "sec")
        if sec is None:
            continue
        s = np.asarray(sec, dtype=float)
        s = s[np.isfinite(s)]
        if s.size < 10:
            continue
        s = np.unique(np.sort(s))
        diffs = np.diff(s)
        if diffs.size == 0:
            continue
        med = float(np.median(diffs))
        if med <= 0:
            continue
        thr = max(med * 8.0, 1.0)
        bad = np.flatnonzero(diffs > thr)
        if bad.size == 0:
            continue
        k = int(np.argmax(diffs))
        out.append(
            {
                "message": msg,
                "normal_s": round(med, 3),
                "gaps": int(bad.size),
                "max_gap_s": round(float(diffs[k]), 1),
                "at_t": round(float(s[k]), 1),
            }
        )
    return out


def _frozen_streams(p: ParsedLog) -> list[str]:
    out = []
    checks = [
        ("GPS", ("Lat", "Lng"), "GPS position", 50, 7),
        ("VIBE", ("VibeZ",), "Vibration Z", 50, 6),
        ("BAT", ("Volt",), "Battery voltage", 50, 4),
        ("BARO", ("AltAMSL",), "Barometer altitude", 50, 4),
    ]
    for msg, fields, label, min_n, nd in checks:
        if not p.has(msg):
            continue
        cols = [p.col(msg, f) for f in fields]
        if any(c is None for c in cols):
            continue
        n = min(len(c) for c in cols)
        if n < min_n:
            continue
        vals = np.vstack([np.asarray(c[:n], dtype=float) for c in cols])
        ok = np.isfinite(vals).all(axis=0)
        if ok.sum() < min_n:
            continue
        v = np.round(vals[:, ok], nd)
        if all(np.nanmax(row) == np.nanmin(row) for row in v):
            out.append(f"{label} constant at {np.nanmax(v[:, 0]):g} across {int(ok.sum())} samples")
    return out


def build_quality(p: ParsedLog, findings: list[dict], warnings: list[str]) -> dict:
    streams = []
    missing = []
    for msg, label in KEY_STREAMS:
        n = int(p.counts.get(msg, 0))
        streams.append({"key": msg, "label": label, "count": n})
        if n == 0:
            missing.append(label)
    gaps = _stream_gaps(p)
    frozen = _frozen_streams(p)
    by_status = {"PASS": 0, "CAUTION": 0, "FAIL": 0, "UNKNOWN": 0}
    unknown = []
    for f in findings:
        st = str(f.get("status") or "UNKNOWN")
        by_status[st] = by_status.get(st, 0) + 1
        if st == "UNKNOWN":
            ev = f.get("evidence") or []
            reason = " ".join(str(x) for x in ev[:2]).strip() or "required data not logged"
            if len(reason) > 200:
                reason = reason[:197] + "…"
            unknown.append({"id": f.get("id"), "title": f.get("title"), "reason": reason})
    spectrum = p.spectra or {}
    return {
        "streams": streams,
        "missing": missing,
        "gaps": gaps,
        "frozen": frozen,
        "checks": {
            "total": len(findings),
            **by_status,
            "unknown_items": unknown,
        },
        "spectrum": {
            "available": bool(spectrum.get("blocks")),
            "blocks": int(spectrum.get("blocks") or 0),
            "sample_rate_hz": spectrum.get("sample_rate_hz"),
        },
        "warnings_in_log": list(warnings),
        "records": int(p.records),
        "span_s": round(float(p.span_s), 2),
        "streams_present": sum(1 for s in streams if s["count"] > 0),
        "streams_checked": len(streams),
    }
