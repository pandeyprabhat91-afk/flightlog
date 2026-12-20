from __future__ import annotations

import numpy as np

from . import series
from . import thresholds as T
from .model import ParsedLog
from .segments import Segments, detect_fall

FLIGHT_OUTCOMES = {"landed", "fell", "tip_over", "cut_off"}


def _in_windows(t: np.ndarray, windows: list[tuple[float, float]]) -> np.ndarray:
    m = np.zeros(len(t), dtype=bool)
    for a, b in windows:
        m |= (t >= a) & (t <= b)
    return m


def longest_constant(sec, vals) -> dict | None:
    """Longest run (duration ≥ 5 s) of a finite, constant value."""
    sec = np.asarray(sec, dtype=float)
    vals = np.asarray(vals, dtype=float)
    ok = np.isfinite(vals) & np.isfinite(sec)
    if ok.sum() < 2:
        return None
    sec, vals = sec[ok], vals[ok]
    order = np.argsort(sec)
    sec, vals = sec[order], vals[order]
    cuts = np.flatnonzero(np.diff(vals) != 0) + 1
    starts = np.r_[0, cuts]
    ends = np.r_[cuts, len(vals)]
    best = None
    for i0, i1 in zip(starts, ends, strict=False):
        dur = sec[i1 - 1] - sec[i0]
        if dur >= 5.0 and (best is None or dur > best["dur"]):
            best = {
                "value": float(vals[i0]),
                "t0": float(sec[i0]),
                "t1": float(sec[i1 - 1]),
                "dur": float(dur),
            }
    return best


def _dedupe(raw: list[tuple[float, str]], dt: float = 1.5) -> list[dict]:
    raw = sorted(raw, key=lambda x: x[0])
    out: list[dict] = []
    for t, text in raw:
        if out and t - out[-1]["t"] < dt:
            continue
        out.append({"t": float(t), "text": text})
    return out


def _runs(flags: np.ndarray, sec: np.ndarray, max_gap: float = 1.0) -> list[tuple[int, int]]:
    """Index runs of True, splitting where sample gaps exceed max_gap."""
    idx = np.flatnonzero(flags)
    if idx.size == 0:
        return []
    runs = []
    start = prev = int(idx[0])
    for k in idx[1:]:
        k = int(k)
        if sec[k] - sec[prev] <= max_gap:
            prev = k
        else:
            runs.append((start, prev))
            start = prev = k
    runs.append((start, prev))
    return runs


