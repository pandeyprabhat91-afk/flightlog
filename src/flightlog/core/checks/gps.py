from __future__ import annotations

import numpy as np

from .. import series
from .. import thresholds as T
from . import Context, F

G = "navigation"


def _recs(ctx: Context) -> list[dict]:
    return ctx.m.get("gps", {}).get("receivers", [])


def _glitch_events(ctx: Context) -> list[float]:
    return [e["t"] for e in ctx.p.events if e["kind"] == "msg" and "GPS Glitch" in e["text"]]


def fix_quality(ctx: Context):
    recs = _recs(ctx)
    if not recs:
        return F(
            "gps.fix_quality", G, "GPS fix quality", "UNKNOWN", "GPS not logged", ["GPS missing"]
        )
    r = recs[0]
    ev = [
        f"fix {r['fix_pct']:.1f}% of {r['samples']} samples",
        f"satellites {r['sats_min']}..{r['sats_max']}",
        f"HDOP {r['hdop_min']:.2f}..{r['hdop_max']:.2f}"
        if r.get("hdop_min") is not None
        else "HDOP n/a",
    ]
    if r.get("hacc_max") is not None:
        ev.append(f"HAcc max {r['hacc_max']:.2f} m, VAcc max {r['vacc_max']:.2f} m")
    bad = (
        r["fix_pct"] < T.GPS_FIX_FAIL_PCT
        or (r.get("sats_min") is not None and r["sats_min"] < T.GPS_SATS_MIN)
        or (r.get("hdop_max") is not None and r["hdop_max"] > T.GPS_HDOP_MAX)
    )
    warn = (
        r["fix_pct"] < T.GPS_FIX_GOOD_PCT
        or (r.get("sats_min") is not None and r["sats_min"] < T.GPS_SATS_WARN)
        or (r.get("hacc_max") is not None and r["hacc_max"] > T.GPS_HACC_MAX_M)
    )
    if bad:
        return F(
            "gps.fix_quality",
            G,
            "GPS fix quality",
            "FAIL",
            f"Fix degraded: {r['fix_pct']:.1f}% valid, min satellites {r['sats_min']}",
            ev,
        )
    if warn:
        return F(
            "gps.fix_quality",
            G,
            "GPS fix quality",
            "CAUTION",
            f"Minor fix dips: {r['fix_pct']:.1f}% valid, sats {r['sats_min']}..{r['sats_max']}",
            ev,
        )
    return F(
        "gps.fix_quality",
        G,
        "GPS fix quality",
        "PASS",
        f"Clean fix: {r['fix_pct']:.0f}% valid, satellites {r['sats_min']}..{r['sats_max']}, "
        f"HDOP {r['hdop_min']:.2f}..{r['hdop_max']:.2f}",
        ev,
    )


def loss(ctx: Context):
    recs = _recs(ctx)
    if not recs:
        return F(
            "gps.loss", G, "GPS fix lost in flight", "UNKNOWN", "GPS not logged", ["GPS missing"]
        )
    r = recs[0]
    runs = r.get("lost_fix_runs") or []
    if not runs:
        return F(
            "gps.loss",
            G,
            "GPS fix lost in flight",
            "PASS",
            "Fix was never lost",
            ["no lost-fix intervals"],
        )
    ev = [f"{x['dur']:.1f} s lost fix at t={x['t0']:.1f}-{x['t1']:.1f} s" for x in runs[:5]]
    ev.append(f"total {r['lost_fix_s']:.1f} s")
    return F(
        "gps.loss",
        G,
        "GPS fix lost in flight",
        "FAIL",
        f"GPS fix lost for {r['lost_fix_s']:.1f} s ({len(runs)} interval(s))",
        ev,
    )


def glitch(ctx: Context):
    gl = _glitch_events(ctx)
    flying = [t for t in gl if ctx.in_flight(t)]
    ev = [f"{len(gl)} GPS glitch message(s)"]
    if gl:
        ev.append(
            "times: " + ", ".join(f"{t:.1f}" for t in gl[:6]) + (" ..." if len(gl) > 6 else "")
        )
    if flying:
        return F(
            "gps.glitch",
            G,
            "GPS glitch events",
            "FAIL",
            f"{len(flying)} GPS glitch message(s) during flight",
            ev,
        )
    if gl:
        return F(
            "gps.glitch",
            G,
            "GPS glitch events",
            "CAUTION",
            "GPS glitch messages occurred outside flight (post-impact)",
            ev,
        )
    return F("gps.glitch", G, "GPS glitch events", "PASS", "No GPS glitch messages", ev)


