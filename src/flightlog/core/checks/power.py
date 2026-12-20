from __future__ import annotations

import numpy as np

from .. import thresholds as T
from . import Context, F

G = "power"


def voltage_range(ctx: Context):
    b = ctx.m.get("battery", {})
    if b.get("volt_min") is None:
        return F(
            "power.voltage_range",
            G,
            "Pack voltage range",
            "UNKNOWN",
            "No battery voltage logged",
            ["BAT.Volt missing"],
        )
    low = ctx.param("BATT_LOW_VOLT")
    crt = ctx.param("BATT_CRT_VOLT")
    low = float(low) if low is not None and low > 0 else None
    crt = float(crt) if crt is not None and crt > 0 else None
    ev = [
        f"Pack start {b['volt_start']:.1f} V, min {b['volt_min']:.1f} V, end {b['volt_end']:.1f} V"
    ]
    ev.append(
        f"thresholds: low {low:.0f} V, critical {crt:.0f} V"
        if low and crt
        else f"thresholds: low {low}, critical {crt}"
    )
    if crt is not None and b["volt_min"] < crt:
        return F(
            "power.voltage_range",
            G,
            "Pack voltage range",
            "FAIL",
            f"Pack fell to {b['volt_min']:.1f} V, below the {crt:.0f} V critical threshold",
            ev,
        )
    if low is not None and b["volt_min"] < low:
        return F(
            "power.voltage_range",
            G,
            "Pack voltage range",
            "CAUTION",
            f"Pack dipped to {b['volt_min']:.1f} V, below the {low:.0f} V low threshold",
            ev,
        )
    return F(
        "power.voltage_range",
        G,
        "Pack voltage range",
        "PASS",
        "Pack stayed above the configured thresholds",
        ev,
    )


def failsafe_fired(ctx: Context):
    b = ctx.m.get("battery", {})
    low = ctx.param("BATT_LOW_VOLT")
    crt = ctx.param("BATT_CRT_VOLT")
    if b.get("volt_min") is None or (not low and not crt):
        return F(
            "power.failsafe_fired",
            G,
            "Battery failsafe fired",
            "UNKNOWN",
            "Thresholds or voltage not available",
            ["BATT_LOW_VOLT / BATT_CRT_VOLT missing"],
        )
    timer = float(ctx.param("BATT_LOW_TIMER", T.LOW_TIMER_DEFAULT_S) or T.LOW_TIMER_DEFAULT_S)
    runs_low = b.get("runs_below_low") or []
    runs_crt = b.get("runs_below_crt") or []
    air = [(f["start_s"], f["end_s"]) for f in ctx.flights]

    def overlap_start(run):
        # earliest moment inside a flight window where the run has already lasted >= timer
        for fs, fe in air:
            ov1 = min(run["t1"], fe)
            if ov1 <= max(run["t0"], fs):
                continue
            if ov1 - run["t0"] >= timer:
                return max(run["t0"] + timer, fs)
        return None

    def overlaps(run):
        return any(min(run["t1"], fe) > max(run["t0"], fs) for fs, fe in air)

    qualifying = []
    for r in runs_low:
        t = overlap_start(r)
        if t is not None:
            qualifying.append(
                {"kind": "low", "t0": r["t0"], "t1": r["t1"], "dur": r["dur"], "qualified_at": t}
            )
    for r in runs_crt:
        if overlaps(r):
            qualifying.append(
                {
                    "kind": "critical",
                    "t0": r["t0"],
                    "t1": r["t1"],
                    "dur": r["dur"],
                    "qualified_at": r["t0"],
                }
            )
    fs = b.get("failsafe_events") or []
    air_fs = [e for e in fs if e.get("phase") == "airborne"]
    ev = [f"monitored source: {b.get('monitored')} voltage"]
    if qualifying:
        qualifying.sort(key=lambda q: q["qualified_at"])
        q = qualifying[0]
        if q["kind"] == "low":
            ev.append(
                f"low-voltage run from t={q['t0']:.1f} s qualified at t={q['qualified_at']:.1f} s "
                f"(run {q['dur']:.1f} s, timer {timer:.0f} s)"
            )
        else:
            ev.append(
                f"critical-voltage run from t={q['t0']:.1f} s (run {q['dur']:.1f} s; "
                "critical threshold has no timer)"
            )
    if fs:
        ev.append(
            "failsafe events: "
            + "; ".join(f"{e['t']:.1f} s {e['phase']} ({e['text'][:48]})" for e in fs[:4])
        )
    if qualifying and not air_fs:
        return F(
            "power.failsafe_fired",
            G,
            "Battery failsafe fired",
            "FAIL",
            "Pack crossed the threshold in flight but no battery failsafe fired",
            ev,
        )
    if qualifying and air_fs:
        # describe the threshold crossing closest to the failsafe that actually fired
        q = min(qualifying, key=lambda q: abs(air_fs[0]["t"] - q["qualified_at"]))
        if q["kind"] == "low":
            msg = (
                f"Battery failsafe fired at t={air_fs[0]['t']:.1f} s after "
                f"{q['dur']:.1f} s below the low-voltage threshold"
            )
        else:
            msg = (
                f"Battery failsafe fired at t={air_fs[0]['t']:.1f} s on critical voltage "
                f"({q['dur']:.1f} s below BATT_CRT_VOLT)"
            )
        return F("power.failsafe_fired", G, "Battery failsafe fired", "PASS", msg, ev)
    if fs:
        return F(
            "power.failsafe_fired",
            G,
            "Battery failsafe fired",
            "PASS",
            "No threshold crossing in flight; failsafe events occurred only outside flight",
            ev,
        )
    return F(
        "power.failsafe_fired",
        G,
        "Battery failsafe fired",
        "PASS",
        "Monitored pack voltage never crossed the threshold in flight; no failsafe was due",
        ev,
    )


