from __future__ import annotations

import numpy as np

from .. import series
from . import Context, F

G = "integrity"


def _highpass(x: np.ndarray, win: int = 61) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    n = x.size
    if n == 0:
        return x
    valid = np.isfinite(x)
    if valid.sum() < 5:
        return np.zeros(n)
    idx = np.arange(n)
    xf = np.interp(idx, idx[valid], x[valid])
    w = min(win, n if n % 2 == 1 else n - 1)
    if w % 2 == 0:
        w -= 1
    if w < 3:
        return xf - xf.mean()
    half = w // 2
    pad = np.pad(xf, (half, half), mode="edge")
    c = np.cumsum(np.insert(pad, 0, 0.0))
    mean = (c[w:] - c[:-w]) / w
    return xf - mean


def splice(ctx: Context):
    n = ctx.p.boot_banners
    if n > 1:
        return F(
            "integrity.splice",
            G,
            "Recording continuity",
            "CAUTION",
            f"{n} start-up banners in one file — repeated boot banners (timers not reset)",
            [f"boot banners: {n}", f"timer resets: {ctx.p.timer_resets}"],
        )
    return F(
        "integrity.splice",
        G,
        "Recording continuity",
        "PASS",
        "Single start-up banner; no repeated boot sequence",
        [f"boot banners: {n}"],
    )


def timers(ctx: Context):
    r = ctx.p.timer_resets
    if r > 0:
        return F(
            "integrity.timers",
            G,
            "Timer continuity",
            "FAIL",
            f"{r} backward timer jump(s) in the log",
            [f"timer resets: {r}"],
        )
    return F(
        "integrity.timers", G, "Timer continuity", "PASS", "Timers continuous", ["timer resets: 0"]
    )


def gps_alt_source(ctx: Context):
    p = ctx.p
    b = series.baro_amsl(p)
    g = series.gps_fixed_rows(p)
    if b is None or g is None or "Alt" not in g:
        return F(
            "integrity.gps_alt_source",
            G,
            "GPS altitude independence",
            "UNKNOWN",
            "GPS or baro altitude not logged",
            ["BARO/GPS missing"],
        )
    if ctx.flights:
        fl = max(ctx.flights, key=lambda x: x["duration_s"])
        t0, t1 = fl["start_s"], fl["end_s"]
    else:
        t0, t1 = 0.0, p.span_s
    grid = np.arange(t0, t1, 1.0)
    if grid.size < 30:
        return F(
            "integrity.gps_alt_source",
            G,
            "GPS altitude independence",
            "UNKNOWN",
            "Flight too short for the correlation test",
            ["flight window too short"],
        )
    a = series.interp(grid, b[0], b[1])
    c = series.interp(grid, g["sec"], g["Alt"])
    ok = np.isfinite(a) & np.isfinite(c)
    if ok.sum() < 30:
        return F(
            "integrity.gps_alt_source",
            G,
            "GPS altitude independence",
            "UNKNOWN",
            "Not enough overlapped samples",
            [f"samples: {int(ok.sum())}"],
        )
    a = series.interp(grid, grid[ok], a[ok])
    c = series.interp(grid, grid[ok], c[ok])
    ra, rc = _highpass(a, 11), _highpass(c, 11)
    if np.std(ra) < 1e-9 or np.std(rc) < 1e-9:
        return F(
            "integrity.gps_alt_source",
            G,
            "GPS altitude independence",
            "UNKNOWN",
            "Altitude series are flat; test not meaningful",
            ["flat series"],
        )
    r = float(np.corrcoef(ra, rc)[0, 1])
    ev = [
        f"detrended (10 s high-pass) noise correlation r = {r:+.2f} over the longest flight",
        "copied altitude would give r ~ 1.0",
    ]
    if r >= 0.95:
        return F(
            "integrity.gps_alt_source",
            G,
            "GPS altitude independence",
            "FAIL",
            f"GPS altitude tracks baro noise (r = {r:.2f}) — looks copied",
            ev,
        )
    if r >= 0.8:
        return F(
            "integrity.gps_alt_source",
            G,
            "GPS altitude independence",
            "CAUTION",
            f"GPS and baro altitude noise correlate strongly (r = {r:.2f})",
            ev,
        )
    return F(
        "integrity.gps_alt_source",
        G,
        "GPS altitude independence",
        "PASS",
        f"GPS altitude noise independent of baro (r = {r:.2f})",
        ev,
    )