def position_consistency(ctx: Context):
    recs = _recs(ctx)
    if not recs:
        return F(
            "gps.position_consistency",
            G,
            "GPS position consistency",
            "UNKNOWN",
            "GPS not logged",
            ["GPS missing"],
        )
    if not ctx.p.has("POS"):
        return F(
            "gps.position_consistency",
            G,
            "GPS position consistency",
            "UNKNOWN",
            "EKF position (POS) not logged — cannot compare",
            ["POS missing"],
        )
    bad = []
    ev = []
    for r in recs:
        for j in r.get("jumps") or []:
            bad.append((r["i"], j))
            ev.append(
                f"GPS{r['i']} jumped up to {j['max_gap_m']:.0f} m from EKF at "
                f"t={j['t0']:.1f}-{j['t1']:.1f} s ({j['dur']:.1f} s)"
            )
    if not bad:
        return F(
            "gps.position_consistency",
            G,
            "GPS position consistency",
            "PASS",
            "No receiver position jump above 100 m against the EKF solution",
            ["max divergence below 100 m for all valid fixes"],
        )
    worst = max(j["max_gap_m"] for _, j in bad)
    st = "FAIL" if worst > T.GPS_JUMP_FAIL_M else "CAUTION"
    return F(
        "gps.position_consistency",
        G,
        "GPS position consistency",
        st,
        f"Receiver position jump up to {worst:.0f} m from the EKF solution",
        ev[:6],
    )


def ekf_innovations(ctx: Context):
    inn = ctx.m.get("gps", {}).get("innovation")
    if not inn:
        return F(
            "gps.ekf_innovations",
            G,
            "EKF innovation ratios",
            "UNKNOWN",
            "XKF4 innovation test ratios not logged",
            ["XKF4 missing"],
        )
    vals = {k: inn.get(k) for k in ("sv", "sp", "sh") if inn.get(k) is not None}
    ev = [f"{k.upper()} max {v:.2f} (gate 1.0)" for k, v in vals.items()]
    if inn.get("sm") is not None:
        ev.append(f"SM (mag) max {inn['sm']:.2f}")
    if inn.get("outliers"):
        ev.append(f"{inn['outliers']} sample(s) above 10x gate (outage artefact, excluded)")
    if not vals:
        return F(
            "gps.ekf_innovations",
            G,
            "EKF innovation ratios",
            "UNKNOWN",
            "No innovation values available",
            ev,
        )
    mx = max(vals.values())
    if mx > T.EKF_RATIO_FAIL:
        return F(
            "gps.ekf_innovations",
            G,
            "EKF innovation ratios",
            "FAIL",
            f"EKF innovation test ratios exceeded 2.0 (max {mx:.2f}) — GPS rejected",
            ev,
        )
    if mx > T.EKF_RATIO_WARN:
        return F(
            "gps.ekf_innovations",
            G,
            "EKF innovation ratios",
            "CAUTION",
            f"Innovation test ratio above 1.0 (max {mx:.2f})",
            ev,
        )
    return F(
        "gps.ekf_innovations",
        G,
        "EKF innovation ratios",
        "PASS",
        "All GPS innovation test ratios within the 1.0 gate",
        ev,
    )


def primary_changes(ctx: Context):
    n = ctx.m.get("gps", {}).get("primary_changes", 0)
    if n > 0:
        return F(
            "gps.primary_changes",
            G,
            "GPS primary changes",
            "CAUTION",
            f"Primary GPS changed {n} times",
            [f"EV GPS_PRIMARY_CHANGED: {n}"],
        )
    return F(
        "gps.primary_changes",
        G,
        "GPS primary changes",
        "PASS",
        "No primary GPS change",
        ["GPS_PRIMARY_CHANGED events: 0"],
    )


def jamming_signature(ctx: Context):
    recs = _recs(ctx)
    if not recs:
        return F(
            "gps.jamming_signature",
            G,
            "GPS interference signature",
            "UNKNOWN",
            "GPS not logged",
            ["GPS missing"],
        )
    loss = ctx.get("gps.loss")
    gl = _glitch_events(ctx)
    flying = [t for t in gl if ctx.in_flight(t)]
    jumps = [j for r in recs for j in (r.get("jumps") or []) if j["max_gap_m"] > T.GPS_JUMP_FAIL_M]
    ev = []
    if loss is not None and loss.status == "FAIL":
        ev.append(loss.summary)
    if flying:
        ev.append(f"{len(flying)} GPS glitch messages in flight")
    if jumps:
        ev.append(f"{len(jumps)} position jump(s) > 1 km")
    if ev:
        return F(
            "gps.jamming_signature",
            G,
            "GPS interference signature",
            "FAIL",
            "GPS interference signature present: " + "; ".join(ev[:2]),
            ev,
        )
    return F(
        "gps.jamming_signature",
        G,
        "GPS interference signature",
        "PASS",
        "No GPS interference signature (no lost fix, no in-flight glitch, no position jump)",
        ["lost-fix runs: 0", "in-flight glitch msgs: 0", "position jumps > 1 km: 0"],
    )