def current_sensor(ctx: Context):
    b = ctx.m.get("battery", {})
    if b.get("volt_min") is None:
        return F(
            "power.current_sensor",
            G,
            "Current sensor",
            "UNKNOWN",
            "Voltage/current not logged",
            ["BAT missing"],
        )
    if b.get("monitor") == 3:
        return F(
            "power.current_sensor",
            G,
            "Current sensor",
            "UNKNOWN",
            "Voltage-only monitor (BATT_MONITOR=3): no current sensor fitted",
            [f"BATT_MONITOR={b.get('monitor')}; Curr not logged, RemPct unknown"],
        )
    if not b.get("has_current"):
        return F(
            "power.current_sensor",
            G,
            "Current sensor",
            "UNKNOWN",
            "Current not logged",
            ["BAT.Curr missing"],
        )
    sag = None
    if b.get("volt_start") is not None:
        low_v = (
            b.get("volt_min_airborne") if b.get("volt_min_airborne") is not None else b["volt_min"]
        )
        sag = b["volt_start"] - low_v
    ev = [
        f"current mean {b['current_mean']:.2f} A, max {b['current_max']:.2f} A",
        f"pack sag {sag:.1f} V" if sag is not None else "sag unknown",
        f"consumed {b.get('mah') if b.get('mah') is not None else 'n/a'} mAh",
    ]
    if b["current_max"] < T.CURRENT_DEAD_A and sag is not None and sag >= T.SAG_MIN_V:
        return F(
            "power.current_sensor",
            G,
            "Current sensor",
            "FAIL",
            f"Current sensor reads ~0 A (max {b['current_max']:.2f} A) while the pack sagged "
            f"{sag:.1f} V",
            ev,
        )
    if b["current_max"] < T.CURRENT_DEAD_A:
        return F(
            "power.current_sensor",
            G,
            "Current sensor",
            "CAUTION",
            "Current reads near zero with almost no load",
            ev,
        )
    return F(
        "power.current_sensor",
        G,
        "Current sensor",
        "PASS",
        f"Current sensor working (peak {b['current_max']:.0f} A)",
        ev,
    )


def sag_compensation(ctx: Context):
    b = ctx.m.get("battery", {})
    fsv = b.get("fs_voltsrc")
    if fsv is None:
        return F(
            "power.sag_compensation",
            G,
            "Sag-compensated failsafe source",
            "UNKNOWN",
            "BATT_FS_VOLTSRC not set",
            ["param missing"],
        )
    if fsv != 1:
        return F(
            "power.sag_compensation",
            G,
            "Sag-compensated failsafe source",
            "PASS",
            "Failsafe compares raw measured voltage (BATT_FS_VOLTSRC=0)",
            ["BATT_FS_VOLTSRC=0"],
        )
    dead = not b.get("has_current") or (
        b.get("current_max") is not None and b["current_max"] < T.CURRENT_DEAD_A
    )
    ev = ["BATT_FS_VOLTSRC=1 (sag-compensated = resting voltage estimate)"]
    pl = b.get("voltR_plateau") or {}
    if pl:
        ev.append(
            f"VoltR plateau {pl['value']:.2f} V for {pl['dur']:.0f} s "
            f"(t={pl['t0']:.0f}-{pl['t1']:.0f} s)"
        )
    if b.get("volt_min_airborne") is not None:
        ev.append(f"measured Volt fell to {b['volt_min_airborne']:.1f} V in flight")
    if dead:
        return F(
            "power.sag_compensation",
            G,
            "Sag-compensated failsafe source",
            "FAIL",
            "Sag-compensated failsafe source with no working current reading: the resting "
            "estimate goes stale and the failsafe sees a voltage that never falls",
            ev,
        )
    return F(
        "power.sag_compensation",
        G,
        "Sag-compensated failsafe source",
        "PASS",
        "Sag-compensated source with a working current sensor",
        ev,
    )


