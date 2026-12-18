from __future__ import annotations

from . import Context, F

G = "flight"


def outcome(ctx: Context):
    fl = ctx.flights
    if not fl:
        return F(
            "flight.outcome",
            G,
            "Flight outcome",
            "UNKNOWN",
            "No flight found in this log",
            ["flights: 0"],
        )
    out = []
    for f in fl:
        ev = [f"flight {f['n']}: {f['duration_s']:.0f} s, outcome {f['outcome']}"]
        if f["outcome"] == "landed":
            out.append(
                F(
                    "flight.outcome",
                    G,
                    f"Flight {f['n']} outcome",
                    "PASS",
                    f"Flight {f['n']} landed normally",
                    ev,
                    flight=f["n"],
                )
            )
        else:
            out.append(
                F(
                    "flight.outcome",
                    G,
                    f"Flight {f['n']} outcome",
                    "FAIL",
                    f"Flight {f['n']} ended abnormally: {f['outcome'].replace('_', ' ')}",
                    ev,
                    flight=f["n"],
                )
            )
    return out


def speed_discipline(ctx: Context):
    limit = ctx.param("LOIT_SPEED")
    cruise = ctx.m.get("path", {}).get("cruise_speed_ms")
    if limit is None:
        limit = ctx.param("WPNAV_SPEED")
    if limit is None or cruise is None:
        return F(
            "flight.speed_discipline",
            G,
            "Speed discipline",
            "UNKNOWN",
            "No speed limit parameter or cruise speed",
            ["LOIT_SPEED / cruise missing"],
        )
    limit = float(limit)
    ev = [
        f"cruise {cruise:.1f} m/s vs configured limit {limit:.1f} m/s ({100 * cruise / limit:.0f}%)"
    ]
    if limit > 0 and cruise >= 0.9 * limit:
        return F(
            "flight.speed_discipline",
            G,
            "Speed discipline",
            "CAUTION",
            f"Flew at {100 * cruise / limit:.0f}% of its configured speed limit with no margin",
            ev,
        )
    return F(
        "flight.speed_discipline",
        G,
        "Speed discipline",
        "PASS",
        "Cruise speed stayed below the configured limit",
        ev,
    )


def completion(ctx: Context):
    open_wins = [w for w in ctx.seg.armed_windows if w.get("open_at_end")]
    cut = [f for f in ctx.flights if f["outcome"] == "cut_off"]
    if open_wins and cut:
        w = open_wins[-1]
        return F(
            "flight.completion",
            G,
            "Recording complete",
            "FAIL",
            f"Log ends armed mid-flight (window from t={w['start_s']:.0f} s)",
            [
                f"open armed window since t={w['start_s']:.1f} s",
                f"flight {cut[0]['n']} still airborne at log end ({cut[0]['end_s']:.0f} s)",
            ],
        )
    if open_wins:
        w = open_wins[-1]
        return F(
            "flight.completion",
            G,
            "Recording complete",
            "CAUTION",
            f"Log ends with an armed window still open (since t={w['start_s']:.0f} s)",
            [f"open armed window since t={w['start_s']:.1f} s"],
        )
    return F(
        "flight.completion",
        G,
        "Recording complete",
        "PASS",
        "Log ends with the aircraft disarmed on the ground",
        ["no open armed window"],
    )


CHECKS = [outcome, speed_discipline, completion]
