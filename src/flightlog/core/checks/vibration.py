from __future__ import annotations

import numpy as np

from .. import series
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


def imu_consistency(ctx: Context):
    p = ctx.p
    if not p.has("IMU"):
        return F(
            "vibration.imu_consistency",
            G,
            "IMU consistency",
            "UNKNOWN",
            "No IMU records in this log",
            ["IMU records missing"],
        )
    inst = p.col("IMU", "I")
    sec = p.sec("IMU")
    ax, ay, az = p.col("IMU", "AccX"), p.col("IMU", "AccY"), p.col("IMU", "AccZ")
    if any(a is None for a in (inst, sec, ax, ay, az)):
        return F(
            "vibration.imu_consistency",
            G,
            "IMU consistency",
            "UNKNOWN",
            "IMU acceleration fields not available",
            ["IMU.AccX/Y/Z missing"],
        )
    inst = np.nan_to_num(inst, nan=0.0).astype(int)
    groups = {}
    for i in sorted({int(v) for v in inst}):
        m = inst == i
        if m.sum() < 20:
            continue
        s = np.asarray(sec[m], dtype=float)
        o = np.argsort(s)
        groups[i] = (
            s[o],
            np.asarray(ax[m], dtype=float)[o],
            np.asarray(ay[m], dtype=float)[o],
            np.asarray(az[m], dtype=float)[o],
        )
    if len(groups) < 2:
        return F(
            "vibration.imu_consistency",
            G,
            "IMU consistency",
            "UNKNOWN",
            "Only one IMU instance logged",
            [f"IMU instances: {sorted(groups)}"],
        )
    base_i = max(groups, key=lambda k: len(groups[k][0]))
    bs, bx, by, bz = groups[base_i]
    ev = []
    worst = 0.0
    for i, (os_, ox, oy, oz) in groups.items():
        if i == base_i:
            continue
        m = (bs >= os_[0]) & (bs <= os_[-1]) & np.isfinite(bx) & np.isfinite(by) & np.isfinite(bz)
        if m.sum() < 20:
            continue
        t = bs[m]
        dx = bx[m] - series.interp(t, os_, ox)
        dy = by[m] - series.interp(t, os_, oy)
        dz = bz[m] - series.interp(t, os_, oz)
        diff = np.sqrt(dx * dx + dy * dy + dz * dz)
        diff = diff[np.isfinite(diff)]
        if diff.size < 20:
            continue
        dt = float(np.median(np.diff(t)))
        k = max(1, int(round(5.0 / dt))) if dt > 0 else 1
        if k > 1 and diff.size > k:
            smooth = np.convolve(diff, np.ones(k) / k, mode="valid")
            mx = float(smooth.max())
        else:
            mx = float(np.nanpercentile(diff, 95))
        worst = max(worst, mx)
        ev.append(
            f"IMU {base_i} vs IMU {i}: filtered accel difference max {mx:.2f} m/s² (5 s window)"
        )
    if not ev:
        return F(
            "vibration.imu_consistency",
            G,
            "IMU consistency",
            "UNKNOWN",
            "No overlapping IMU samples",
            ["IMU instances do not overlap in time"],
        )
    ev.append(
        f"thresholds: difference >{T.IMU_MISMATCH_WARN:.2f} m/s² caution, "
        f">{T.IMU_MISMATCH_FAIL:.2f} m/s² fail"
    )
    if worst > T.IMU_MISMATCH_FAIL:
        return F(
            "vibration.imu_consistency",
            G,
            "IMU consistency",
            "FAIL",
            f"IMUs disagree by {worst:.2f} m/s² (check vibration or accelerometer calibration)",
            ev,
            mismatch=round(worst, 3),
        )
    if worst > T.IMU_MISMATCH_WARN:
        return F(
            "vibration.imu_consistency",
            G,
            "IMU consistency",
            "CAUTION",
            f"IMUs disagree by {worst:.2f} m/s²",
            ev,
            mismatch=round(worst, 3),
        )
    return F(
        "vibration.imu_consistency",
        G,
        "IMU consistency",
        "PASS",
        f"IMUs agree within {worst:.2f} m/s²",
        ev,
        mismatch=round(worst, 3),
    )


