from __future__ import annotations

import datetime as _dt
import hashlib
import os
import re
from array import array as _darray

import numpy as np
from pymavlink import mavutil

from .. import enums
from .model import ParsedLog
from .spectrum import SpectrumAccumulator

SELECTED = frozenset(
    {
        "ATT",
        "BARO",
        "BAT",
        "RCOU",
        "MOTB",
        "RCIN",
        "RCI2",
        "VIBE",
        "GPS",
        "GPA",
        "POS",
        "XKF1",
        "XKF4",
        "CTUN",
        "RFND",
        "RTC",
        "MAG",
        "POWR",
        "IMU",
        "CMD",
        "ESC",
    }
)

# Only the fields the analyser actually reads are stored (cuts parse peak memory ~3x).
FIELDS: dict[str, frozenset[str]] = {
    "ATT": frozenset({"Roll", "Pitch", "Yaw"}),
    "BARO": frozenset({"I", "AltAMSL", "Press", "Temp"}),
    "BAT": frozenset({"Inst", "Volt", "VoltR", "Curr", "CurrTot", "RemPct", "Temp", "Res"}),
    "MAG": frozenset({"I", "MagX", "MagY", "MagZ", "OfsX", "OfsY", "OfsZ", "Health"}),
    "POWR": frozenset({"Vcc", "VServo", "Flags"}),
    "IMU": frozenset({"I", "AccX", "AccY", "AccZ", "GyrX", "GyrY", "GyrZ", "T"}),
    "CMD": frozenset(
        {"CTot", "CNum", "CId", "Prm1", "Prm2", "Prm3", "Prm4", "Lat", "Lng", "Alt", "Frame"}
    ),
    "ESC": frozenset({"Instance", "RPM", "Volt", "Curr", "Temp", "MotTemp", "Err"}),
    "RCOU": frozenset(f"C{i}" for i in range(1, 15)),
    "MOTB": frozenset({"LiftMax"}),
    "RCIN": frozenset({"C1", "C2", "C3", "C4"}),
    "RCI2": frozenset({"Flags"}),
    "VIBE": frozenset({"IMU", "VibeX", "VibeY", "VibeZ", "Clip"}),
    "GPS": frozenset(
        {"I", "Status", "NSats", "HDop", "Lat", "Lng", "Alt", "Spd", "VZ", "GWk", "GMS"}
    ),
    "GPA": frozenset({"I", "HAcc", "VAcc"}),
    "POS": frozenset({"Lat", "Lng", "Alt", "RelHomeAlt", "RelOriginAlt"}),
    "XKF1": frozenset({"C", "VD"}),
    "XKF4": frozenset({"SV", "SP", "SH", "SM"}),
    "CTUN": frozenset({"ThO"}),
    "RFND": frozenset({"Dist", "Stat"}),
    "RTC": frozenset({"Epoch"}),
}

_BOOT_RE = re.compile(r"^Ardu\w+ V\d")
_FRAME_RE = re.compile(r"^Frame:\s*(.+)$")
_FAILSAFE_SUBSYS = {5, 6, 8, 9, 17, 26, 29, 31}
_MODESAFE_RSN = {3, 4, 5, 6, 10, 19, 25, 50}

_FRAME_CLASS = {
    0: "UNDEFINED",
    1: "QUAD",
    2: "HEXA",
    3: "OCTA",
    4: "OCTAQUAD",
    5: "Y6",
    6: "HELI",
    7: "TRI",
    8: "SINGLECOPTER",
    9: "COAX",
    10: "BICOPTER",
    11: "HELI_DUAL",
    12: "DODECAHEXA",
    13: "HEXA-H",
    14: "OCTA-H",
    15: "DECA",
    16: "SCRIPTING_MATRIX",
    17: "6DOF",
}
_FRAME_TYPE = {0: "PLUS", 1: "X", 2: "V", 3: "H", 4: "I"}