def second_receiver(ctx: Context):
    recs = _recs(ctx)
    if len(recs) < 2:
        return F(
            "gps.second_receiver",
            G,
            "Second GPS receiver",
            "PASS",
            "Single receiver only; no GPS2 present",
            ["GPS instances: 1"],
        )
    r = recs[1]
    ev = [
        f"GPS2: {r['samples']} samples, satellites {r['sats_min']}..{r['sats_max']}, "
        f"HDOP {r['hdop_min']:.2f}..{r['hdop_max']:.2f}",
        f"valid GPS week: {r.get('gw_valid')}",
    ]
    jumps = r.get("jumps") or []
    implausible = (r.get("sats_min") is not None and r["sats_min"] >= T.GPS2_IMPLAUSIBLE_SATS) or (
        r.get("hdop_max") is not None and r["hdop_max"] <= T.GPS2_IMPLAUSIBLE_HDOP
    )
    if jumps:
        worst = max(j["max_gap_m"] for j in jumps)
        ev.append(
            f"diverges from EKF: first t={jumps[0]['t0']:.1f} s, max {worst:.0f} m, "
            f"end gap {jumps[-1]['max_gap_m']:.0f} m"
        )
        return F(
            "gps.second_receiver",
            G,
            "Second GPS receiver",
            "FAIL",
            f"GPS2 is untrustworthy: claims {r['sats_min']}..{r['sats_max']} satellites at "
            f"HDOP {r['hdop_max']:.2f} and diverges up to {worst:.0f} m from the EKF",
            ev,
        )
    if implausible:
        return F(
            "gps.second_receiver",
            G,
            "Second GPS receiver",
            "CAUTION",
            "GPS2 reports implausible satellite/HDOP values",
            ev,
        )
    return F(
        "gps.second_receiver",
        G,
        "Second GPS receiver",
        "PASS",
        "GPS2 present and consistent with the EKF solution",
        ev,
    )


def _mag_groups(ctx: Context):
    p = ctx.p
    if not p.has("MAG"):
        return None
    sec = p.sec("MAG")
    inst = p.col("MAG", "I")
    mx, my, mz = p.col("MAG", "MagX"), p.col("MAG", "MagY"), p.col("MAG", "MagZ")
    if any(a is None for a in (sec, inst, mx, my, mz)):
        return None
    inst = np.nan_to_num(inst, nan=0.0).astype(int)
    vec = np.sqrt(np.nan_to_num(mx) ** 2 + np.nan_to_num(my) ** 2 + np.nan_to_num(mz) ** 2)
    valid = np.isfinite(sec) & np.isfinite(mx) & np.isfinite(my) & np.isfinite(mz) & (vec > 1.0)
    health = p.col("MAG", "Health")
    ox, oy, oz = p.col("MAG", "OfsX"), p.col("MAG", "OfsY"), p.col("MAG", "OfsZ")
    out = []
    for i in sorted({int(v) for v in inst}):
        m = valid & (inst == i)
        if not m.any():
            continue
        s = np.asarray(sec[m], dtype=float)
        v = vec[m]
        o = np.argsort(s)
        s, v = s[o], v[o]
        p1, p50, p99 = (float(x) for x in np.nanpercentile(v, [1, 50, 99]))
        hbad = 0
        if health is not None:
            hv = health[m]
            hbad = int(np.sum(np.isfinite(hv) & (hv < 1)))
        ofs = 0.0
        if ox is not None and oy is not None and oz is not None:
            ovec = np.sqrt(
                np.nan_to_num(ox[m]) ** 2 + np.nan_to_num(oy[m]) ** 2 + np.nan_to_num(oz[m]) ** 2
            )
            ofs = float(np.nanmax(ovec)) if np.isfinite(ovec).any() else 0.0
        out.append(
            {
                "i": i,
                "sec": s,
                "vec": v,
                "p1": p1,
                "p50": p50,
                "p99": p99,
                "hbad": hbad,
                "ofs": ofs,
                "n": int(m.sum()),
            }
        )
    return out