def _gps_metrics(p: ParsedLog, seg: Segments, warnings: list[str]) -> dict:
    out: dict = {"receivers": [], "primary_changes": 0, "glitch_msgs": 0, "innovation": None}
    if not p.has("GPS"):
        return out
    st_all = p.col("GPS", "Status")
    inst = p.col("GPS", "I")
    pos = p.columns.get("POS") if p.has("POS") else None
    instances = (
        sorted({int(v) for v in np.unique(inst[np.isfinite(inst)])}) if inst is not None else [0]
    )
    if pos is not None and "Lat" in pos and len(pos["Lat"]):
        lat0 = float(np.radians(np.nanmean(pos["Lat"])))
    else:
        lat0 = 0.0

    def _gap_to_pos(sec_r, lat_r, lng_r):
        if pos is None or "Lat" not in pos:
            return np.full(len(sec_r), np.nan)
        ps = pos["sec"]
        o = np.argsort(ps)
        ps, plat, plng = ps[o], pos["Lat"][o], pos["Lng"][o]
        i = np.searchsorted(ps, sec_r)
        i = np.clip(i, 1, max(len(ps) - 1, 1))
        left, right = i - 1, np.minimum(i, len(ps) - 1)
        use_left = np.abs(sec_r - ps[left]) <= np.abs(ps[right] - sec_r)
        j = np.where(use_left, left, right)
        dsec = np.abs(ps[j] - sec_r)
        dn = (lat_r - plat[j]) * 111320.0
        de = (lng_r - plng[j]) * 111320.0 * np.cos(lat0)
        gap = np.hypot(dn, de)
        gap[dsec > 0.6] = np.nan
        return gap

    for i in instances:
        mask = (inst == i) if inst is not None else np.ones(len(st_all), dtype=bool)
        sec = p.sec("GPS")[mask]
        st = st_all[mask] if st_all is not None else np.full(len(sec), np.nan)
        ns = p.col("GPS", "NSats")
        ns = ns[mask] if ns is not None else np.full(len(sec), np.nan)
        hd = p.col("GPS", "HDop")
        hd = hd[mask] if hd is not None else np.full(len(sec), np.nan)
        lat = p.col("GPS", "Lat")[mask]
        lng = p.col("GPS", "Lng")[mask]
        gw = p.col("GPS", "GWk")
        gw = gw[mask] if gw is not None else None

        fixed = np.isfinite(st) & (st >= 3) & np.isfinite(ns) & (ns > 0)
        n = len(sec)
        rec: dict = {"i": int(i), "samples": int(n)}
        rec["fix_pct"] = float(100.0 * fixed.mean()) if n else None
        if fixed.any():
            rec["sats_min"] = int(np.nanmin(ns[fixed]))
            rec["sats_max"] = int(np.nanmax(ns[fixed]))
            hdv = hd[fixed & np.isfinite(hd) & (hd >= 0) & (hd < 90)]
            rec["hdop_min"] = float(hdv.min()) if hdv.size else None
            rec["hdop_max"] = float(hdv.max()) if hdv.size else None
        else:
            rec["sats_min"] = rec["sats_max"] = rec["hdop_min"] = rec["hdop_max"] = None

        # HAcc/VAcc from GPA (same instance id)
        hacc = vacc = None
        if p.has("GPA") and p.col("GPA", "HAcc") is not None:
            gi = p.col("GPA", "I")
            gm = (gi == i) if gi is not None else np.ones(len(p.sec("GPA")), dtype=bool)
            ha = p.col("GPA", "HAcc")[gm]
            va = p.col("GPA", "VAcc")[gm]
            ha = ha[np.isfinite(ha) & (ha < 100)]
            va = va[np.isfinite(va) & (va < 100)]
            hacc = float(ha.max()) if ha.size else None
            vacc = float(va.max()) if va.size else None
        rec["hacc_max"], rec["vacc_max"] = hacc, vacc

        # lost-fix runs
        bad = ~fixed
        runs = []
        for i0, i1 in _runs(bad, sec):
            dur = float(sec[i1] - sec[i0])
            if dur >= 0.4:
                runs.append({"t0": float(sec[i0]), "t1": float(sec[i1]), "dur": dur})
        rec["lost_fix_runs"] = runs
        rec["lost_fix_s"] = float(sum(r["dur"] for r in runs))

        # jumps vs EKF POS: primary uses valid fixes only; a secondary receiver any valid position
        primary = i == instances[0]
        if primary:
            base = fixed
        else:
            base = np.isfinite(lat) & np.isfinite(lng) & (np.abs(lat) > 0.5) & (np.abs(lng) > 0.5)
        jumps = []
        if base.any() and pos is not None:
            gap = _gap_to_pos(sec[base], lat[base], lng[base])
            sfix = sec[base]
            big = np.isfinite(gap) & (gap > T.GPS_JUMP_M)
            for i0, i1 in _runs(big, sfix, max_gap=2.0):
                seg_gap = gap[i0 : i1 + 1]
                jumps.append(
                    {
                        "t0": float(sfix[i0]),
                        "t1": float(sfix[i1]),
                        "dur": float(sfix[i1] - sfix[i0]),
                        "max_gap_m": float(np.nanmax(seg_gap)),
                    }
                )
        rec["jumps"] = jumps
        rec["gw_valid"] = bool(gw is not None and np.isfinite(gw).any() and np.nanmax(gw) > 2000)
        out["receivers"].append(rec)

    out["primary_changes"] = sum(
        1 for e in p.events if e["kind"] == "ev" and e["name"] == "GPS_PRIMARY_CHANGED"
    )
    out["glitch_msgs"] = sum(
        1 for e in p.events if e["kind"] == "msg" and "GPS Glitch" in e["text"]
    )

    # EKF innovation test ratios (XKF4) — max over armed windows, outliers > 10 flagged
    if p.has("XKF4"):
        xsec = p.sec("XKF4")
        wins = [(w["start_s"], w["end_s"]) for w in seg.armed_windows] or [(0.0, p.span_s)]
        mwin = _in_windows(xsec, wins)
        inn: dict = {}
        outliers = 0
        for key, col in (("sv", "SV"), ("sp", "SP"), ("sh", "SH"), ("sm", "SM")):
            arr = p.col("XKF4", col)
            if arr is None:
                inn[key] = None
                continue
            v = arr[mwin & np.isfinite(arr)]
            if v.size:
                ratio = v / 1.0
                outliers += int(np.sum(ratio > 10.0))
                vv = ratio[ratio <= 10.0]
                inn[key] = float(vv.max()) if vv.size else None
            else:
                inn[key] = None
        inn["outliers"] = outliers
        out["innovation"] = inn
    return out


