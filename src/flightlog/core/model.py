from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class ParsedLog:
    path: str
    name: str
    size: int
    sha256: str
    records: int
    span_s: float
    params: dict[str, float] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)
    columns: dict[str, dict[str, np.ndarray]] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)
    identity: dict = field(default_factory=dict)
    utc_start: str | None = None
    utc_end: str | None = None
    utc_source: str | None = None
    boot_banners: int = 0
    timer_resets: int = 0
    spectra: dict = field(default_factory=dict)

    def col(self, mtype: str, fld: str) -> np.ndarray | None:
        return self.columns.get(mtype, {}).get(fld)

    def sec(self, mtype: str) -> np.ndarray | None:
        return self.col(mtype, "sec")

    def has(self, mtype: str) -> bool:
        arr = self.columns.get(mtype, {}).get("sec")
        return arr is not None and len(arr) > 0

    def events_of(self, kind: str) -> list[dict]:
        return [e for e in self.events if e.get("kind") == kind]
