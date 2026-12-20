from __future__ import annotations

import numpy as np

from . import series
from .model import ParsedLog
from .segments import Segments


def downsample(t, *ys, max_points: int = 1200):
    """Reduce a series to <= max_points while preserving per-bucket min/max (spikes survive)."""
    t = np.asarray(t, dtype=float)
    ys = [np.asarray(y, dtype=float) for y in ys]
    n = t.size
    if n <= max_points:
        return (t, *ys)
    arrs = ys if ys else [t]
    buckets = max(1, (max_points - 2) // (2 * len(arrs)))
    edges = np.linspace(0, n, buckets + 1).astype(int)
    take: set[int] = {0, n - 1}
    for y in arrs:
        for k in range(buckets):
            a, b = int(edges[k]), int(edges[k + 1])
            if b <= a:
                continue
            seg = y[a:b]
            if not np.isfinite(seg).any():
                take.add(a)
                continue
            take.add(a + int(np.nanargmin(seg)))
            take.add(a + int(np.nanargmax(seg)))
    idx = np.array(sorted(take), dtype=int)
    if idx.size > max_points:
        idx = idx[np.linspace(0, idx.size - 1, max_points).astype(int)]
    return (t[idx], *[y[idx] for y in ys])


def _lst(a) -> list:
    out = []
    for v in np.asarray(a, dtype=float):
        out.append(None if not np.isfinite(v) else round(float(v), 4))
    return out


def _line(t, v, max_points: int = 1200) -> dict | None:
    if t is None or v is None:
        return None
    t = np.asarray(t, dtype=float)
    v = np.asarray(v, dtype=float)
    ok = np.isfinite(t) & np.isfinite(v)
    if not ok.any():
        return None
    t, v = t[ok], v[ok]
    o = np.argsort(t)
    t, v = t[o], v[o]
    t2, v2 = downsample(t, v, max_points=max_points)
    return {"t": _lst(t2), "v": _lst(v2)}


def _primary_bat(p: ParsedLog):
    if not p.has("BAT") or p.col("BAT", "Volt") is None:
        return None
    bi = p.col("BAT", "Inst")
    inst = (
        0 if (bi is not None and (bi == 0).any()) else (int(np.nanmin(bi)) if bi is not None else 0)
    )
    mask = (bi == inst) if bi is not None else np.ones(len(p.sec("BAT")), dtype=bool)
    sec = p.sec("BAT")[mask]
    o = np.argsort(sec)
    cols = {k: v[mask][o] for k, v in p.columns["BAT"].items()}
    return sec[o], cols


def build_series(p: ParsedLog, seg: Segments) -> dict:
    out: dict = {
        "t_unit": "s",
        "alt": {},
        "speed": {},
        "voltage": {},
        "current": {},
        "motors": {},
        "vibe": {},
        "att": {},
        "gps": {},
        "rc": {},
    }

    b = series.baro_amsl(p)
    if b is not None:
        out["alt"]["baro_amsl"] = _line(*b)
    g = series.gps_fixed_rows(p)
    if g is not None and "Alt" in g:
        out["alt"]["gps_amsl"] = _line(g["sec"], g["Alt"])
    lid = series.lidar_agl(p)
    if lid is not None:
        out["alt"]["lidar_agl"] = _line(*lid)

    gs = series.ground_speed(p)
    if gs is not None:
        out["speed"]["ground"] = _line(*gs)
    vs = series.vertical_speed(p)
    if vs is not None:
        out["speed"]["vertical"] = _line(*vs)

    bat = _primary_bat(p)
    if bat is not None:
        bsec, bcols = bat
        out["voltage"]["measured"] = _line(bsec, bcols.get("Volt"))
        voltr = bcols.get("VoltR")
        if voltr is not None and np.isfinite(voltr).any() and float(np.nanmax(voltr)) > 0.0:
            out["voltage"]["resting"] = _line(bsec, voltr)
        if "Curr" in bcols:
            out["current"]["amps"] = _line(bsec, bcols.get("Curr"))

    mp = series.motor_pct_matrix(p)
    if mp is not None:
        msec, mat = mp
        out["motors"]["mean"] = _line(msec, np.nanmean(mat, axis=1))
        out["motors"]["min"] = _line(msec, np.nanmin(mat, axis=1))
        out["motors"]["max"] = _line(msec, np.nanmax(mat, axis=1))

    if p.has("VIBE") and p.col("VIBE", "IMU") is not None:
        imus = p.col("VIBE", "IMU")
        vz = p.col("VIBE", "VibeZ")
        if vz is not None:
            for iv in np.unique(imus[np.isfinite(imus)]):
                m = imus == iv
                out["vibe"][f"imu{int(iv)}"] = _line(p.sec("VIBE")[m], vz[m])

    if p.has("ATT") and p.col("ATT", "Roll") is not None:
        asec = p.sec("ATT")
        for key, col in (("roll", "Roll"), ("pitch", "Pitch"), ("yaw", "Yaw")):
            arr = p.col("ATT", col)
            if arr is not None:
                out["att"][key] = _line(asec, arr)

    if p.has("GPS") and p.col("GPS", "NSats") is not None:
        inst = p.col("GPS", "I")
        primary = series.primary_gps_instance(p)
        mask = (
            (inst == primary)
            if inst is not None and primary is not None
            else np.ones(len(p.sec("GPS")), dtype=bool)
        )
        gsec = p.sec("GPS")[mask]
        out["gps"]["nsats"] = _line(gsec, p.col("GPS", "NSats")[mask])
        hd = p.col("GPS", "HDop")
        if hd is not None:
            hdv = hd[mask].copy()
            hdv[hdv > 90] = np.nan
            out["gps"]["hdop"] = _line(gsec, hdv)

    if p.has("RCIN"):
        rsec = p.sec("RCIN")
        for col in ("C1", "C2", "C3", "C4"):
            arr = p.col("RCIN", col)
            if arr is not None and np.isfinite(arr).any():
                out["rc"][col.lower()] = _line(rsec, arr)
    return out