def _rc_metrics(p: ParsedLog) -> dict:
    proto = None
    for e in p.events:
        if e["kind"] == "msg" and e["text"].startswith("RC Protocol:"):
            proto = e["text"].split(":", 1)[1].strip()
            break
    rci2 = None
    if p.has("RCI2") and p.col("RCI2", "Flags") is not None:
        fl = p.col("RCI2", "Flags")
        fl = fl[np.isfinite(fl)]
        rci2 = float(100.0 * np.mean(fl == 1.0)) if fl.size else None
    radio_err = sum(1 for e in p.events if e["kind"] == "err" and e["raw"].get("Subsys") in (2, 5))
    span = None
    if p.has("RCIN"):
        spans = []
        for c in ("C1", "C2", "C3", "C4"):
            arr = p.col("RCIN", c)
            if arr is not None and np.isfinite(arr).any():
                spans.append(float(np.nanmax(arr) - np.nanmin(arr)))
        span = max(spans) if spans else None

    def pv(name):
        v = p.params.get(name)
        return int(v) if v is not None and np.isfinite(v) else None

    return {
        "protocol": proto,
        "rci2_valid_pct": rci2,
        "radio_errors": int(radio_err),
        "fs_thr_enable": pv("FS_THR_ENABLE"),
        "fs_gcs_enable": pv("FS_GCS_ENABLE"),
        "rssi_type": pv("RSSI_TYPE"),
        "cam1_type": pv("CAM1_TYPE"),
        "cam2_type": pv("CAM2_TYPE"),
        "rcin_span": span,
        "rcin_samples": int(len(p.sec("RCIN"))) if p.has("RCIN") else 0,
    }


def _collect_warnings(p: ParsedLog, seg: Segments) -> list[str]:
    w: list[str] = []
    if p.boot_banners > 1:
        w.append(
            f"{p.boot_banners} boot banners in one file (repeated start-up banners; "
            "timers continuous)"
        )
    if p.timer_resets:
        w.append(f"{p.timer_resets} timer reset(s) — the log contains restarts")
    air = [f for f in seg.flights if f["kind"] == "flight"]
    if not air and seg.flights:
        w.append("No airborne flight found — bench / ground motor runs only")
    if seg.armed_windows and seg.armed_windows[-1].get("open_at_end"):
        w.append("Recording ends with an armed window still open (log may be cut off)")
    for label, mtype in (
        ("GPS", "GPS"),
        ("barometer", "BARO"),
        ("battery", "BAT"),
        ("attitude", "ATT"),
        ("vibration (VIBE)", "VIBE"),
    ):
        if not p.has(mtype):
            w.append(f"{label} not logged — related checks are limited")
    if p.has("GPS"):
        st = p.col("GPS", "Status")
        if st is None or not np.isfinite(st).any() or not bool((st >= 3).any()):
            w.append("GPS logged but no valid fix found")
    if not p.utc_start:
        w.append("UTC time unavailable (no GPS week/time or RTC)")
    lid = series.lidar_baseline(p)
    if lid is not None:
        w.append(f"Lidar AGL uses the at-rest baseline offset ({lid:.2f} m)")
    return w


