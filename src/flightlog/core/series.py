from __future__ import annotations

import numpy as np

from .model import ParsedLog


def interp(sec_out, sec_in, val_in) -> np.ndarray:
    sec_out = np.asarray(sec_out, dtype=float)
    sec_in = np.asarray(sec_in, dtype=float)
    val_in = np.asarray(val_in, dtype=float)
    ok = np.isfinite(sec_in) & np.isfinite(val_in)
    if not ok.any():
        return np.full(sec_out.shape, np.nan)
    order = np.argsort(sec_in[ok])
    return np.interp(sec_out, sec_in[ok][order], val_in[ok][order])


def smooth(x, win_samples) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    if x.size == 0 or win_samples <= 1:
        return np.asarray(x, dtype=float).copy()
    w = min(int(win_samples) | 1, x.size)
    if w % 2 == 0:
        w -= 1
    if w <= 1:
        return x.copy()
    half = w // 2
    valid = np.isfinite(x)
    pv = np.pad(np.where(valid, x, 0.0), (half, half), mode="edge")
    pm = np.pad(valid.astype(float), (half, half), mode="edge")
    cv = np.cumsum(np.insert(pv, 0, 0.0))
    cm = np.cumsum(np.insert(pm, 0, 0.0))
    sv = cv[w:] - cv[:-w]
    sm = cm[w:] - cm[:-w]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(sm > 0, sv / np.where(sm > 0, sm, 1.0), np.nan)


def runs_below(values, threshold) -> list[tuple[int, int]]:
    """Contiguous index runs where values < threshold (NaN counts as not below)."""
    v = np.asarray(values, dtype=float)
    below = np.isfinite(v) & (v < threshold)
    runs: list[tuple[int, int]] = []
    i = 0
    n = len(v)
    while i < n:
        if below[i]:
            j = i
            while j + 1 < n and below[j + 1]:
                j += 1
            runs.append((i, j))
            i = j + 1
        else:
            i += 1
    return runs


def _rfnd(p: ParsedLog):
    if not p.has("RFND"):
        return None
    d = p.col("RFND", "Dist")
    if d is None:
        return None
    stat = p.col("RFND", "Stat")
    sec = p.sec("RFND")
    ok = np.isfinite(d) & (d < 50)
    if stat is not None:
        ok &= stat == 4
    if not ok.any():
        return None
    return sec, d, ok


def lidar_baseline(p: ParsedLog) -> float | None:
    r = _rfnd(p)
    if r is None:
        return None
    _, d, ok = r
    return float(np.nanmin(d[ok]))


def lidar_agl(p: ParsedLog):
    r = _rfnd(p)
    if r is None:
        return None
    sec, d, ok = r
    base = float(np.nanmin(d[ok]))
    agl = np.maximum(d[ok] - base, 0.0)
    return sec[ok], agl


def baro_amsl(p: ParsedLog):
    if not p.has("BARO"):
        return None
    sec = p.sec("BARO")
    alt = p.col("BARO", "AltAMSL")
    inst = p.col("BARO", "I")
    if alt is None or sec is None:
        return None
    ok = np.isfinite(alt) & np.isfinite(sec)
    if inst is not None:
        ok &= inst == 0
    if not ok.any():
        return None
    return sec[ok], alt[ok]


def baro_ground_amsl(p: ParsedLog) -> float | None:
    """Ground AMSL = median of the pre-takeoff samples when they agree with the low-water
    mark; for logs that start airborne fall back to the 10th percentile of the whole log."""
    b = baro_amsl(p)
    if b is None:
        return None
    sec, alt = b
    if not np.isfinite(alt).any():
        return None
    low = float(np.nanpercentile(alt, 10))
    m = sec <= 5.0
    if m.sum() >= 3:
        early = float(np.nanmedian(alt[m]))
        if early <= low + 20.0:
            return early
    return low


def baro_agl(p: ParsedLog):
    b = baro_amsl(p)
    if b is None:
        return None
    gnd = baro_ground_amsl(p)
    if gnd is None:
        return None
    sec, alt = b
    return sec, alt - gnd


def best_agl(p: ParsedLog):
    lid = lidar_agl(p)
    if lid is not None and len(lid[0]) > 0:
        return lid[0], lid[1], "lidar"
    bar = baro_agl(p)
    if bar is not None and len(bar[0]) > 0:
        return bar[0], bar[1], "baro"
    return None