def critical_action(ctx: Context):
    act = ctx.p.params.get("BATT_FS_CRT_ACT")
    if act is None:
        return F(
            "power.critical_action",
            G,
            "Critical battery action",
            "UNKNOWN",
            "BATT_FS_CRT_ACT not set",
            ["param missing"],
        )
    ev = [f"BATT_FS_CRT_ACT={int(act)}"]
    if int(act) == 0:
        return F(
            "power.critical_action",
            G,
            "Critical battery action",
            "CAUTION",
            "BATT_FS_CRT_ACT=0 (none): the critical battery failsafe only warns",
            ev,
        )
    return F(
        "power.critical_action",
        G,
        "Critical battery action",
        "PASS",
        f"Critical battery action configured (BATT_FS_CRT_ACT={int(act)})",
        ev,
    )


def capacity_usage(ctx: Context):
    b = ctx.m.get("battery", {})
    if b.get("rem_pct_max") is None:
        return F(
            "power.capacity_usage",
            G,
            "Charge estimate",
            "UNKNOWN",
            "Charge estimate (RemPct) not available",
            ["RemPct unknown"],
        )
    lo, hi = b["rem_pct_min"], b["rem_pct_max"]
    low = ctx.param("BATT_LOW_VOLT")
    sag = None
    if b.get("volt_start") is not None and b.get("volt_min_airborne") is not None:
        sag = b["volt_start"] - b["volt_min_airborne"]
    ev = [
        f"reported charge {lo:.0f}%..{hi:.0f}%",
        f"pack sag {sag:.1f} V in flight" if sag is not None else "flight sag unknown",
    ]
    if lo == hi and hi >= T.CAPACITY_STUCK_PCT and sag is not None and sag >= T.CAPACITY_SAG_V:
        return F(
            "power.capacity_usage",
            G,
            "Charge estimate",
            "FAIL",
            f"Charge estimate stuck at {hi:.0f}% while the pack sagged {sag:.1f} V",
            ev,
        )
    if low and b.get("volt_min") is not None and b["volt_min"] < low and hi >= T.CAPACITY_STUCK_PCT:
        return F(
            "power.capacity_usage",
            G,
            "Charge estimate",
            "CAUTION",
            f"Reported charge {hi:.0f}% while pack fell below {low:.0f} V",
            ev,
        )
    return F(
        "power.capacity_usage",
        G,
        "Charge estimate",
        "PASS",
        f"Charge estimate tracked the pack ({lo:.0f}%..{hi:.0f}%)",
        ev,
    )


def peak(ctx: Context):
    b = ctx.m.get("battery", {})
    if not b.get("has_current") or b.get("current_max") is None:
        return F(
            "power.peak", G, "Pack peak load", "UNKNOWN", "Current not logged", ["BAT.Curr missing"]
        )
    cmax = b["current_max"]
    ev = [f"peak current {cmax:.0f} A"]
    if cmax > T.PEAK_CURRENT_A:
        return F(
            "power.peak",
            G,
            "Pack peak load",
            "CAUTION",
            f"Unusually high peak current ({cmax:.0f} A)",
            ev,
        )
    return F("power.peak", G, "Pack peak load", "PASS", f"Peak current {cmax:.0f} A", ev)