def voltage_sag(ctx: Context):
    p = ctx.p
    if not p.has("BAT") or p.col("BAT", "Volt") is None or not ctx.flights:
        return F(
            "integrity.voltage_sag",
            G,
            "Voltage sag vs throttle",
            "UNKNOWN",
            "Voltage or throttle not available",
            ["BAT missing or no flight"],
        )
    bi = p.col("BAT", "Inst")
    mask = (bi == 0) if bi is not None and (bi == 0).any() else np.ones(len(p.sec("BAT")), bool)
    bsec = p.sec("BAT")[mask]
    volt = p.col("BAT", "Volt")[mask]
    thr = None
    tsec = None
    if p.has("CTUN") and p.col("CTUN", "ThO") is not None:
        tsec, thr = p.sec("CTUN"), p.col("CTUN", "ThO")
    else:
        mp = series.motor_pct(p)
        if mp is not None:
            tsec, thr = mp
    if thr is None:
        return F(
            "integrity.voltage_sag",
            G,
            "Voltage sag vs throttle",
            "UNKNOWN",
            "Throttle not logged",
            ["CTUN.ThO / RCOU missing"],
        )
    segs = []
    for f in ctx.flights:
        grid = np.arange(f["start_s"], f["end_s"], 1.0)
        if grid.size >= 10:
            segs.append(grid)
    if not segs:
        return F(
            "integrity.voltage_sag",
            G,
            "Voltage sag vs throttle",
            "UNKNOWN",
            "Flights too short",
            ["short flights"],
        )
    grid = np.concatenate(segs)
    v = series.interp(grid, bsec, volt)
    t = series.interp(grid, tsec, thr)
    ok = np.isfinite(v) & np.isfinite(t)
    if ok.sum() < 30:
        return F(
            "integrity.voltage_sag",
            G,
            "Voltage sag vs throttle",
            "UNKNOWN",
            "Not enough overlapped samples",
            [f"samples: {int(ok.sum())}"],
        )
    if float(np.nanstd(t[ok])) < 2.0:
        return F(
            "integrity.voltage_sag",
            G,
            "Voltage sag vs throttle",
            "UNKNOWN",
            "Throttle barely varied — sag correlation not meaningful",
            [f"throttle std {float(np.nanstd(t[ok])):.2f}"],
        )
    dv = np.diff(v[ok])
    dt = np.diff(t[ok])
    if np.std(dv) < 1e-9 or np.std(dt) < 1e-9:
        return F(
            "integrity.voltage_sag",
            G,
            "Voltage sag vs throttle",
            "UNKNOWN",
            "Flat voltage/throttle",
            ["flat series"],
        )
    r = float(np.corrcoef(dv, dt)[0, 1])
    ev = [
        f"1 Hz first-difference correlation: r = {r:+.2f}",
        f"throttle std {float(np.nanstd(t[ok])):.1f}",
        "a real loaded pack sags when throttle rises (r negative)",
    ]
    if r <= -0.5:
        return F(
            "integrity.voltage_sag",
            G,
            "Voltage sag vs throttle",
            "PASS",
            f"Voltage sags with throttle (r = {r:.2f}) — real loaded pack behaviour",
            ev,
        )
    if r <= -0.2:
        return F(
            "integrity.voltage_sag",
            G,
            "Voltage sag vs throttle",
            "CAUTION",
            f"Weak voltage-throttle sag correlation (r = {r:.2f})",
            ev,
        )
    return F(
        "integrity.voltage_sag",
        G,
        "Voltage sag vs throttle",
        "FAIL",
        f"No voltage sag with throttle (r = {r:+.2f})",
        ev,
    )


def climb_feasible(ctx: Context):
    p = ctx.p
    agl = series.best_agl(p)
    if agl is None or not p.has("MOTB") or p.col("MOTB", "LiftMax") is None:
        return F(
            "integrity.climb_feasible",
            G,
            "Climb feasibility",
            "UNKNOWN",
            "Lift margin data (MOTB) or altitude not logged",
            ["MOTB / AGL missing"],
        )
    sec, a, src = agl
    high = (a >= 1500.0) & np.isfinite(sec)
    if not ctx.flights:
        high &= False
    if not high.any():
        return F(
            "integrity.climb_feasible",
            G,
            "Climb feasibility",
            "PASS",
            "No high-altitude climb to test (peak below 1,500 m AGL)",
            [f"peak AGL {float(np.nanmax(a)):.0f} m"],
        )
    msec = p.sec("MOTB")
    lm = series.interp(sec[high], msec, p.col("MOTB", "LiftMax"))
    lm = lm[np.isfinite(lm)]
    if lm.size < 10:
        return F(
            "integrity.climb_feasible",
            G,
            "Climb feasibility",
            "UNKNOWN",
            "Not enough lift-margin samples at altitude",
            [f"samples: {lm.size}"],
        )
    med = float(np.median(lm))
    ev = [
        f"peak AGL {float(np.nanmax(a)):.0f} m (source {src})",
        f"MOTB.LiftMax median {med:.2f} above 1,500 m (samples {lm.size})",
    ]
    if med < 0.6:
        return F(
            "integrity.climb_feasible",
            G,
            "Climb feasibility",
            "FAIL",
            f"Recorded climb is not credible: lift margin collapsed to {med:.2f} while the "
            "aircraft kept climbing",
            ev,
        )
    return F(
        "integrity.climb_feasible",
        G,
        "Climb feasibility",
        "PASS",
        f"Climb feasible: lift margin stayed at {med:.2f} at altitude",
        ev,
    )


CHECKS = [splice, timers, gps_alt_source, voltage_sag, climb_feasible]
