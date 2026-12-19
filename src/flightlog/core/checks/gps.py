from __future__ import annotations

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


CHECKS = [
    fix_quality,
    loss,
    glitch,
    position_consistency,
    ekf_innovations,
    primary_changes,
    jamming_signature,
    second_receiver,
]
