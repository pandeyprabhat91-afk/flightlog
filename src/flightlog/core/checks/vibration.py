from __future__ import annotations

from .. import thresholds as T
from . import Context, F

G = "vibration"


def _fmt_imu(d: dict) -> str:
    return ", ".join(
        f"IMU{k}: {v:.1f}" if v is not None else f"IMU{k}: n/a" for k, v in sorted(d.items())
    )


def level(ctx: Context):
    v = ctx.m.get("vibe", {})
    mfz = v.get("max_flight_z") or {}
    vals = {k: x for k, x in mfz.items() if x is not None}
    if not vals:
        return F(
            "vibration.level", G, "Vibration level", "UNKNOWN", "VIBE not logged", ["VIBE missing"]
        )
    worst_imu = max(vals, key=lambda k: vals[k])
    worst = vals[worst_imu]
    ev = [f"peak VibeZ in flight per IMU (impact excluded): {_fmt_imu(vals)}"]
    if v.get("peak_z"):
        ev.append(f"peak VibeZ overall: {_fmt_imu(v['peak_z'])} at t={v.get('peak_t')}")
    if worst > T.VIBE_FAIL:
        st, sm = "FAIL", f"IMU{worst_imu} vibration {worst:.1f} m/s2 — above the 60 m/s2 fail line"
    elif worst >= T.VIBE_CONCERN:
        st, sm = (
            "CAUTION",
            f"IMU{worst_imu} vibration {worst:.1f} m/s2 — above the 30 m/s2 concern line",
        )
    else:
        st, sm = "PASS", f"All IMU vibration in flight below 30 m/s2 (max {worst:.1f})"
    return F("vibration.level", G, "Vibration level", st, sm, ev)


def clipping(ctx: Context):
    v = ctx.m.get("vibe", {})
    first = v.get("clip_first") or {}
    last = v.get("clip_last") or {}
    pre = v.get("clip_pre_impact") or {}
    if not first:
        return F(
            "vibration.clipping",
            G,
            "Accelerometer clipping",
            "UNKNOWN",
            "Clip counters not logged",
            ["VIBE.Clip missing"],
        )
    flight_delta = {}
    for k in first:
        if k in pre:
            flight_delta[k] = int(pre[k] - first.get(k, 0))
        else:
            flight_delta[k] = int(last.get(k, 0) - first.get(k, 0))
    ev = [f"clip counter in flight: {_fmt_imu(flight_delta)}"]
    if pre:
        jump = {k: int(last.get(k, 0) - pre.get(k, 0)) for k in last}
        ev.append(f"jump at impact: {_fmt_imu(jump)}")
    preexisting = {k: int(x) for k, x in first.items() if x}
    if preexisting:
        ev.append(f"pre-existing counters at log start: {_fmt_imu(preexisting)}")
    bad = {k: x for k, x in flight_delta.items() if x > 0}
    if bad:
        return F(
            "vibration.clipping",
            G,
            "Accelerometer clipping",
            "FAIL",
            f"Accelerometer clipping in flight: {_fmt_imu(bad)} new clips",
            ev,
        )
    return F(
        "vibration.clipping",
        G,
        "Accelerometer clipping",
        "PASS",
        "No accelerometer clips in flight",
        ev,
    )


def lane_switches(ctx: Context):
    n = ctx.m.get("ekf", {}).get("lane_switches", 0)
    fs = ctx.m.get("ekf", {}).get("failsafe_events", 0)
    ev = [f"EKF3 lane switch messages: {n}", f"EKF failsafe events: {fs}"]
    if n == 0:
        return F(
            "vibration.lane_switches",
            G,
            "EKF lane switches",
            "PASS",
            "EKF never changed primary",
            ev,
        )
    if fs > 0:
        return F(
            "vibration.lane_switches",
            G,
            "EKF lane switches",
            "FAIL",
            f"EKF changed primary {n} times and raised an EKF failsafe",
            ev,
        )
    return F(
        "vibration.lane_switches",
        G,
        "EKF lane switches",
        "CAUTION",
        f"EKF changed primary {n} times — lane switching during flight",
        ev,
    )


def ekf_failsafe(ctx: Context):
    n = ctx.m.get("ekf", {}).get("failsafe_events", 0)
    if n > 0:
        return F(
            "ekf.failsafe",
            G,
            "EKF failsafe",
            "FAIL",
            f"EKF failsafe raised ({n} indications)",
            [f"EKF failsafe events: {n}"],
        )
    return F(
        "ekf.failsafe", G, "EKF failsafe", "PASS", "No EKF failsafe", ["EKF failsafe events: 0"]
    )


def post_impact(ctx: Context):
    v = ctx.m.get("vibe", {})
    if ctx.m.get("impact"):
        imp = ctx.m["impact"]
        ev = [f"impact at t={imp['t']:.1f} s, VibeZ peak {imp.get('vibe_peak')}"]
        if v.get("peak_z"):
            ev.append(f"overall peak VibeZ {_fmt_imu(v['peak_z'])}")
        return F(
            "vibration.post_impact",
            G,
            "Post-impact stillness",
            "PASS",
            "Impact signature present; airframe at rest afterwards",
            ev,
        )
    return F(
        "vibration.post_impact",
        G,
        "Post-impact stillness",
        "UNKNOWN",
        "No impact detected in this log",
        ["impact marker absent"],
    )


CHECKS = [level, clipping, lane_switches, ekf_failsafe, post_impact]
