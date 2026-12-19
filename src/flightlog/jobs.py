from __future__ import annotations

import secrets
import threading
from pathlib import Path

from . import history
from .core.pipeline import analyse_file

_STAGES = ("parse", "segments", "metrics", "checks", "report")
_ORDER = {s: i for i, s in enumerate(_STAGES)}


class Job:
    def __init__(self, jid: str, name: str):
        self.id = jid
        self.name = name
        self.stage = "queued"
        self.pct = 0.0
        self.done = False
        self.error: str | None = None
        self.analysis_id: str | None = None

    def to_dict(self) -> dict:
        return {
            "job_id": self.id,
            "name": self.name,
            "stage": self.stage,
            "pct": round(self.pct, 3),
            "done": self.done,
            "error": self.error,
            "id": self.analysis_id,
        }


JOBS: dict[str, Job] = {}
_LOCK = threading.Lock()


def submit(path: str, name: str) -> Job:
    job = Job(secrets.token_hex(8), name)
    with _LOCK:
        JOBS[job.id] = job
    t = threading.Thread(target=_run, args=(job, path), daemon=True)
    t.start()
    return job


def get(jid: str) -> Job | None:
    return JOBS.get(jid)


def _run(job: Job, path: str) -> None:
    def progress(stage: str, pct: float) -> None:
        try:
            idx = _ORDER.get(stage, 0)
            job.stage = stage
            frac = max(0.0, min(1.0, float(pct)))
            job.pct = min(1.0, (idx + frac) / len(_STAGES))
        except (TypeError, ValueError):
            pass

    try:
        analysis = analyse_file(path, progress=progress)
        history.add(analysis)
        job.analysis_id = analysis["id"]
        job.stage = "report"
        job.pct = 1.0
        job.done = True
    except Exception as e:  # noqa: BLE001
        job.error = f"{type(e).__name__}: {e}"
        job.done = True
    finally:
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:
            pass
