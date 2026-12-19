from __future__ import annotations

import numpy as np

from .. import thresholds as T
from . import Context, F

G = "attitude"


def stability(ctx: Context):
    a = ctx.m.get("attitude", {})
    fl = a.get("flight")
    if not fl:
        return F(
            "attitude.stability",
            G,
            "Attitude stability",
            "UNKNOWN",
            "ATT not logged",
            ["ATT missing"],
        )
    tilt = fl["tilt_max"]
    ev = [
        f"flight roll mean {fl['roll_mean']:.1f} deg (std {fl['roll_std']:.1f}), "
        f"pitch mean {fl['pitch_mean']:.1f} deg (std {fl['pitch_std']:.1f})",
        f"max tilt {tilt:.1f} deg",
    ]
    if tilt > T.TILT_STUMBLE_DEG:
        return F(
            "attitude.stability",
            G,
            "Attitude stability",
            "FAIL",
            f"Aircraft exceeded 45 deg tilt in flight (max {tilt:.0f} deg)",
            ev,
        )
    if (
        tilt > T.TILT_STABLE_DEG
        or fl["roll_std"] > T.ATT_STD_MAX
        or fl["pitch_std"] > T.ATT_STD_MAX
    ):
        return F(
            "attitude.stability",
            G,
            "Attitude stability",
            "CAUTION",
            f"Unstable attitude: tilt up to {tilt:.0f} deg, std up to "
            f"{max(fl['roll_std'], fl['pitch_std']):.1f} deg",
            ev,
        )
    return F(
        "attitude.stability",
        G,
        "Attitude stability",
        "PASS",
        f"Well-behaved: tilt within {tilt:.0f} deg, roll/pitch std below 5 deg",
        ev,
    )


def heading(ctx: Context):
    a = ctx.m.get("attitude", {})
    fl = a.get("flight")
    if not fl or fl.get("yaw_std") is None:
        return F(
            "attitude.heading", G, "Heading hold", "UNKNOWN", "No attitude data", ["ATT missing"]
        )
    ystd = fl["yaw_std"]
    ev = [f"yaw mean {fl['yaw_mean']:.0f} deg, std {ystd:.1f} deg in flight"]
    if ystd < T.HEADING_STD_MAX:
        return F(
            "attitude.heading", G, "Heading hold", "PASS", f"Heading held (std {ystd:.1f} deg)", ev
        )
    return F(
        "attitude.heading",
        G,
        "Heading hold",
        "CAUTION",
        f"Heading not steady (std {ystd:.0f} deg)",
        ev,
    )


def ending(ctx: Context):
    a = ctx.m.get("attitude", {})
    rest = a.get("rest")
    outcomes = [f["outcome"] for f in ctx.flights]
    tipped = "tip_over" in outcomes
    fell = "fell" in outcomes
    ev = []
    if rest:
        tilt = float(np.hypot(rest["roll"], rest["pitch"]))
        ev.append(
            f"rest pose roll {rest['roll']:.1f}, pitch {rest['pitch']:.1f}, yaw {rest['yaw']:.0f} "
            f"(tilt {tilt:.1f} deg, std {rest['std']:.2f})"
        )
    if outcomes:
        ev.append("flight outcomes: " + ", ".join(outcomes))
    if not ev:
        ev.append("no flight outcome or rest attitude logged")
    rest_tilt = float(np.hypot(rest["roll"], rest["pitch"])) if rest else 0.0
    if tipped or (rest and rest_tilt >= T.TILT_STUMBLE_DEG) or fell:
        what = (
            "tipped over"
            if tipped
            else ("fell / impact" if fell else "came to rest tilted past 45 deg")
        )
        return F(
            "attitude.ending", G, "Ending attitude", "FAIL", f"Aircraft ended badly: {what}", ev
        )
    if rest:
        return F(
            "attitude.ending", G, "Ending attitude", "PASS", "Aircraft came to rest upright", ev
        )
    return F("attitude.ending", G, "Ending attitude", "UNKNOWN", "No rest attitude recorded", ev)


def turn_kicks(ctx: Context):
    p = ctx.p
    if not p.has("ATT") or p.col("ATT", "Pitch") is None:
        return F(
            "attitude.turn_kicks", G, "Pitch kicks", "UNKNOWN", "ATT not logged", ["ATT missing"]
        )
    asec = p.sec("ATT")
    pitch = p.col("ATT", "Pitch")
    ok = np.isfinite(pitch) & np.isfinite(asec)
    asec, pitch = asec[ok], pitch[ok]
    kicks = 0
    for f in ctx.flights:
        end = f["end_s"]
        if f.get("outcome") in ("fell", "tip_over"):
            end = max(f["start_s"], end - T.STABLE_TAIL_S)
        m = (asec >= f["start_s"]) & (asec <= end)
        s, v = asec[m], pitch[m]
        if len(s) < 10:
            continue
        j = np.searchsorted(s, s + T.TURN_KICK_WIN_S)
        j = np.clip(j, 0, len(s) - 1)
        dv = np.abs(v[j] - v)
        kicks += int(np.sum(dv > T.TURN_KICK_DEG))
    ev = [f"pitch excursions > 15 deg within 2 s: {kicks}"]
    if kicks > 0:
        return F(
            "attitude.turn_kicks",
            G,
            "Pitch kicks",
            "CAUTION",
            f"{kicks} abrupt pitch excursion(s) > 15 deg in 2 s",
            ev,
        )
    return F("attitude.turn_kicks", G, "Pitch kicks", "PASS", "No abrupt pitch kicks", ev)


CHECKS = [stability, heading, ending, turn_kicks]