def _environment_metrics(p: ParsedLog) -> dict:
    out: dict = {}
    if not p.has("BARO"):
        return out
    press = p.col("BARO", "Press")
    temp = p.col("BARO", "Temp")
    pmed = None
    if press is not None:
        v = np.asarray(press, dtype=float)
        v = v[np.isfinite(v) & (v > 10000.0) & (v < 115000.0)]
        if v.size:
            pmed = float(np.median(v))
            out["pressure_pa"] = round(pmed, 1)
            out["pressure_altitude_m"] = round(
                44330.77 * (1.0 - (pmed / 101325.0) ** (1.0 / 5.25588)), 1
            )
    tmed = None
    if temp is not None:
        v = np.asarray(temp, dtype=float)
        v = v[np.isfinite(v) & (v > -40.0) & (v < 90.0)]
        if v.size:
            tmed = float(np.median(v))
            out["board_temp_c"] = round(tmed, 1)
    if pmed is not None and tmed is not None:
        rho = pmed / (287.058 * (tmed + 273.15))
        out["density_altitude_m"] = round(44330.77 * (1.0 - (rho / 1.225) ** (1.0 / 4.25588)), 1)
        out["note"] = (
            "Barometer temperature is the board sensor, typically warmer than ambient air."
        )
    return out