def primary_gps_instance(p: ParsedLog) -> int | None:
    inst = p.col("GPS", "I")
    if inst is None or len(inst) == 0:
        return None
    vals = np.unique(inst[np.isfinite(inst)])
    if vals.size == 0:
        return None
    return 0 if 0 in vals else int(vals.min())


def _gps_rows(p: ParsedLog, instance: int | None = None, fixed: bool = False):
    """Return dict of columns filtered to one GPS instance (and optionally a valid fix)."""
    if not p.has("GPS"):
        return None
    inst = p.col("GPS", "I")
    if instance is None:
        instance = primary_gps_instance(p)
    keep = np.ones(len(p.sec("GPS")), dtype=bool)
    if inst is not None and instance is not None:
        keep &= inst == instance
    if fixed:
        st = p.col("GPS", "Status")
        ns = p.col("GPS", "NSats")
        if st is not None:
            keep &= st >= 3
        if ns is not None:
            keep &= ns > 0
    if not keep.any():
        return None
    out = {}
    for k, v in p.columns["GPS"].items():
        out[k] = v[keep]
    return out


def gps_fixed_rows(p: ParsedLog, instance: int | None = None):
    return _gps_rows(p, instance=instance, fixed=True)


def ground_speed(p: ParsedLog):
    r = gps_fixed_rows(p)
    if r is None or "Spd" not in r:
        return None
    ok = np.isfinite(r["sec"]) & np.isfinite(r["Spd"])
    if not ok.any():
        return None
    return r["sec"][ok], r["Spd"][ok]


def vertical_speed(p: ParsedLog):
    """Down-positive vertical speed (m/s): XKF1.VD (core 0) → GPS.VZ → −d(baro AGL)/dt."""
    if p.has("XKF1") and p.col("XKF1", "VD") is not None:
        sec = p.sec("XKF1")
        vd = p.col("XKF1", "VD")
        core = p.col("XKF1", "C")
        ok = np.isfinite(sec) & np.isfinite(vd)
        if core is not None:
            ok &= core == 0
        if ok.any():
            return sec[ok], vd[ok]
    r = gps_fixed_rows(p)
    if r is not None and "VZ" in r:
        ok = np.isfinite(r["sec"]) & np.isfinite(r["VZ"])
        if ok.any():
            return r["sec"][ok], r["VZ"][ok]
    b = baro_agl(p)
    if b is not None and len(b[0]) > 2:
        sec, agl = b
        vs = -np.gradient(agl, np.gradient(sec))
        return sec, vs
    return None


def motor_channels(p: ParsedLog) -> list[str]:
    if not p.has("RCOU"):
        return []
    cols = p.columns["RCOU"]
    ordered = sorted(
        (k for k in cols if k.startswith("C") and k[1:].isdigit()), key=lambda s: int(s[1:])
    )
    n_by_class = {
        1: 4,
        2: 6,
        3: 8,
        4: 8,
        5: 6,
        6: 6,
        7: 3,
        8: 1,
        9: 2,
        10: 2,
        11: 6,
        12: 12,
        13: 6,
        14: 8,
        15: 10,
    }
    fc = p.params.get("FRAME_CLASS")
    n = n_by_class.get(int(fc)) if fc is not None and np.isfinite(fc) else None
    out = []
    for k in ordered:
        v = cols[k]
        if not (np.isfinite(v).any() and np.nanmax(v) > 1050.0):
            continue
        if n is not None:
            if len(out) >= n:
                break
            out.append(k)
        elif float(np.mean(np.asarray(v) > 1050.0)) >= 0.02:
            out.append(k)
    return out


def _pwm_bounds(p: ParsedLog):
    pmin = p.params.get("MOT_PWM_MIN", 1000.0)
    pmax = p.params.get("MOT_PWM_MAX", 2000.0)
    if not np.isfinite(pmin) or pmin <= 0:
        pmin = 1000.0
    if not np.isfinite(pmax) or pmax <= pmin:
        pmax = 2000.0
    return float(pmin), float(pmax)


def motor_pct_matrix(p: ParsedLog):
    chans = motor_channels(p)
    if not chans:
        return None
    sec = p.sec("RCOU")
    mat = np.column_stack([p.col("RCOU", c) for c in chans]).astype(float)
    pmin, pmax = _pwm_bounds(p)
    pct = (mat - pmin) / (pmax - pmin) * 100.0
    return sec, np.clip(pct, 0.0, 100.0)


def motor_pct(p: ParsedLog):
    m = motor_pct_matrix(p)
    if m is None:
        return None
    sec, mat = m
    with np.errstate(invalid="ignore"):
        return sec, np.nanmean(mat, axis=1)
