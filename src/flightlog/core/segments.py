from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import series
from . import thresholds as T
from .model import ParsedLog

EV_ARM = {"ARMED", "AUTO_ARMED"}
EV_DISARM = {"DISARMED"}


@dataclass
class Segments:
    armed_windows: list[dict] = field(default_factory=list)
    airborne: list[dict] = field(default_factory=list)
    ground_periods: list[dict] = field(default_factory=list)
    flights: list[dict] = field(default_factory=list)
    markers: list[dict] = field(default_factory=list)


def _merge_windows(wins: list[dict]) -> list[dict]:
    merged: list[dict] = []
    for w in wins:
        if merged and not merged[-1]["open_at_end"] and w["start_s"] - merged[-1]["end_s"] < 0.5:
            merged[-1]["end_s"] = w["end_s"]
            merged[-1]["open_at_end"] = w["open_at_end"]
        else:
            merged.append(dict(w))
    return merged


def _infer_windows(p: ParsedLog) -> list[dict]:
    mp = series.motor_pct(p)
    if mp is None:
        return []
    sec, pct = mp
    wins: list[dict] = []
    armed = False
    cur = 0.0
    hi_start = None
    lo_start = None
    for s, v in zip(sec, pct, strict=False):
        if not np.isfinite(v):
            continue
        if not armed:
            if v >= 10.0:
                hi_start = float(s) if hi_start is None else hi_start
                if s - hi_start >= 1.0:
                    armed = True
                    cur = hi_start
                    hi_start = None
                    lo_start = None
            else:
                hi_start = None
        else:
            if v < 5.0:
                lo_start = float(s) if lo_start is None else lo_start
                if s - lo_start >= 2.0:
                    armed = False
                    wins.append({"start_s": cur, "end_s": lo_start, "open_at_end": False})
                    lo_start = None
            else:
                lo_start = None
    if armed:
        wins.append({"start_s": cur, "end_s": float(p.span_s), "open_at_end": True})
    for w in wins:
        w["armed_source"] = "inferred"
    return wins


def armed_windows(p: ParsedLog) -> list[dict]:
    evs = sorted((e for e in p.events if e["kind"] == "ev"), key=lambda e: e["t"])
    wins: list[dict] = []
    cur = None
    for e in evs:
        if e["name"] in EV_ARM and cur is None:
            cur = float(e["t"])
        elif e["name"] in EV_DISARM and cur is not None:
            wins.append({"start_s": cur, "end_s": float(e["t"]), "open_at_end": False})
            cur = None
    if cur is not None:
        wins.append({"start_s": cur, "end_s": float(p.span_s), "open_at_end": True})
    merged = _merge_windows(wins)
    if merged:
        for w in merged:
            w["armed_source"] = "ev"
        return merged
    return _infer_windows(p)


def detect_liftoff(sec, agl) -> float | None:
    sec = np.asarray(sec, dtype=float)
    agl = np.asarray(agl, dtype=float)
    if sec.size == 0:
        return None
    idxs = np.flatnonzero(np.isfinite(agl) & (agl >= T.LIFTOFF_AGL_M))
    for i in idxs:
        j = int(np.searchsorted(sec, sec[i] + T.LIFTOFF_SUSTAIN_S, side="right"))
        j = min(j, sec.size - 1)
        if j > i and np.nanmean(agl[i : j + 1]) >= 1.0:
            return float(sec[i])
    return None