def compute_metrics(p: ParsedLog, seg: Segments) -> dict:
    warnings = _collect_warnings(p, seg)
    air = [f for f in seg.flights if f["kind"] == "flight"]
    flight_wins = [(f["start_s"], f["end_s"]) for f in air] or [(0.0, p.span_s)]
    stable_wins = []
    for f in air:
        e = f["end_s"]
        if f["outcome"] in ("fell", "tip_over"):
            e = max(f["start_s"], e - T.STABLE_TAIL_S)
        stable_wins.append((f["start_s"], e))
    if not stable_wins:
        stable_wins = flight_wins
    m: dict = {}

    # ---------- site & path ----------
    g = series.gps_fixed_rows(p)
    site: dict = {"lat": None, "lng": None, "ground_amsl_m": series.baro_ground_amsl(p)}
    path_metrics: dict = {
        "path_m": None,
        "max_out_m": None,
        "max_speed_ms": None,
        "cruise_speed_ms": None,
        "peak_agl_m": None,
    }
    if g is not None and len(g["sec"]):
        lat0, lng0 = float(g["Lat"][0]), float(g["Lng"][0])
        site["lat"], site["lng"] = lat0, lng0
        sec = g["sec"]
        msk = _in_windows(sec, flight_wins)
        if msk.sum() < 10:
            msk = np.ones(len(sec), dtype=bool)
        n = (g["Lat"][msk] - lat0) * 111320.0
        e = (g["Lng"][msk] - lng0) * 111320.0 * np.cos(np.radians(lat0))
        step = np.hypot(np.diff(n), np.diff(e)) if len(n) > 1 else np.array([])
        path_metrics["path_m"] = float(np.nansum(step[step < 80.0])) if step.size else 0.0
        path_metrics["max_out_m"] = float(np.nanmax(np.hypot(n, e))) if len(n) else None
        spd = g["Spd"][msk]
        if np.isfinite(spd).any():
            path_metrics["max_speed_ms"] = float(np.nanmax(spd))
            cr = spd[np.isfinite(spd) & (spd > 2.0)]
            path_metrics["cruise_speed_ms"] = float(np.nanmedian(cr)) if cr.size else None
    agl = series.best_agl(p)
    if agl is not None and len(agl[0]):
        am = _in_windows(agl[0], flight_wins)
        vals = agl[1][am] if am.any() else agl[1]
        path_metrics["peak_agl_m"] = float(np.nanmax(vals)) if len(vals) else None
    m["site"] = site
    m["path"] = path_metrics

    # ---------- battery ----------
    B: dict = {"pack_instance": None, "monitor": None, "fs_voltsrc": None, "monitored": None}
    if p.has("BAT") and p.col("BAT", "Volt") is not None:
        bi = p.col("BAT", "Inst")
        inst = (
            0
            if (bi is not None and (bi == 0).any())
            else (int(np.nanmin(bi)) if bi is not None else 0)
        )
        bmask = (bi == inst) if bi is not None else np.ones(len(p.sec("BAT")), dtype=bool)
        bsec = p.sec("BAT")[bmask]
        o = np.argsort(bsec)
        bsec = bsec[o]
        volt = p.col("BAT", "Volt")[bmask][o]
        voltr = p.col("BAT", "VoltR")[bmask][o] if p.col("BAT", "VoltR") is not None else None
        curr = p.col("BAT", "Curr")[bmask][o] if p.col("BAT", "Curr") is not None else None
        ctot = p.col("BAT", "CurrTot")[bmask][o] if p.col("BAT", "CurrTot") is not None else None
        remp = p.col("BAT", "RemPct")[bmask][o] if p.col("BAT", "RemPct") is not None else None
        B["pack_instance"] = int(inst)

        def pv(n):
            v = p.params.get(n)
            return int(v) if v is not None and np.isfinite(v) else None

        B["monitor"] = pv("BATT_MONITOR")
        B["fs_voltsrc"] = pv("BATT_FS_VOLTSRC")
        fv = volt[np.isfinite(volt)]
        B["volt_start"] = float(fv[0]) if fv.size else None
        B["volt_min"] = float(fv.min()) if fv.size else None
        B["volt_end"] = float(fv[-1]) if fv.size else None
        fm = _in_windows(bsec, flight_wins)
        fvol = volt[fm & np.isfinite(volt)]
        B["volt_min_airborne"] = float(fvol.min()) if fvol.size else None
        if curr is not None and np.isfinite(curr).any():
            cf = curr[np.isfinite(curr)]
            B["current_mean"] = float(cf.mean())
            B["current_max"] = float(cf.max())
            B["has_current"] = True
        else:
            B["current_mean"] = B["current_max"] = None
            B["has_current"] = False
        if ctot is not None and np.isfinite(ctot).any():
            ct = ctot[np.isfinite(ctot)]
            B["mah"] = float(ct.max())
        else:
            B["mah"] = None
        if remp is not None:
            rv = remp[np.isfinite(remp) & (remp <= 100.0)]
            B["rem_pct_min"] = float(rv.min()) if rv.size else None
            B["rem_pct_max"] = float(rv.max()) if rv.size else None
        else:
            B["rem_pct_min"] = B["rem_pct_max"] = None
        if voltr is not None and np.isfinite(voltr).any() and np.nanmax(voltr) > 1.0:
            B["voltR_plateau"] = longest_constant(bsec, voltr)
        else:
            B["voltR_plateau"] = None

        fsv = B["fs_voltsrc"] or 0
        use_rest = (
            fsv == 1 and voltr is not None and np.isfinite(voltr).any() and np.nanmax(voltr) > 1.0
        )
        mon = voltr if use_rest else volt
        B["monitored"] = "resting" if use_rest else "measured"
        low = p.params.get("BATT_LOW_VOLT")
        crt = p.params.get("BATT_CRT_VOLT")
        runs_low = []
        if low is not None and np.isfinite(low) and low > 0:
            for i0, i1 in series.runs_below(mon, float(low)):
                dur = float(bsec[i1] - bsec[i0])
                if dur >= 0.5:
                    runs_low.append({"t0": float(bsec[i0]), "t1": float(bsec[i1]), "dur": dur})
        B["runs_below_low"] = runs_low
        runs_crt = []
        if crt is not None and np.isfinite(crt) and crt > 0:
            for i0, i1 in series.runs_below(mon, float(crt)):
                dur = float(bsec[i1] - bsec[i0])
                if dur >= 0.5:
                    runs_crt.append({"t0": float(bsec[i0]), "t1": float(bsec[i1]), "dur": dur})
        B["runs_below_crt"] = runs_crt

        raw_fs: list[tuple[float, str]] = []
        for e in p.events:
            if e["kind"] == "err" and e["raw"].get("Subsys") == 6 and e["raw"].get("ECode") == 1:
                raw_fs.append((e["t"], "ERR FS_BATT:1"))
            elif e["kind"] == "msg" and (
                "Battery Failsafe" in e["text"]
                or "Battery 1 is critical" in e["text"]
                or "Battery 1 is low" in e["text"]
            ):
                raw_fs.append((e["t"], e["text"]))
        fs_events = _dedupe(raw_fs)
        for ev in fs_events:
            if any(f["start_s"] <= ev["t"] <= f["end_s"] for f in air):
                ev["phase"] = "airborne"
            elif air and ev["t"] > air[-1]["end_s"]:
                ev["phase"] = "post-impact"
            else:
                ev["phase"] = "ground"
        B["failsafe_events"] = fs_events
        B["current_support"] = B["monitor"] not in (3, 2)  # 3 = voltage-only
        markers = seg.markers
        imp = [mk["t"] for mk in markers if mk["kind"] == "impact"]
        B["volt_at_impact"] = None
        if imp:
            j = int(np.argmin(np.abs(bsec - imp[0])))
            B["volt_at_impact"] = float(volt[j]) if np.isfinite(volt[j]) else None
    else:
        B.update(
            {
                "volt_start": None,
                "volt_min": None,
                "volt_end": None,
                "volt_min_airborne": None,
                "current_mean": None,
                "current_max": None,
                "has_current": False,
                "mah": None,
                "rem_pct_min": None,
                "rem_pct_max": None,
                "voltR_plateau": None,
                "runs_below_low": [],
                "runs_below_crt": [],
                "failsafe_events": [],
                "volt_at_impact": None,
                "current_support": False,
            }
        )
    m["battery"] = B

    # ---------- motors ----------
    M: dict = {
        "channels": [],
        "cruise_pct": None,
        "final_pct": [],
        "mean_pct": None,
        "saturation_s": 0.0,
        "thrust_loss_msgs": 0,
        "motor_tests": 0,
        "imbalance_cruise": None,
        "imbalance_final": None,
    }
    mp = series.motor_pct_matrix(p)
    if mp is not None:
        msec, mat = mp
        chans = series.motor_channels(p)
        M["channels"] = chans
        dt = float(np.median(np.diff(msec))) if len(msec) > 1 else 0.1
        fmask = _in_windows(msec, flight_wins)
        mean_pct = np.nanmean(mat, axis=1)
        if fmask.any():
            M["mean_pct"] = float(np.nanmean(mean_pct[fmask]))
        M["saturation_s"] = float(np.sum(fmask & (np.nanmax(mat, axis=1) >= 90.0)) * dt)
        # cruise: flight samples excluding the last 60 s of each flight
        cruise_mask = fmask.copy()
        for _a, b in flight_wins:
            cruise_mask &= ~((msec >= b - 60.0) & (msec <= b))
        if cruise_mask.any():
            M["cruise_pct"] = float(np.nanmean(mean_pct[cruise_mask]))
            cm = np.nanmean(mat[cruise_mask], axis=0)
            M["imbalance_cruise"] = float(np.nanmax(cm) - np.nanmin(cm))
        ref_win = flight_wins[-1] if air else None
        if ref_win is not None:
            end = ref_win[1]
            tail = (msec >= end - 10.0) & (msec <= end)
            if tail.any():
                fin = np.nanmean(mat[tail], axis=0)
                M["final_pct"] = [float(x) for x in fin]
                M["imbalance_final"] = float(np.nanmax(fin) - np.nanmin(fin))
    M["thrust_loss_msgs"] = sum(
        1 for e in p.events if e["kind"] == "msg" and "Potential Thrust Loss" in e["text"]
    )
    M["motor_tests"] = sum(
        1 for e in p.events if e["kind"] == "msg" and "starting motor test" in e["text"]
    )
    m["motors"] = M

    # ---------- vibration ----------
    V: dict = {
        "per_imu": {},
        "peak_z": {},
        "peak_t": None,
        "clip_first": {},
        "clip_last": {},
        "clip_delta": {},
        "clip_at_impact": {},
        "clip_pre_impact": {},
        "max_flight_z": {},
    }
    if p.has("VIBE") and p.col("VIBE", "IMU") is not None:
        vsec = p.sec("VIBE")
        imus = p.col("VIBE", "IMU")
        vz_all = p.col("VIBE", "VibeZ")
        if vz_all is not None and np.isfinite(vz_all).any():
            k = int(np.nanargmax(vz_all))
            V["peak_t"] = float(vsec[k])
        imp_t = [mk["t"] for mk in seg.markers if mk["kind"] == "impact"]
        imp = imp_t[0] if imp_t else None
        for iv in np.unique(imus[np.isfinite(imus)]):
            im = int(iv)
            mask = imus == im
            key = str(im)
            d: dict = {}
            for axis in ("X", "Y", "Z"):
                arr = p.col("VIBE", f"Vibe{axis}")
                if arr is not None:
                    vv = arr[mask]
                    vv = vv[np.isfinite(vv)]
                    d[f"mean_{axis.lower()}"] = float(vv.mean()) if vv.size else None
                    if axis == "Z":
                        d["max_z"] = float(vv.max()) if vv.size else None
            V["per_imu"][key] = d
            if d.get("max_z") is not None:
                V["peak_z"][key] = d["max_z"]
            clip = p.col("VIBE", "Clip")
            if clip is not None:
                cv = clip[mask]
                cv = cv[np.isfinite(cv)]
                if cv.size:
                    V["clip_first"][key] = int(cv[0])
                    V["clip_last"][key] = int(cv[-1])
                    V["clip_delta"][key] = int(cv[-1] - cv[0])
                    if imp is not None:
                        after = mask & (vsec > imp) & np.isfinite(clip)
                        V["clip_at_impact"][key] = int(clip[after][-1]) if after.any() else None
            if vz_all is not None:
                fm = _in_windows(vsec[mask], stable_wins) & np.isfinite(vz_all[mask])
                if imp is not None:
                    fm &= ~((vsec[mask] >= imp - 1.5) & (vsec[mask] <= imp + 1.5))
                V["max_flight_z"][key] = float(vz_all[mask][fm].max()) if fm.any() else None
            if clip is not None and imp is not None:
                pre = mask & (vsec < imp - 0.5) & np.isfinite(clip)
                V["clip_pre_impact"][key] = int(clip[pre][-1]) if pre.any() else None
    m["vibe"] = V

    # ---------- attitude ----------
    A: dict = {"flight": None, "rest": None}
    if p.has("ATT") and p.col("ATT", "Roll") is not None:
        asec = p.sec("ATT")
        roll = p.col("ATT", "Roll")
        pitch = p.col("ATT", "Pitch")
        yaw = p.col("ATT", "Yaw")
        fm = _in_windows(asec, stable_wins) & np.isfinite(roll) & np.isfinite(pitch)
        if fm.any():
            A["flight"] = {
                "roll_mean": float(np.nanmean(roll[fm])),
                "pitch_mean": float(np.nanmean(pitch[fm])),
                "roll_std": float(np.nanstd(roll[fm])),
                "pitch_std": float(np.nanstd(pitch[fm])),
                "yaw_mean": float(np.nanmean(yaw[fm])) if yaw is not None else None,
                "yaw_std": float(np.nanstd(yaw[fm])) if yaw is not None else None,
                "tilt_max": float(np.nanmax(np.hypot(roll[fm], pitch[fm]))),
            }
        if air:
            t_rest = air[-1]["end_s"] + 10.0
        else:
            t_rest = float(asec[-1]) - max(5.0, 0.05 * p.span_s) if len(asec) else None
        if t_rest is not None:
            rm = (asec >= t_rest) & np.isfinite(roll) & np.isfinite(pitch)
            if rm.any():
                tilt = np.hypot(roll[rm], pitch[rm])
                A["rest"] = {
                    "roll": float(np.nanmean(roll[rm])),
                    "pitch": float(np.nanmean(pitch[rm])),
                    "yaw": float(np.nanmean(yaw[rm])) if yaw is not None else None,
                    "std": float(np.nanstd(tilt)),
                    "t0": float(asec[rm][0]),
                }
    m["attitude"] = A

    # ---------- GPS / RC / EKF ----------
    m["gps"] = _gps_metrics(p, seg, warnings)
    m["rc"] = _rc_metrics(p)
    m["ekf"] = {
        "lane_switches": sum(
            1 for e in p.events if e["kind"] == "msg" and "lane switch" in e["text"]
        ),
        "failsafe_events": sum(
            1
            for e in p.events
            if (e["kind"] == "err" and e["raw"].get("Subsys") == 17 and e["raw"].get("ECode") != 0)
            or (e["kind"] == "mode" and e["raw"].get("Rsn") == 6)
        ),
    }

    # ---------- fall / impact ----------
    F = None
    IMP = None
    vs = series.vertical_speed(p)
    fall = detect_fall(*vs) if vs is not None else None
    fell_flights = [f for f in air if f["outcome"] == "fell"]
    if fall is not None and fell_flights:
        fl = fell_flights[0]
        f0, f1 = fall
        if fl["start_s"] - 1.0 <= f0 <= fl["end_s"] + 1.0:
            vsec, vval = vs
            vm = (vsec >= f0) & (vsec <= min(f1, fl["end_s"] + 2.0)) & np.isfinite(vval)
            h0 = h1 = None
            if agl is not None:
                s, a, _ = agl
                h0 = float(series.interp([f0], s, a)[0])
                h1 = float(series.interp([fl["end_s"]], s, a)[0])
            F = {
                "start": float(f0),
                "end": float(f1),
                "height_m": (h0 - h1) if (h0 is not None and h1 is not None) else None,
                "duration_s": float(fl["end_s"] - f0),
                "mean_vs": float(np.nanmean(vval[vm])) if vm.any() else None,
                "max_vs": float(np.nanmax(vval[vm])) if vm.any() else None,
            }
            ip = [
                mk["t"]
                for mk in seg.markers
                if mk["kind"] == "impact" and abs(mk["t"] - fl["end_s"]) < 2.0
            ]
            if ip:
                peak = None
                if p.has("VIBE") and p.col("VIBE", "VibeZ") is not None:
                    z = p.col("VIBE", "VibeZ")
                    zs = p.sec("VIBE")
                    zz = z[(zs >= ip[0] - 0.5) & (zs <= ip[0] + 0.5)]
                    if np.isfinite(zz).any():
                        peak = float(np.nanmax(zz))
                IMP = {"t": float(ip[0]), "vibe_peak": peak}
    m["fall"] = F
    m["impact"] = IMP
    m["lidar"] = {"baseline_m": series.lidar_baseline(p)}
    m["environment"] = _environment_metrics(p)

    return {"metrics": m, "markers": seg.markers, "warnings": warnings}