def compass(ctx: Context):
    groups = _mag_groups(ctx)
    if not groups:
        return F(
            "gps.compass",
            G,
            "Compass / magnetometer",
            "UNKNOWN",
            "No magnetometer data in this log",
            ["MAG records missing"],
        )
    worst = "PASS"
    notes = []
    ev = []
    for g in groups:
        spread = (g["p99"] - g["p1"]) / g["p1"] * 100.0 if g["p1"] > 0 else 0.0
        reasons = []
        if g["hbad"] > 0:
            reasons.append(f"{g['hbad']} unhealthy samples")
        if g["p1"] < T.MAG_FIELD_LOW:
            reasons.append(f"field p1 {g['p1']:.0f} mG below {T.MAG_FIELD_LOW:.0f}")
        if (
            g["p99"] > T.MAG_FIELD_FAIL
            or spread >= T.MAG_SPREAD_FAIL
            or g["ofs"] > T.MAG_OFFSET_FAIL
        ):
            st = "FAIL"
        elif (
            g["p99"] > T.MAG_FIELD_HIGH
            or spread >= T.MAG_SPREAD_WARN
            or g["ofs"] > T.MAG_OFFSET_WARN
            or g["hbad"] > 0
            or g["p1"] < T.MAG_FIELD_LOW
        ):
            st = "CAUTION"
        else:
            st = "PASS"
        if st == "FAIL" or (st == "CAUTION" and worst == "PASS"):
            worst = st
        ev.append(
            f"MAG {g['i']}: {g['n']} samples, field p1–p99 {g['p1']:.0f}–{g['p99']:.0f} mG "
            f"(median {g['p50']:.0f}), change {spread:.0f}%, unhealthy {g['hbad']}, "
            f"max offset {g['ofs']:.0f} mG"
        )
        if reasons or spread >= T.MAG_SPREAD_WARN:
            notes.append(
                f"MAG {g['i']} change {spread:.0f}%"
                + (f" ({'; '.join(reasons)})" if reasons else "")
            )
    ev.append(
        f"thresholds: field {T.MAG_FIELD_LOW:.0f}–{T.MAG_FIELD_HIGH:.0f} mG "
        f"(fail >{T.MAG_FIELD_FAIL:.0f}), change {T.MAG_SPREAD_WARN:.0f}/"
        f"{T.MAG_SPREAD_FAIL:.0f}%, offsets {T.MAG_OFFSET_WARN:.0f}/{T.MAG_OFFSET_FAIL:.0f} mG"
    )
    if worst == "FAIL":
        if not ctx.flights:
            ev.append("bench/ground-only log: compass variation downgraded from FAIL to CAUTION")
            return F(
                "gps.compass",
                G,
                "Compass / magnetometer",
                "CAUTION",
                "Ground/bench only — compass field varies: " + "; ".join(notes[:2]),
                ev,
            )
        return F(
            "gps.compass",
            G,
            "Compass / magnetometer",
            "FAIL",
            "Compass field is unhealthy or varies too much: " + "; ".join(notes[:2]),
            ev,
        )
    if worst == "CAUTION":
        return F(
            "gps.compass",
            G,
            "Compass / magnetometer",
            "CAUTION",
            "Compass needs attention: " + "; ".join(notes[:2]),
            ev,
        )
    return F(
        "gps.compass",
        G,
        "Compass / magnetometer",
        "PASS",
        "Compass field is steady and healthy on all magnetometers",
        ev,
    )