def board_voltage(ctx: Context):
    p = ctx.p
    vcc = p.col("POWR", "Vcc") if p.has("POWR") else None
    if vcc is None or len(vcc) == 0:
        return F(
            "power.board_voltage",
            G,
            "Board voltage (Vcc)",
            "UNKNOWN",
            "No board voltage logged",
            ["POWR.Vcc missing"],
        )
    v = np.asarray(vcc, dtype=float)
    v = v[np.isfinite(v) & (v > 0)]
    if v.size == 0:
        return F(
            "power.board_voltage",
            G,
            "Board voltage (Vcc)",
            "UNKNOWN",
            "Board voltage not valid",
            ["POWR.Vcc all zero or NaN"],
        )
    vmin, vmax, vmean = float(v.min()), float(v.max()), float(v.mean())
    ev = [
        f"POWR.Vcc min {vmin:.2f} V, max {vmax:.2f} V, mean {vmean:.2f} V ({v.size} samples)",
        f"thresholds: min ≥{T.VCC_MIN_FAIL:.1f} V, range ≤{T.VCC_DIFF_WARN:.2f} V",
    ]
    vs = p.col("POWR", "VServo") if p.has("POWR") else None
    if vs is not None:
        fv = np.asarray(vs, dtype=float)
        fv = fv[np.isfinite(fv)]
        if fv.size and float(fv.max()) > 0.5:
            ev.append(f"servo rail {float(fv.min()):.1f}–{float(fv.max()):.1f} V")
    if vmin < T.VCC_MIN_FAIL:
        return F(
            "power.board_voltage",
            G,
            "Board voltage (Vcc)",
            "FAIL",
            f"Board voltage dropped to {vmin:.2f} V (below {T.VCC_MIN_FAIL:.1f} V)",
            ev,
            vcc_min=round(vmin, 2),
            vcc_max=round(vmax, 2),
        )
    if (vmax - vmin) > T.VCC_DIFF_WARN:
        return F(
            "power.board_voltage",
            G,
            "Board voltage (Vcc)",
            "CAUTION",
            f"Board voltage varied by {vmax - vmin:.2f} V (sag {vmin:.2f} V)",
            ev,
            vcc_min=round(vmin, 2),
            vcc_max=round(vmax, 2),
        )
    return F(
        "power.board_voltage",
        G,
        "Board voltage (Vcc)",
        "PASS",
        f"Board voltage steady ({vmin:.2f}–{vmax:.2f} V)",
        ev,
        vcc_min=round(vmin, 2),
        vcc_max=round(vmax, 2),
    )


def internal_resistance(ctx: Context):
    p = ctx.p
    bat = ctx.m.get("battery", {})
    if not bat.get("has_current") or not p.has("BAT"):
        return F(
            "power.internal_resistance",
            G,
            "Pack internal resistance",
            "UNKNOWN",
            "Current not logged — internal resistance cannot be fitted",
            ["BAT.Curr missing"],
        )
    sec = p.sec("BAT")
    v = p.col("BAT", "Volt")
    c = p.col("BAT", "Curr")
    inst = p.col("BAT", "Inst")
    if any(a is None for a in (sec, v, c)):
        return F(
            "power.internal_resistance",
            G,
            "Pack internal resistance",
            "UNKNOWN",
            "Battery voltage/current unavailable",
            ["BAT.Volt/Curr missing"],
        )
    m = np.isfinite(sec) & np.isfinite(v) & np.isfinite(c)
    if inst is not None:
        vals, cnts = np.unique(np.nan_to_num(inst, nan=0.0), return_counts=True)
        m &= np.nan_to_num(inst, nan=0.0) == vals[int(np.argmax(cnts))]
    s, vv, cc = np.asarray(sec[m], float), np.asarray(v[m], float), np.asarray(c[m], float)
    if s.size < 20:
        return F(
            "power.internal_resistance",
            G,
            "Pack internal resistance",
            "UNKNOWN",
            "Not enough battery samples",
            [f"{s.size} samples"],
        )
    dt = np.diff(s)
    dv = np.diff(vv)
    di = np.diff(cc)
    sel = (
        (dt > 0.02)
        & (dt < 2.0)
        & (np.abs(di) > 5.0)
        & (cc[:-1] > 3.0)
        & np.isfinite(dv / np.where(di == 0, np.nan, di))
    )
    ratios = -(dv[sel] / di[sel])
    ratios = ratios[np.isfinite(ratios) & (ratios > 0) & (ratios < 5.0)]
    if ratios.size < 5:
        return F(
            "power.internal_resistance",
            G,
            "Pack internal resistance",
            "UNKNOWN",
            "Not enough load steps to fit pack resistance",
            [f"usable steps: {ratios.size}"],
        )
    r_ohm = float(np.median(ratios))
    r_mohm = r_ohm * 1000.0
    ev = [
        f"fitted pack resistance {r_mohm:.1f} mΩ from {ratios.size} current steps (median dV/dI)",
        "thresholds: >300 mΩ caution, >1000 mΩ fail",
        "current sensor calibration errors propagate directly into this estimate",
    ]
    if r_mohm > 1000.0:
        return F(
            "power.internal_resistance",
            G,
            "Pack internal resistance",
            "FAIL",
            f"Pack internal resistance very high ({r_mohm:.0f} mΩ)",
            ev,
        )
    if r_mohm > 300.0:
        return F(
            "power.internal_resistance",
            G,
            "Pack internal resistance",
            "CAUTION",
            f"Pack internal resistance high ({r_mohm:.0f} mΩ)",
            ev,
        )
    return F(
        "power.internal_resistance",
        G,
        "Pack internal resistance",
        "PASS",
        f"Pack internal resistance {r_mohm:.0f} mΩ",
        ev,
    )


CHECKS = [
    voltage_range,
    failsafe_fired,
    current_sensor,
    sag_compensation,
    critical_action,
    capacity_usage,
    peak,
    board_voltage,
    internal_resistance,
]
