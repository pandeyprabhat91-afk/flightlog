from __future__ import annotations

from dataclasses import dataclass, field

from ..model import ParsedLog
from ..segments import Segments

STATUSES = ("PASS", "CAUTION", "FAIL", "UNKNOWN")


@dataclass
class Finding:
    id: str
    group: str
    title: str
    status: str
    summary: str
    evidence: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


@dataclass
class Context:
    p: ParsedLog
    seg: Segments
    m: dict
    findings: list[Finding] = field(default_factory=list)

    def param(self, name, default=None):
        v = self.p.params.get(name)
        return default if v is None else v

    @property
    def flights(self) -> list[dict]:
        return [f for f in self.seg.flights if f["kind"] == "flight"]

    def in_flight(self, t: float) -> bool:
        return any(f["start_s"] <= t <= f["end_s"] for f in self.flights)

    def get(self, fid: str) -> Finding | None:
        return next((f for f in self.findings if f.id == fid), None)


def F(fid, group, title, status, summary, evidence=None, **metrics) -> Finding:
    assert status in STATUSES, status
    return Finding(fid, group, title, status, summary, list(evidence or []), dict(metrics))


def run_checks(p: ParsedLog, seg: Segments, m: dict) -> list[Finding]:
    from . import attitude, flight, gps, integrity, power, propulsion, rc, vibration

    ctx = Context(p=p, seg=seg, m=m)
    for mod in (power, gps, rc, vibration, attitude, propulsion, flight, integrity):
        for fn in mod.CHECKS:
            res = fn(ctx)
            if res is None:
                continue
            ctx.findings.extend(res if isinstance(res, list) else [res])
    return ctx.findings