def gyro_consistency(ctx: Context):
    p = ctx.p
    if not p.has("IMU"):
        return F(
            "vibration.gyro_consistency",
            G,
            "Gyro consistency",
            "UNKNOWN",
            "No IMU records in this log",
            ["IMU records missing"],
        )
    inst, sec = p.col("IMU", "I"), p.sec("IMU")
    gx, gy, gz = p.col("IMU", "GyrX"), p.col("IMU", "GyrY"), p.col("IMU", "GyrZ")
    if any(a is None for a in (inst, sec, gx, gy, gz)):
        return F(
            "vibration.gyro_consistency",
            G,
            "Gyro consistency",
            "UNKNOWN",
            "Gyro fields not available",
            ["IMU.GyrX/Y/Z missing"],
        )
    inst = np.nan_to_num(inst, nan=0.0).astype(int)
    groups = {}
    for i in sorted({int(v) for v in inst}):
        m = inst == i
        if m.sum() < 20:
            continue
        s = np.asarray(sec[m], float)
        o = np.argsort(s)
        groups[i] = (
            s[o],
            np.asarray(gx[m], float)[o],
            np.asarray(gy[m], float)[o],
            np.asarray(gz[m], float)[o],
        )
    if len(groups) < 2:
        return F(
            "vibration.gyro_consistency",
            G,
            "Gyro consistency",
            "UNKNOWN",
            "Only one IMU instance logged",
            [f"IMU instances: {sorted(groups)}"],
        )
    base_i = max(groups, key=lambda k: len(groups[k][0]))
    bs, bx, by, bz = groups[base_i]
    ev, worst = [], 0.0
    for i, (os_, ox, oy, oz) in groups.items():
        if i == base_i:
            continue
        m = (bs >= os_[0]) & (bs <= os_[-1]) & np.isfinite(bx) & np.isfinite(by) & np.isfinite(bz)
        if m.sum() < 20:
            continue
        t = bs[m]
        dx = bx[m] - series.interp(t, os_, ox)
        dy = by[m] - series.interp(t, os_, oy)
        dz = bz[m] - series.interp(t, os_, oz)
        diff = np.sqrt(dx * dx + dy * dy + dz * dz)
        diff = diff[np.isfinite(diff)]
        if diff.size < 20:
            continue
        dt = float(np.median(np.diff(t)))
        k = max(1, int(round(5.0 / dt))) if dt > 0 else 1
        mx = (
            float(np.convolve(diff, np.ones(k) / k, mode="valid").max())
            if k > 1 and diff.size > k
            else float(np.nanpercentile(diff, 95))
        )
        worst = max(worst, mx)
        ev.append(f"IMU {base_i} vs IMU {i}: filtered gyro difference max {mx:.2f} °/s")
    if not ev:
        return F(
            "vibration.gyro_consistency",
            G,
            "Gyro consistency",
            "UNKNOWN",
            "No overlapping gyro samples",
            ["IMU instances do not overlap"],
        )
    ev.append("thresholds: >5 °/s caution, >20 °/s fail")
    if worst > 20.0:
        return F(
            "vibration.gyro_consistency",
            G,
            "Gyro consistency",
            "FAIL",
            f"Gyros disagree by {worst:.2f} °/s — check IMU health/calibration",
            ev,
        )
    if worst > 5.0:
        return F(
            "vibration.gyro_consistency",
            G,
            "Gyro consistency",
            "CAUTION",
            f"Gyros disagree by {worst:.2f} °/s",
            ev,
        )
    return F(
        "vibration.gyro_consistency",
        G,
        "Gyro consistency",
        "PASS",
        f"Gyros agree within {worst:.2f} °/s",
        ev,
    )


CHECKS = [
    level,
    clipping,
    lane_switches,
    ekf_failsafe,
    post_impact,
    imu_consistency,
    gyro_consistency,
]
