from __future__ import annotations

import numpy as np

from .. import thresholds as T
from . import Context, F

G = "propulsion"


def saturation(ctx: Context):
    m = ctx.m.get("motors", {})
    if not m.get("channels"):
        return F(
            "propulsion.saturation",
            G,
            "Motor saturation",
            "UNKNOWN",
            "RCOU not logged",
            ["RCOU missing"],
        )
    s = m.get("saturation_s") or 0.0
    ev = [f"time with any motor >= 90%: {s:.1f} s", f"motor channels: {', '.join(m['channels'])}"]
    if s >= T.MOTOR_SAT_S:
        return F(
            "propulsion.saturation",
            G,
            "Motor saturation",
            "FAIL",
            f"Motors saturated (>= 90%) for {s:.0f} s in flight",
            ev,
        )
    if s > 0.0:
        return F(
            "propulsion.saturation",
            G,
            "Motor saturation",
            "CAUTION",
            f"Brief motor saturation ({s:.1f} s >= 90%)",
            ev,
        )
    return F(
        "propulsion.saturation", G, "Motor saturation", "PASS", "No sustained motor saturation", ev
    )


def imbalance(ctx: Context):
    m = ctx.m.get("motors", {})
    fin = m.get("final_pct") or []
    imb_c, imb_f = m.get("imbalance_cruise"), m.get("imbalance_final")
    if not fin:
        return F(
            "propulsion.imbalance",
            G,
            "Motor balance",
            "UNKNOWN",
            "No motor output data",
            ["RCOU missing"],
        )
    ev = [
        f"cruise per-motor mean %, imbalance {imb_c:.0f}%" if imb_c is not None else "cruise n/a",
        f"final 10 s per-motor %: {[round(x) for x in fin]} (spread {imb_f:.0f}%)"
        if imb_f is not None
        else "final n/a",
    ]
    if max(fin) > T.MOTOR_SPLIT_HIGH and min(fin) < T.MOTOR_SPLIT_LOW:
        return F(
            "propulsion.imbalance",
            G,
            "Motor balance",
            "FAIL",
            f"Motors split at the end: {max(fin):.0f}% pinned vs {min(fin):.0f}% collapsed",
            ev,
        )
    if (imb_c is not None and imb_c > T.MOTOR_IMBALANCE_PCT) or (
        imb_f is not None and imb_f > T.MOTOR_IMBALANCE_PCT
    ):
        return F(
            "propulsion.imbalance",
            G,
            "Motor balance",
            "CAUTION",
            "Per-motor imbalance above 25%",
            ev,
        )
    return F("propulsion.imbalance", G, "Motor balance", "PASS", "Motors evenly loaded", ev)


def thrust_loss(ctx: Context):
    m = ctx.m.get("motors", {})
    n = m.get("thrust_loss_msgs", 0)
    if n > 0:
        ts = [
            e["t"]
            for e in ctx.p.events
            if e["kind"] == "msg" and "Potential Thrust Loss" in e["text"]
        ]
        ev = [f"Potential Thrust Loss messages: {n}"]
        if ts:
            ev.append("times: " + ", ".join(f"{t:.1f}" for t in ts[:6]))
        return F(
            "propulsion.thrust_loss",
            G,
            "Thrust loss",
            "FAIL",
            f"Autopilot reported potential thrust loss {n} time(s)",
            ev,
        )
    return F(
        "propulsion.thrust_loss",
        G,
        "Thrust loss",
        "PASS",
        "No thrust-loss warnings",
        ["Potential Thrust Loss messages: 0"],
    )


def hover_power(ctx: Context):
    m = ctx.m.get("motors", {})
    cruise = m.get("cruise_pct")
    hover = ctx.param("MOT_THST_HOVER")
    if cruise is None:
        return F(
            "propulsion.hover_power",
            G,
            "Cruise power",
            "UNKNOWN",
            "No motor data",
            ["RCOU missing"],
        )
    ev = [f"cruise mean power {cruise:.0f}%"]
    if hover is not None:
        hp = float(hover) * 100.0
        ev.append(f"MOT_THST_HOVER {hp:.0f}%")
        if cruise <= hp + T.HOVER_MARGIN_PCT:
            return F(
                "propulsion.hover_power",
                G,
                "Cruise power",
                "PASS",
                f"Cruise at {cruise:.0f}% power is comfortable vs {hp:.0f}% hover",
                ev,
            )
        return F(
            "propulsion.hover_power",
            G,
            "Cruise power",
            "CAUTION",
            f"Cruise at {cruise:.0f}% power is far above {hp:.0f}% hover",
            ev,
        )
    return F(
        "propulsion.hover_power", G, "Cruise power", "PASS", f"Cruise mean power {cruise:.0f}%", ev
    )


def esc_health(ctx: Context):
    p = ctx.p
    if not p.has("ESC"):
        return F(
            "propulsion.esc",
            G,
            "ESC telemetry",
            "UNKNOWN",
            "No ESC telemetry in this log",
            ["ESC records missing"],
        )
    inst = p.col("ESC", "Instance")
    if inst is None:
        return F(
            "propulsion.esc", G, "ESC telemetry", "UNKNOWN", "No ESC telemetry", ["ESC malformed"]
        )
    inst = np.nan_to_num(inst, nan=0.0).astype(int)
    err = p.col("ESC", "Err")
    temp = p.col("ESC", "Temp")
    mtemp = p.col("ESC", "MotTemp")
    rpm = p.col("ESC", "RPM")
    ev = []
    fails = []
    cautions = []
    for i in sorted({int(v) for v in inst}):
        m = inst == i
        if not m.any():
            continue
        parts = [f"ESC {i}: {int(m.sum())} samples"]
        if err is not None:
            ev_arr = np.asarray(err[m], dtype=float)
            ebad = int(np.sum(np.isfinite(ev_arr) & (ev_arr != 0)))
            if ebad:
                parts.append(f"{ebad} error frames")
                fails.append(i)
        maxt = 0.0
        for arr in (temp, mtemp):
            if arr is not None:
                fv = np.asarray(arr[m], dtype=float)
                fv = fv[np.isfinite(fv)]
                if fv.size:
                    maxt = max(maxt, float(fv.max()))
        if maxt:
            parts.append(f"max temp {maxt:.0f} °C")
            if maxt > T.ESC_TEMP_FAIL:
                fails.append(i)
            elif maxt > T.ESC_TEMP_WARN:
                cautions.append(i)
        if rpm is not None:
            fv = np.asarray(rpm[m], dtype=float)
            fv = fv[np.isfinite(fv)]
            if fv.size:
                parts.append(f"RPM max {float(fv.max()):.0f}")
        ev.append(", ".join(parts))
    ev.append(
        f"thresholds: temp >{T.ESC_TEMP_WARN:.0f} °C caution, >{T.ESC_TEMP_FAIL:.0f} °C fail; "
        "any ESC error frame fails"
    )
    if fails:
        return F(
            "propulsion.esc",
            G,
            "ESC telemetry",
            "FAIL",
            "ESC reported errors or overheated: "
            + ", ".join(f"ESC {i}" for i in sorted(set(fails))),
            ev,
        )
    if cautions:
        return F(
            "propulsion.esc",
            G,
            "ESC telemetry",
            "CAUTION",
            "ESC runs hot: " + ", ".join(f"ESC {i}" for i in sorted(set(cautions))),
            ev,
        )
    return F("propulsion.esc", G, "ESC telemetry", "PASS", "ESC telemetry healthy", ev)


CHECKS = [saturation, imbalance, thrust_loss, hover_power, esc_health]