def _n(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _event(t, kind, code, name, text, severity, raw) -> dict:
    return {
        "t": float(t),
        "kind": kind,
        "code": code,
        "name": name,
        "text": text,
        "severity": severity,
        "raw": raw,
    }


def _msg_severity(text: str) -> str:
    if any(k in text for k in ("Failsafe", "Thrust Loss", "Crash", "EKF variance")):
        return "failsafe"
    if any(k in text for k in ("PreArm", "Glitch", "unhealthy", "low ")):
        return "warn"
    return "info"


def _ev_severity(name: str) -> str:
    if name in ("LOST_GPS", "MOTORS_EMERGENCY_STOPPED"):
        return "warn"
    return "info"


def _mode_severity(rsn: int) -> str:
    return "failsafe" if rsn in _MODESAFE_RSN else "info"


def _err_severity(subsys: int, ecode: int) -> str:
    if ecode == 0:
        return "info"
    if subsys in _FAILSAFE_SUBSYS or (subsys == 12 and ecode == 1):
        return "failsafe"
    return "error"


def _decode_event(t: str, sec: float, d: dict) -> dict | None:
    if t == "MSG":
        text = str(d.get("Message", ""))
        return _event(sec, "msg", "MSG", "MSG", text, _msg_severity(text), d)
    if t == "EV":
        ev_id = int(_n(d.get("Id")))
        name = enums.ev_name(ev_id)
        return _event(sec, "ev", f"EV:{ev_id}", name, name, _ev_severity(name), {"Id": ev_id})
    if t == "ERR":
        subsys = int(_n(d.get("Subsys")))
        ecode = int(_n(d.get("ECode")))
        label = enums.err_label(subsys, ecode)
        return _event(
            sec,
            "err",
            label,
            label,
            label,
            _err_severity(subsys, ecode),
            {"Subsys": subsys, "ECode": ecode},
        )
    if t == "MODE":
        num = int(_n(d.get("ModeNum", d.get("Mode"))))
        rsn = int(_n(d.get("Rsn")))
        name = enums.copter_mode(num)
        return _event(
            sec,
            "mode",
            f"MODE:{num}",
            name,
            f"{name} (reason {enums.mode_reason(rsn)})",
            _mode_severity(rsn),
            {"ModeNum": num, "Rsn": rsn},
        )
    if t == "ARM":
        return _event(sec, "arm", "ARM", "ARM", "ARM", "info", d)
    if t == "VER":
        fws = str(d.get("FWS", ""))
        return _event(sec, "ver", "VER", "VER", fws, "info", {"FWS": fws})
    return None


def _iso(epoch: float) -> str:
    dt = _dt.datetime.fromtimestamp(int(round(epoch)), _dt.UTC)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _derive_utc(columns: dict, span: float):
    gps = columns.get("GPS")
    if gps and len(gps.get("sec", ())):
        st, ns = gps.get("Status"), gps.get("NSats")
        gw, gm = gps.get("GWk"), gps.get("GMS")
        ok = np.isfinite(gps["sec"])
        ginst = gps.get("I")
        if ginst is not None and np.isfinite(ginst).any():
            primary = 0 if (ginst == 0).any() else float(np.nanmin(ginst))
            ok &= ginst == primary
        if gw is not None:
            ok &= np.isfinite(gw) & (gw > 2000)
        if gm is not None:
            ok &= np.isfinite(gm) & (gm > 0)
        if st is not None:
            ok &= np.isfinite(st) & (st >= 3)
        if ns is not None:
            ok &= np.isfinite(ns) & (ns > 0)
        idx = np.flatnonzero(ok)
        if idx.size and gw is not None and gm is not None:
            i = int(idx[0])
            base = _dt.datetime(1980, 1, 6, tzinfo=_dt.UTC) + _dt.timedelta(
                weeks=float(gw[i]), milliseconds=float(gm[i])
            )
            epoch = base.timestamp() - 18.0 - float(gps["sec"][i])
            return _iso(epoch), _iso(epoch + float(span)), "gps"
    rtc = columns.get("RTC")
    if rtc and len(rtc.get("sec", ())) and rtc.get("Epoch") is not None:
        ep = rtc["Epoch"]
        idx = np.flatnonzero(np.isfinite(ep) & (ep > 1e14))
        if idx.size:
            i = int(idx[0])
            epoch = float(ep[i]) / 1e6 - float(rtc["sec"][i])
            return _iso(epoch), _iso(epoch + float(span)), "rtc"
    return None, None, None


def _derive_identity(p: ParsedLog, fws: str | None) -> None:
    firmware = fws or None
    if not firmware:
        for e in p.events:
            if e["kind"] == "msg" and _BOOT_RE.match(e["text"]):
                firmware = e["text"]
                break
    board = None
    seen_chibios = False
    for e in p.events:
        if e["kind"] != "msg":
            continue
        if e["text"].startswith("ChibiOS"):
            seen_chibios = True
            continue
        if seen_chibios:
            board = e["text"]
            break
    frame = None
    for e in p.events:
        if e["kind"] == "msg":
            m = _FRAME_RE.match(e["text"])
            if m:
                frame = m.group(1).strip()
                break
    if not frame:
        fc = p.params.get("FRAME_CLASS")
        ft = p.params.get("FRAME_TYPE")
        cls = _FRAME_CLASS.get(int(fc)) if fc is not None and np.isfinite(fc) else None
        typ = _FRAME_TYPE.get(int(ft)) if ft is not None and np.isfinite(ft) else None
        if cls:
            frame = f"{cls}/{typ}" if typ else cls
    profile = enums.vehicle_profile(firmware)
    vehicle = {
        "copter": "ArduCopter",
        "plane": "ArduPlane",
        "rover": "ArduRover",
        "sub": "ArduSub",
    }.get(profile, "unknown")
    p.identity = {
        "firmware": firmware or "",
        "board": board or "",
        "frame": frame or "",
        "profile": profile,
        "vehicle": vehicle,
    }


def parse_log(path: str, progress=None) -> ParsedLog:
    path = os.fspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    if progress:
        progress("parse", 0.0)
    size = os.path.getsize(path)
    with open(path, "rb") as _fh:
        magic = _fh.read(2)
    if magic != b"\xa3\x95":
        raise ValueError(
            "not an ArduPilot DataFlash .BIN log (bad header — expected the A3 95 DataFlash magic)"
        )
    sha = _sha256(path)
    log = mavutil.mavlink_connection(path, dialect="ardupilotmega")

    cols: dict[str, dict[str, _darray]] = {}
    counts: dict[str, int] = {}
    params: dict[str, float] = {}
    events: list[dict] = []
    spectrum_acc = SpectrumAccumulator()
    first = last = None
    n = 0
    prev_tus = None
    resets = 0
    banners = 0
    fws = None

    while True:
        m = log.recv_match()
        if m is None:
            break
        n += 1
        t = m.get_type()
        counts[t] = counts.get(t, 0) + 1
        ts = getattr(m, "_timestamp", None)
        ts = float(ts) if ts is not None else None
        if ts is not None:
            if first is None:
                first = ts
            last = ts
        if t == "PARM":
            try:
                params[str(m.Name)] = float(m.Value)
            except (TypeError, ValueError):
                pass
            continue
        if t == "ISBH":
            spectrum_acc.head(
                int(getattr(m, "N", 0) or 0),
                {
                    "type": int(getattr(m, "type", 0) or 0),
                    "instance": int(getattr(m, "instance", 0) or 0),
                    "smp_cnt": int(getattr(m, "smp_cnt", 1024) or 1024),
                    "smp_rate": float(getattr(m, "smp_rate", 0.0) or 0.0),
                },
            )
            continue
        if t == "ISBD":
            spectrum_acc.feed(
                int(getattr(m, "N", 0) or 0),
                int(getattr(m, "seqno", 0) or 0),
                m.x,
                m.y,
                m.z,
            )
            continue
        if t not in SELECTED and t not in ("MSG", "EV", "ERR", "MODE", "ARM", "VER"):
            continue
        d = m.to_dict()
        d.pop("mavpackettype", None)
        sec = (ts - first) if (ts is not None and first is not None) else 0.0
        if t == "MSG":
            text = str(d.get("Message", ""))
            if _BOOT_RE.match(text):
                banners += 1
            events.append(_decode_event("MSG", sec, d))
            continue
        if t in ("EV", "ERR", "MODE", "ARM", "VER"):
            ev = _decode_event(t, sec, d)
            if ev is not None:
                events.append(ev)
            if t == "VER":
                fws = str(d.get("FWS") or fws or "")
            continue
        if t not in SELECTED:
            continue
        tus = d.get("TimeUS")
        if isinstance(tus, (int, float)):
            if prev_tus is not None and tus < prev_tus - 1_000_000:
                resets += 1
            prev_tus = tus
        c = cols.get(t)
        if c is None:
            allowed = FIELDS.get(t, frozenset())
            c = cols[t] = {"sec": _darray("d")}
            for k in d:
                if k in allowed:
                    c[k] = _darray("d")
        for k, lst in c.items():
            lst.append(sec if k == "sec" else _n(d.get(k)))
        if progress is not None and n % 200_000 == 0:
            pct = getattr(log, "percent", None)
            if pct is not None:
                progress("parse", float(pct))

    if progress:
        progress("parse", 1.0)
    if n == 0:
        raise ValueError("not an ArduPilot DataFlash .BIN log (no records decoded)")

    columns = {
        t: {k: np.asarray(v, dtype=np.float64) for k, v in c.items()} for t, c in cols.items()
    }
    span = float(last - first) if (first is not None and last is not None) else 0.0

    p = ParsedLog(
        path=path,
        name=os.path.basename(path),
        size=size,
        sha256=sha,
        records=n,
        span_s=span,
        params=params,
        counts=counts,
        columns=columns,
        events=events,
    )
    _derive_identity(p, fws)
    if p.identity.get("profile") != "copter":
        for e in events:
            if e["kind"] == "mode":
                num = e["raw"]["ModeNum"]
                nm = enums.mode_name(p.identity["profile"], num)
                e["name"] = nm
                e["code"] = f"MODE:{num}"
                e["text"] = f"{nm} (reason {enums.mode_reason(e['raw']['Rsn'])})"
    p.utc_start, p.utc_end, p.utc_source = _derive_utc(columns, span)
    p.boot_banners = banners
    p.timer_resets = resets
    p.spectra = spectrum_acc.finish()
    return p
