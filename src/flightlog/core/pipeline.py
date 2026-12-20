from __future__ import annotations

import datetime as _dt
import math
from dataclasses import asdict

import numpy as np

from .. import __version__
from . import downsample, metrics, narrative, parse, quality, segments, track, verdict
from .checks import run_checks


def _round(v):
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


def analyse_file(path: str, progress=None) -> dict:
    p = parse.parse_log(path, progress=progress)
    return analyse_parsed(p, progress=progress)


def analyse_parsed(p, progress=None) -> dict:
    if progress:
        progress("segments", 0.0)
    seg = segments.segment(p)
    if progress:
        progress("metrics", 0.0)
    mres = metrics.compute_metrics(p, seg)
    if progress:
        progress("checks", 0.1)
    findings = run_checks(p, seg, mres["metrics"])
    if progress:
        progress("report", 0.1)
    series = downsample.build_series(p, seg)
    score = verdict.scorecard(findings)
    fixes = verdict.make_fixes(findings)

    flights_w = [(f["start_s"], f["end_s"], f["n"]) for f in seg.flights if f["kind"] == "flight"]
    events = []
    for e in p.events:
        fl = next((n for a, z, n in flights_w if a <= e["t"] <= z), None)
        events.append(
            {
                "t": round(float(e["t"]), 3),
                "kind": e["kind"],
                "code": e["code"],
                "name": e["name"],
                "text": e["text"],
                "severity": e["severity"],
                "flight": fl,
            }
        )

    agl = None
    try:
        from . import series as _series

        agl = _series.best_agl(p)
    except Exception:  # noqa: BLE001
        agl = None

    fv = []
    for f in seg.flights:
        d = {
            "n": f.get("n"),
            "kind": f["kind"],
            "label": f.get("label", ""),
            "start_s": round(float(f["start_s"]), 2),
            "end_s": round(float(f["end_s"]), 2),
            "duration_s": round(float(f["duration_s"]), 2),
            "outcome": f["outcome"],
            "mode": f.get("mode"),
            "window": [round(float(x), 2) for x in f["window"]],
        }
        if agl is not None and f["kind"] == "flight":
            m = (agl[0] >= f["start_s"]) & (agl[0] <= f["end_s"])
            d["peak_agl_m"] = round(float(np.nanmax(agl[1][m])), 1) if m.any() else None
        fv.append(d)

    hl = verdict.headline(findings, score, fv, mres["metrics"])
    mres["metrics"]["spectrum"] = p.spectra or None

    checks_list = [asdict(f) for f in findings]
    track_doc = track.track_from_parsed(p)
    mission_doc = track.mission_from_parsed(p)
    track.annotate_mission(track_doc, mission_doc)

    params_clean = {
        k: float(v) for k, v in p.params.items() if isinstance(v, (int, float)) and math.isfinite(v)
    }
    analysis = {
        "schema": 1,
        "engine": __version__,
        "id": p.sha256[:16],
        "file": {
            "name": p.name,
            "size": p.size,
            "sha256": p.sha256,
            "analysed_at": _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source_path": p.path,
        },
        "identity": {
            **p.identity,
            "utc_start": p.utc_start,
            "utc_end": p.utc_end,
            "utc_source": p.utc_source,
            "span_s": round(p.span_s, 3),
            "records": p.records,
            "record_counts": dict(sorted(p.counts.items())),
            "boot_banners": p.boot_banners,
            "timer_resets": p.timer_resets,
        },
        "config": {"relevant": dict(sorted(params_clean.items()))},
        "segments": {
            "armed_windows": seg.armed_windows,
            "airborne": seg.airborne,
            "ground_periods": seg.ground_periods,
        },
        "flights": fv,
        "metrics": mres["metrics"],
        "markers": mres["markers"],
        "series": series,
        "track": track_doc,
        "mission": mission_doc,
        "events": events,
        "checks": checks_list,
        "scorecard": score,
        "fixes": fixes,
        "headline": hl,
        "warnings": mres["warnings"],
    }
    analysis["narrative"] = {"what_happened": narrative.what_happened(analysis)}
    analysis["data_quality"] = quality.build_quality(p, checks_list, mres["warnings"])
    if progress:
        progress("report", 1.0)
    return analysis