def compass_throttle(ctx: Context):
    groups = _mag_groups(ctx)
    if not groups:
        return F(
            "gps.compass_interference",
            G,
            "Compass interference",
            "UNKNOWN",
            "No magnetometer data in this log",
            ["MAG records missing"],
        )
    p = ctx.p
    if not p.has("CTUN") or p.col("CTUN", "ThO") is None:
        return F(
            "gps.compass_interference",
            G,
            "Compass interference",
            "UNKNOWN",
            "No throttle data to correlate with the compass",
            ["CTUN.ThO missing"],
        )
    csec = p.sec("CTUN")
    thr = p.col("CTUN", "ThO") * 100.0
    ev = []
    worst = 0.0
    worst_i = None
    for g in groups:
        t = series.interp(g["sec"], csec, thr)
        finite = np.isfinite(t)
        low = finite & (t < 20.0)
        high = finite & (t > 70.0)
        if low.sum() < 10 or high.sum() < 10:
            continue
        lo = float(np.nanmedian(g["vec"][low]))
        hi = float(np.nanmedian(g["vec"][high]))
        if lo <= 0:
            continue
        chg = (hi - lo) / lo * 100.0
        ev.append(f"MAG {g['i']}: {lo:.0f} mG at <20% throttle → {hi:.0f} mG at >70% ({chg:+.0f}%)")
        if abs(chg) > worst:
            worst, worst_i = abs(chg), g["i"]
    if worst_i is None:
        return F(
            "gps.compass_interference",
            G,
            "Compass interference",
            "UNKNOWN",
            "Not enough low- and high-throttle compass samples",
            ["needs magnetometer samples below 20% and above 70% throttle"],
        )
    ev.append(
        f"thresholds: change from low to high throttle ≥{T.MAG_THROTTLE_WARN:.0f}% caution, "
        f"≥{T.MAG_THROTTLE_FAIL:.0f}% fail"
    )
    if worst >= T.MAG_THROTTLE_FAIL:
        return F(
            "gps.compass_interference",
            G,
            "Compass interference",
            "FAIL",
            f"Compass field follows throttle strongly on MAG {worst_i} ({worst:.0f}% change)",
            ev,
        )
    if worst >= T.MAG_THROTTLE_WARN:
        return F(
            "gps.compass_interference",
            G,
            "Compass interference",
            "CAUTION",
            f"Compass field shifts with throttle on MAG {worst_i} ({worst:.0f}% change)",
            ev,
        )
    return F(
        "gps.compass_interference",
        G,
        "Compass interference",
        "PASS",
        "Compass field does not follow throttle",
        ev,
    )


def altitude_sources(ctx: Context):
    p = ctx.p
    try:
        b = series.baro_amsl(p)
        g = series.gps_amsl(p)
    except Exception:  # noqa: BLE001
        b = g = None
    if b is None or g is None:
        return F(
            "gps.altitude_sources",
            G,
            "Baro vs GPS altitude",
            "UNKNOWN",
            "Need both barometer and GPS altitude",
            ["BARO/GPS altitude missing"],
        )
    bs, ba = b
    gs, ga = g
    if len(bs) < 20 or len(gs) < 20:
        return F(
            "gps.altitude_sources",
            G,
            "Baro vs GPS altitude",
            "UNKNOWN",
            "Not enough altitude samples",
            ["BARO/GPS altitude too sparse"],
        )
    lo, hi = max(float(gs[0]), float(bs[0])), min(float(gs[-1]), float(bs[-1]))
    m = np.isfinite(bs) & (bs >= lo) & (bs <= hi)
    if m.sum() < 20:
        return F(
            "gps.altitude_sources",
            G,
            "Baro vs GPS altitude",
            "UNKNOWN",
            "Barometer and GPS do not overlap",
            ["no overlapping time window"],
        )
    gv = series.interp(bs[m], gs, ga)
    diff = gv - ba[m]
    diff = diff[np.isfinite(diff)]
    if diff.size < 20:
        return F(
            "gps.altitude_sources",
            G,
            "Baro vs GPS altitude",
            "UNKNOWN",
            "No finite altitude difference",
            ["altitude values invalid"],
        )
    med = float(np.nanmedian(diff))
    dev = np.abs(diff - med)
    p95 = float(np.nanpercentile(dev, 95))
    mx = float(np.nanmax(dev))
    ev = [
        f"GPS AMSL minus baro AMSL: median {med:+.1f} m, p95 deviation {p95:.1f} m, max {mx:.1f} m",
        f"{diff.size} overlapping samples",
        "thresholds: p95 >100 m caution, >400 m fail",
    ]
    if p95 > 400.0:
        return F(
            "gps.altitude_sources",
            G,
            "Baro vs GPS altitude",
            "FAIL",
            f"Barometer and GPS altitude diverge by {p95:.0f} m (p95)",
            ev,
        )
    if p95 > 100.0:
        return F(
            "gps.altitude_sources",
            G,
            "Baro vs GPS altitude",
            "CAUTION",
            f"Baro and GPS altitude diverge by {p95:.0f} m (p95)",
            ev,
        )
    return F(
        "gps.altitude_sources",
        G,
        "Baro vs GPS altitude",
        "PASS",
        f"Baro and GPS altitude agree within {p95:.0f} m (p95 after removing {med:+.0f} m offset)",
        ev,
    )


CHECKS = [
    fix_quality,
    loss,
    glitch,
    position_consistency,
    ekf_innovations,
    primary_changes,
    jamming_signature,
    second_receiver,
    compass,
    compass_throttle,
    altitude_sources,
]
