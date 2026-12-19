from __future__ import annotations

from . import Context, F

G = "rc"


def receiver_present(ctx: Context):
    rc = ctx.m.get("rc", {})
    proto = rc.get("protocol")
    span = rc.get("rcin_span")
    live = span is not None and span >= 5.0
    move = f"{span:.0f} us span" if span is not None else "no RCIN data"
    ev = [f"RC Protocol: {proto}", f"RCIN channel movement: {move}"]
    if proto is None and span is None:
        return F(
            "rc.receiver_present",
            G,
            "RC receiver present",
            "UNKNOWN",
            "RC protocol / RCIN not logged",
            ev,
        )
    if proto in (None, "None") and not live:
        return F(
            "rc.receiver_present",
            G,
            "RC receiver present",
            "FAIL",
            "No RC receiver: RC Protocol: None and RC channels never move",
            ev,
        )
    if proto == "None":
        return F(
            "rc.receiver_present",
            G,
            "RC receiver present",
            "PASS",
            f"RC channels move ({move}) despite the boot banner reading RC Protocol: None",
            ev,
        )
    if live:
        return F(
            "rc.receiver_present",
            G,
            "RC receiver present",
            "PASS",
            f"RC receiver present ({proto}); channels move ({move})",
            ev,
        )
    return F(
        "rc.receiver_present",
        G,
        "RC receiver present",
        "UNKNOWN",
        f"RC protocol logged ({proto}) but RC channels are not logged — live link unconfirmed",
        ev,
    )


def valid_input(ctx: Context):
    rc = ctx.m.get("rc", {})
    pct = rc.get("rci2_valid_pct")
    if pct is None:
        return F(
            "rc.valid_input",
            G,
            "RC input valid",
            "UNKNOWN",
            "RCI2 flags not logged",
            ["RCI2 missing"],
        )
    ev = [f"RCI2 valid flags on {pct:.0f}% of samples"]
    if pct >= 99.0:
        return F(
            "rc.valid_input",
            G,
            "RC input valid",
            "PASS",
            f"Receiver input valid in {pct:.0f}% of samples",
            ev,
        )
    if pct >= 90.0:
        return F(
            "rc.valid_input",
            G,
            "RC input valid",
            "CAUTION",
            f"Receiver input valid in only {pct:.0f}% of samples",
            ev,
        )
    return F(
        "rc.valid_input",
        G,
        "RC input valid",
        "FAIL",
        f"Receiver input valid in only {pct:.0f}% of samples",
        ev,
    )


def radio_errors(ctx: Context):
    n = ctx.m.get("rc", {}).get("radio_errors", 0)
    if n > 0:
        return F(
            "rc.radio_errors",
            G,
            "Radio link errors",
            "FAIL",
            f"{n} radio error(s) logged",
            [f"ERR RADIO/FAILSAFE_RADIO: {n}"],
        )
    return F(
        "rc.radio_errors",
        G,
        "Radio link errors",
        "PASS",
        "No radio errors logged",
        ["ERR RADIO/FAILSAFE_RADIO: 0"],
    )


def failsafe_config(ctx: Context):
    rc = ctx.m.get("rc", {})
    thr = rc.get("fs_thr_enable")
    gcs = rc.get("fs_gcs_enable")
    if thr is None and gcs is None:
        return F(
            "rc.failsafe_config",
            G,
            "RC failsafe configuration",
            "UNKNOWN",
            "FS_THR_ENABLE / FS_GCS_ENABLE not set",
            ["params missing"],
        )
    ev = [f"FS_THR_ENABLE={thr}, FS_GCS_ENABLE={gcs}"]
    if (thr or 0) == 0 and (gcs or 0) == 0:
        return F(
            "rc.failsafe_config",
            G,
            "RC failsafe configuration",
            "CAUTION",
            "RC failsafe disabled (FS_THR_ENABLE=0) and GCS failsafe disabled — a lost link "
            "would raise no failsafe",
            ev,
        )
    if (thr or 0) == 0:
        return F(
            "rc.failsafe_config",
            G,
            "RC failsafe configuration",
            "CAUTION",
            "RC failsafe disabled (FS_THR_ENABLE=0); only GCS failsafe is enabled",
            ev,
        )
    return F(
        "rc.failsafe_config",
        G,
        "RC failsafe configuration",
        "PASS",
        "RC failsafe enabled (FS_THR_ENABLE != 0)",
        ev,
    )


def link_quality_logged(ctx: Context):
    rc = ctx.m.get("rc", {})
    rssi = rc.get("rssi_type")
    ev = [f"RSSI_TYPE={rssi}"]
    ev.append(f"FS_THR_ENABLE={rc.get('fs_thr_enable')}, FS_GCS_ENABLE={rc.get('fs_gcs_enable')}")
    ev.append(f"camera: CAM1_TYPE={rc.get('cam1_type')}, CAM2_TYPE={rc.get('cam2_type')}")
    ev.append("not logged: RSSI, link quality (LQ), SNR, packet loss, frequency, hopping, Tx power")
    if rssi is None or int(rssi) == 0:
        return F(
            "rc.link_quality_logged",
            G,
            "RC link quality assessment",
            "UNKNOWN",
            "Cannot be determined — link quality is not logged (RSSI_TYPE=0): the log cannot "
            "prove RC jamming resistance",
            ev,
        )
    return F(
        "rc.link_quality_logged",
        G,
        "RC link quality assessment",
        "PASS",
        f"Link quality logging enabled (RSSI_TYPE={int(rssi)})",
        ev,
    )


def jamming_verdict(ctx: Context):
    lq = ctx.get("rc.link_quality_logged")
    if lq is None or lq.status != "PASS":
        return F(
            "rc.jamming_verdict",
            G,
            "RC jamming verdict",
            "UNKNOWN",
            "Cannot be determined — no link-quality data is logged; clean receiver flags do not "
            "prove the link is jam resistant",
            ["no RSSI/LQ records; FS_THR_ENABLE=0 in this log would raise no failsafe on jamming"],
        )
    return F(
        "rc.jamming_verdict",
        G,
        "RC jamming verdict",
        "PASS",
        "No RC link degradation signature in the logged link-quality data",
        ["RSSI/LQ logged"],
    )


CHECKS = [
    receiver_present,
    valid_input,
    radio_errors,
    failsafe_config,
    link_quality_logged,
    jamming_verdict,
]
