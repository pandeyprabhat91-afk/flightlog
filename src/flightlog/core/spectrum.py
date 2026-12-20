"""Streaming Welch-style accelerometer spectrum from DataFlash batch samples (ISBH/ISBD).

Only type-0 (accelerometer) blocks are accumulated. Each 1024-sample block is Hann-windowed
and periodogram-averaged per IMU instance and axis; memory stays O(bins x instances).
"""

from __future__ import annotations

import numpy as np


class SpectrumAccumulator:
    MAX_HZ = 500.0
    MAX_BINS = 192

    def __init__(self) -> None:
        self._heads: dict[int, dict] = {}
        self._pending: dict[int, dict] = {}
        self._sums: dict[int, dict] = {}
        self._rate: float = 0.0
        self._nfft: int = 0
        self._blocks: int = 0

    def head(self, n: int, head: dict) -> None:
        self._heads[n] = head

    def feed(self, n: int, seqno: int, x, y, z) -> None:
        head = self._heads.get(n)
        if not head or head.get("type") != 0:
            return
        b = self._pending.get(n)
        if b is None:
            b = self._pending[n] = {"head": head, "seq": [], "x": [], "y": [], "z": []}
        b["seq"].append(seqno)
        b["x"].append(np.asarray(x, dtype=float))
        b["y"].append(np.asarray(y, dtype=float))
        b["z"].append(np.asarray(z, dtype=float))
        want = int(head.get("smp_cnt") or 1024)
        if sum(a.size for a in b["x"]) >= want:
            self._flush(n)

    def _flush(self, n: int) -> None:
        b = self._pending.pop(n, None)
        if not b:
            return
        head = b["head"]
        order = np.argsort(b["seq"])
        axes = [np.concatenate([b[k][i] for i in order]) for k in ("x", "y", "z")]
        cnt = int(head.get("smp_cnt") or axes[0].size)
        rate = float(head.get("smp_rate") or 0.0)
        if rate <= 1.0 or cnt < 64:
            return
        axes = [a[:cnt] for a in axes]
        if any(a.size < 64 or not np.isfinite(a).any() or float(np.nanstd(a)) < 1e-9 for a in axes):
            return
        nfft = 1 << int(np.floor(np.log2(min(a.size for a in axes))))
        if nfft < 64:
            return
        window = np.hanning(nfft)
        acc = self._sums.get(int(head.get("instance") or 0))
        if acc is None:
            acc = self._sums[int(head.get("instance") or 0)] = {
                "sum": [np.zeros(nfft // 2 + 1) for _ in range(3)],
                "n": 0,
                "rate": rate,
                "nfft": nfft,
            }
        if acc["nfft"] != nfft:
            return
        for i, a in enumerate(axes):
            seg = a[:nfft]
            seg = (seg - np.nanmean(seg)) * window
            spec = np.abs(np.fft.rfft(seg)) ** 2
            acc["sum"][i] += spec
        acc["n"] += 1
        self._rate = rate
        self._nfft = nfft
        self._blocks += 1

    def finish(self) -> dict:
        if self._blocks == 0 or not self._sums or self._nfft == 0:
            return {}
        nfft = self._nfft
        rate = self._rate
        freqs = np.fft.rfftfreq(nfft, 1.0 / rate)
        max_bin = int(np.searchsorted(freqs, min(self.MAX_HZ, rate * 0.49)))
        if max_bin < 2:
            return {}
        psd: dict[int, list[np.ndarray]] = {}
        peak_val = 0.0
        for inst, acc in sorted(self._sums.items()):
            means = [s / max(acc["n"], 1) for s in acc["sum"]]
            psd[inst] = means
            for m in means:
                v = float(np.nanmax(m[: max_bin + 1]))
                if v > peak_val:
                    peak_val = v
        if peak_val <= 0:
            return {}
        floor = peak_val * 1e-9
        axis_names = ("x", "y", "z")
        peaks: list[dict] = []
        for inst, means in sorted(psd.items()):
            combo = np.maximum.reduce([m[: max_bin + 1] for m in means])
            cand = []
            for k in range(1, len(combo) - 1):
                f = float(freqs[k])
                if f < 10.0:
                    continue
                if combo[k] >= combo[k - 1] and combo[k] >= combo[k + 1]:
                    cand.append((float(combo[k]), k))
            cand.sort(reverse=True)
            for val, k in cand[:3]:
                per_axis = [float(m[k]) for m in means]
                peaks.append(
                    {
                        "instance": inst,
                        "freq_hz": round(float(freqs[k]), 2),
                        "axis": axis_names[int(np.argmax(per_axis))],
                        "rel_db": round(10.0 * float(np.log10(max(val, floor) / peak_val)), 1),
                        "_bin": k,
                    }
                )
        peaks.sort(key=lambda p: (p["instance"], -p["rel_db"]))
        base_idx = np.flatnonzero(np.arange(len(freqs)) <= max_bin)
        if base_idx.size > self.MAX_BINS:
            base_idx = base_idx[np.linspace(0, base_idx.size - 1, self.MAX_BINS).astype(int)]
        extra = [p["_bin"] for p in peaks[:9]]
        idx = np.unique(np.concatenate([base_idx, np.asarray(extra, dtype=int)]))
        freqs_kept = [round(float(freqs[i]), 2) for i in idx]
        series: dict[str, dict[str, list[float]]] = {}
        for inst, means in sorted(psd.items()):
            axes_db = []
            for m in means:
                vals = np.maximum(m[idx], floor)
                axes_db.append(np.round(10.0 * np.log10(vals / peak_val), 2).tolist())
            series[str(inst)] = {"x": axes_db[0], "y": axes_db[1], "z": axes_db[2]}
        for p in peaks:
            p.pop("_bin", None)
        return {
            "blocks": self._blocks,
            "sample_rate_hz": round(float(rate), 1),
            "freq_hz": freqs_kept,
            "series": series,
            "peaks": peaks[:9],
        }