def detect_fall(sec, vs) -> tuple[float, float] | None:
    """(start, end) of a sustained down-positive vertical speed >= 3 m/s for >= 2 s."""
    sec = np.asarray(sec, dtype=float)
    vs = np.asarray(vs, dtype=float)
    if sec.size < 3:
        return None
    order = np.argsort(sec)
    sec, vs = sec[order], vs[order]
    v = series.smooth(vs, 5)
    above = np.isfinite(v) & (v >= T.FALL_VS_MS)
    n = sec.size
    i = 0
    while i < n:
        if not above[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and above[j + 1]:
            j += 1
        if sec[j] - sec[i] >= T.FALL_SUSTAIN_S:
            k = j + 1
            while k < n:
                if np.isfinite(v[k]) and v[k] < 1.0:
                    idx_end = int(np.searchsorted(sec, sec[k] + 1.0, side="left"))
                    idx_end = min(idx_end, n - 1)
                    seg = v[k : idx_end + 1]
                    if np.all(np.isfinite(seg) & (seg < 1.0)):
                        return float(sec[i]), float(sec[k])
                k += 1
            return float(sec[i]), float(sec[-1])
        i = j + 1
    return None


def _vibe_peak_between(p: ParsedLog, t0: float, t1: float):
    if not p.has("VIBE"):
        return None, None
    s = p.sec("VIBE")
    vz = p.col("VIBE", "VibeZ")
    if vz is None:
        return None, None
    m = (s >= t0) & (s <= t1) & np.isfinite(vz)
    if not m.any():
        return None, None
    idx = np.flatnonzero(m)[int(np.nanargmax(vz[m]))]
    return float(s[idx]), float(vz[idx])


def _fall_evidence(p: ParsedLog, fall: tuple[float, float], f_end: float, win_end: float, vs):
    """Distinguish a crash from a controlled fast descent (RTL/LAND descent at 3-6 m/s).

    Returns (is_crash, impact_t). Crash evidence: VIBE spike >= 25 m/s2, a clip-counter
    jump, hard vertical speed >= 8 m/s, or >= 45 deg tilt during the descent.
    """
    f0 = fall[0]
    ip_t, ip_v = _vibe_peak_between(p, f0 - 1.0, f_end + 3.0)
    if ip_v is not None and ip_v >= T.VIBE_IMPACT:
        return True, ip_t
    clip = p.col("VIBE", "Clip") if p.has("VIBE") else None
    imus = p.col("VIBE", "IMU") if p.has("VIBE") else None
    if clip is not None and imus is not None:
        cs = p.sec("VIBE")
        hi = min(f_end + 3.0, win_end + 0.01)
        for im in np.unique(imus[np.isfinite(imus)]):
            pre = (imus == im) & (cs < f0) & np.isfinite(clip)
            post = (imus == im) & (cs >= f0) & (cs <= hi) & np.isfinite(clip)
            if pre.any() and post.any() and float(clip[post][-1]) > float(clip[pre][-1]):
                return True, f_end
    if vs is not None:
        vsec, vval = vs
        vm = (vsec >= f0) & (vsec <= min(f_end + 2.0, win_end + 0.01)) & np.isfinite(vval)
        if vm.any() and float(np.nanmax(vval[vm])) >= T.FALL_CRASH_VS_MS:
            return True, f_end
    if p.has("ATT") and p.col("ATT", "Roll") is not None:
        asec = p.sec("ATT")
        roll = p.col("ATT", "Roll")
        pitch = p.col("ATT", "Pitch")
        am = (asec >= f0) & (asec <= win_end + 0.01) & np.isfinite(roll) & np.isfinite(pitch)
        if am.any() and float(np.nanmax(np.hypot(roll[am], pitch[am]))) >= T.FALL_TILT_DEG:
            return True, f_end
    return False, None


def segment(p: ParsedLog) -> Segments:
    seg = Segments()
    wins = armed_windows(p)
    seg.armed_windows = wins

    agl = series.best_agl(p)
    vs = series.vertical_speed(p)
    fall = detect_fall(*vs) if vs is not None else None
    vs_last = float(vs[0][-1]) if vs is not None and len(vs[0]) else None

    gs = series.ground_speed(p)

    att = None
    if p.has("ATT") and p.col("ATT", "Roll") is not None:
        att = (p.sec("ATT"), p.col("ATT", "Roll"), p.col("ATT", "Pitch"))

    crash_ts = sorted(
        [float(e["t"]) for e in p.events if e["kind"] == "msg" and "Crash: Disarming" in e["text"]]
        + [float(e["t"]) for e in p.events if e["kind"] == "err" and e["name"] == "CRASH_CHECK:1"]
    )

    def agl_at(t: float):
        if agl is None:
            return None
        s, a, _ = agl
        if s.size == 0:
            return None
        i = int(np.searchsorted(s, t))
        i = min(max(i, 0), s.size - 1)
        return float(a[i])

    def attitude_end(t0: float, t1: float):
        if att is None:
            return None, None
        s, r, pch = att
        m = (s >= t0) & (s <= t1 + 0.01)
        if not m.any():
            return None, None
        tt = s[m]
        last = tt >= tt[-1] - 5.0
        return float(np.nanmean(r[m][last])), float(np.nanmean(pch[m][last]))

    def sustained_speed(t0: float, t1: float) -> bool:
        if gs is None:
            return False
        s, v = gs
        m = (s >= t0) & (s <= t1) & np.isfinite(v) & (v > 2.5)
        if m.sum() < 5:
            return False
        return float(s[m][-1] - s[m][0]) >= 3.0

    flight_n = 0
    bench_n = 0
    for w in wins:
        s0, s1 = float(w["start_s"]), float(w["end_s"])
        liftoff = None
        if agl is not None:
            s, a, _ = agl
            m = (s >= s0) & (s <= s1 + 0.01)
            if m.any():
                liftoff = detect_liftoff(s[m], a[m])

        crashes_in = [t for t in crash_ts if s0 <= t <= s1 + 0.01]
        rr, rp = attitude_end(s0, s1)
        tipped = (rr is not None and abs(rr) >= T.FALL_TILT_DEG) or (
            rp is not None and abs(rp) >= T.FALL_TILT_DEG
        )

        fall_here = fall is not None and s0 <= fall[0] <= s1 + 0.01
        impact_t = None
        incomplete_fall = False
        if fall_here:
            f_end = fall[1]
            incomplete_fall = (
                bool(w["open_at_end"]) and vs_last is not None and f_end >= vs_last - 1.0
            )
            if not incomplete_fall:
                crash, impact_t = _fall_evidence(p, fall, f_end, s1, vs)
                if not crash:
                    impact_t = None

        is_flight = liftoff is not None or tipped or bool(crashes_in) or impact_t is not None
        if not is_flight:
            is_flight = sustained_speed(s0, s1)

        modes = [e["name"] for e in p.events if e["kind"] == "mode" and s0 <= e["t"] <= s1 + 0.01]
        mode = max(set(modes), key=modes.count) if modes else None

        if not is_flight:
            bench_n += 1
            seg.flights.append(
                {
                    "n": None,
                    "kind": "bench",
                    "label": f"Bench run {bench_n}",
                    "start_s": s0,
                    "end_s": s1,
                    "duration_s": s1 - s0,
                    "window": [s0, s1],
                    "outcome": "bench",
                    "mode": mode,
                }
            )
            seg.ground_periods.append({"start_s": s0, "end_s": s1, "kind": "bench"})
            continue

        flight_n += 1
        start = float(liftoff) if liftoff is not None else s0
        if impact_t is not None and not tipped:
            outcome = "fell"
            end = float(impact_t)
        elif tipped or crashes_in:
            outcome = "tip_over"
            end = float(crashes_in[0]) if crashes_in else s1
        elif w["open_at_end"] and (agl_at(s1) or 0.0) > T.GROUND_TAIL_M:
            outcome = "cut_off"
            end = s1
        else:
            outcome = "landed"
            end = s1

        if outcome == "tip_over":
            start = s0

        seg.airborne.append(
            {"start_s": start, "end_s": end, "flight": flight_n, "outcome": outcome}
        )
        if end < s1 - 0.5:
            kind = "rest-after-impact" if outcome == "fell" else "ground"
            seg.ground_periods.append({"start_s": end, "end_s": s1, "kind": kind})
        seg.flights.append(
            {
                "n": flight_n,
                "kind": "flight",
                "label": f"Flight {flight_n}",
                "start_s": start,
                "end_s": end,
                "duration_s": end - start,
                "window": [s0, s1],
                "outcome": outcome,
                "mode": mode,
            }
        )
        seg.markers.append({"t": start, "kind": "takeoff", "label": "Lift-off", "flight": flight_n})
        if fall_here and not incomplete_fall and impact_t is not None:
            seg.markers.append(
                {
                    "t": float(fall[0]),
                    "kind": "fall_start",
                    "label": "Fall starts",
                    "flight": flight_n,
                }
            )
            seg.markers.append(
                {"t": float(impact_t), "kind": "impact", "label": "Impact", "flight": flight_n}
            )
        if outcome == "tip_over" and crashes_in:
            seg.markers.append(
                {
                    "t": float(crashes_in[0]),
                    "kind": "crash_disarm",
                    "label": "Crash disarm",
                    "flight": flight_n,
                }
            )
        if not w["open_at_end"]:
            seg.markers.append({"t": s1, "kind": "disarm", "label": "Disarmed", "flight": flight_n})

    return seg
