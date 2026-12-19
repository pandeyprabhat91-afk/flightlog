from __future__ import annotations

from .checks import Finding

GROUPS = [
    ("navigation", "Navigation & GPS"),
    ("rc", "RC link"),
    ("power", "Power & safety net"),
    ("propulsion", "Propulsion"),
    ("vibration", "Vibration & EKF"),
    ("attitude", "Attitude & control"),
    ("flight", "Flight & ending"),
    ("integrity", "Recording integrity"),
]

FIXES = [
    ("power.current_sensor", "FAIL", "CRITICAL", "Make the current sensor work"),
    (
        "power.sag_compensation",
        "FAIL",
        "CRITICAL",
        "Stop using sag-compensated voltage until current works",
    ),
    ("power.critical_action", "CAUTION", "CRITICAL", "Give the critical failsafe an action"),
    ("power.failsafe_fired", "FAIL", "CRITICAL", "Make the battery failsafe actually fire"),
    ("gps.second_receiver", "FAIL", "HIGH", "GPS2: configure properly or disable"),
    ("gps.position_consistency", "FAIL", "HIGH", "Investigate the GPS position jumps"),
    ("gps.loss", "FAIL", "HIGH", "Find why the GPS loses fix airborne"),
    ("ekf.failsafe", "FAIL", "HIGH", "Investigate the EKF failsafe"),
    ("vibration.level", "CAUTION", "HIGH", "Fix the IMU vibration"),
    ("vibration.level", "FAIL", "HIGH", "Fix the IMU vibration"),
    ("vibration.clipping", "FAIL", "HIGH", "Investigate accelerometer clipping"),
    ("rc.receiver_present", "FAIL", "HIGH", "Fit and prove an RC link"),
    ("propulsion.saturation", "FAIL", "HIGH", "Investigate why motors saturate"),
    ("propulsion.imbalance", "FAIL", "HIGH", "Investigate the motor imbalance"),
    ("integrity.climb_feasible", "FAIL", "HIGH", "Do not trust the recorded height claim"),
    ("flight.completion", "FAIL", "HIGH", "Log ends mid-flight — recover the remainder"),
    ("flight.speed_discipline", "CAUTION", "MEDIUM", "Fly to a power budget, not to the limit"),
    ("attitude.turn_kicks", "CAUTION", "MEDIUM", "Balance and pitch tuning"),
]

PRIORITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2}


def _agg(statuses: list[str]) -> str:
    if "FAIL" in statuses:
        return "FAIL"
    if "CAUTION" in statuses:
        return "CAUTION"
    if "PASS" in statuses:
        return "PASS"
    return "UNKNOWN"


def scorecard(findings: list[Finding]) -> list[dict]:
    out = []
    for g, title in GROUPS:
        sts = [f.status for f in findings if f.group == g]
        out.append({"group": g, "title": title, "status": _agg(sts)})
    return out


def make_fixes(findings: list[Finding]) -> list[dict]:
    out: list[dict] = []
    covered: set[str] = set()
    for fid, status, prio, title in FIXES:
        if fid in covered:
            continue
        hit = [f for f in findings if f.id == fid and f.status == status]
        if not hit:
            continue
        f = hit[0]
        detail = f.summary
        if f.evidence:
            detail += " — " + "; ".join(f.evidence[:2])
        out.append({"priority": prio, "title": title, "detail": detail, "from": fid})
        covered.add(fid)
    for f in findings:
        if f.status == "FAIL" and f.id not in covered:
            out.append(
                {
                    "priority": "HIGH",
                    "title": f"Investigate: {f.title}",
                    "detail": f.summary,
                    "from": f.id,
                }
            )
            covered.add(f.id)
    out.sort(key=lambda x: PRIORITY_ORDER.get(x["priority"], 9))
    return out


_CAUSE_PHRASES = [
    ("power.sag_compensation", "the battery safety net was blind"),
    ("power.current_sensor", "the current sensor read zero"),
    ("power.failsafe_fired", "the battery failsafe never fired"),
    ("gps.position_consistency", "a GPS receiver jumped off position"),
    ("gps.loss", "GPS lost fix in flight"),
    ("gps.second_receiver", "the second GPS receiver was untrustworthy"),
    ("ekf.failsafe", "the estimator hit a failsafe"),
    ("vibration.clipping", "the accelerometers were clipping"),
    ("vibration.level", "IMU vibration was out of limits"),
    ("attitude.ending", "the airframe ended up on its side"),
    ("propulsion.thrust_loss", "the autopilot reported thrust loss"),
    ("propulsion.saturation", "the motors ran out of thrust reserve"),
    ("flight.completion", "the recording ends mid-flight"),
    ("integrity.climb_feasible", "the recorded climb is not credible"),
]


def _cause_phrase(fails: list[Finding], caus: list[Finding]) -> str | None:
    pool = {f.id: f for f in fails + caus}
    for fid, phrase in _CAUSE_PHRASES:
        f = pool.get(fid)
        if f is not None and f.status in ("FAIL", "CAUTION"):
            return phrase
    return None


def headline(findings: list[Finding], score: list[dict], flights: list[dict],
             metrics: dict | None = None) -> dict:
    verdict = _agg([s["status"] for s in score])
    fails = [f for f in findings if f.status == "FAIL"]
    caus = [f for f in findings if f.status == "CAUTION"]
    air = [f for f in (flights or []) if f.get("kind") == "flight"]
    outcomes = [f.get("outcome") for f in air]
    m = metrics or {}
    fall = m.get("fall") or {}
    path = m.get("path") or {}
    cause = _cause_phrase(fails, caus)

    title = None
    if "fell" in outcomes:
        km = (path.get("path_m") or 0.0) / 1000.0
        mins = max((f.get("duration_s") or 0.0) for f in air) / 60.0
        h = fall.get("height_m")
        if km >= 0.5 and mins >= 1.0 and h:
            title = f"Flew {km:.1f} km over {mins:.0f} min, then fell {h:.0f} m"
        elif h:
            title = f"Fell {h:.0f} m"
        if title and cause:
            title += f" — {cause}"
    elif "tip_over" in outcomes:
        f0 = next(f for f in air if f.get("outcome") == "tip_over")
        title = f"Tipped over during a {f0.get('duration_s', 0):.0f} s hop"
        if cause:
            title += f" — {cause}"
    elif "cut_off" in outcomes:
        f0 = next(f for f in air if f.get("outcome") == "cut_off")
        peak = f0.get("peak_agl_m")
        title = "Log ends mid-flight" + (f" at {peak:,.0f} m" if peak else "")
        if cause:
            title += f" — {cause}"
    if title is None:
        if fails:
            title = fails[0].summary
        elif caus:
            title = caus[0].summary
        elif any(f.status == "PASS" for f in findings):
            title = "No faults found — all checks passed"
        else:
            title = "No checks could be evaluated"

    if fails or caus:
        summary = " ".join(f.summary for f in (fails + caus)[:3])
    elif any(f.status == "PASS" for f in findings):
        summary = "All checks passed against the configured limits."
    else:
        summary = "Not enough data in this log."
    return {"verdict": verdict, "title": title, "summary": summary}
