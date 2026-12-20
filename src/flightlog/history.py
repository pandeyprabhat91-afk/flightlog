from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

MAX_ENTRIES = 20
_ID_RE = re.compile(r"^[0-9a-f]{16}$")


def data_dir() -> Path:
    env = os.environ.get("FLIGHTLOG_HOME")
    if env:
        base = Path(env)
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "FlightLog"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", str(Path.home()))) / "FlightLog"
    else:
        base = Path.home() / ".local" / "share" / "flightlog"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _hist_dir() -> Path:
    d = data_dir() / "history"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index_path() -> Path:
    return _hist_dir() / "index.json"


def _read_index() -> list[dict]:
    try:
        data = json.loads(_index_path().read_text())
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _write_index(entries: list[dict]) -> None:
    _index_path().write_text(json.dumps(entries, indent=1))


def add(analysis: dict) -> dict:
    aid = str(analysis["id"])
    if not _ID_RE.match(aid):
        raise ValueError(f"bad analysis id: {aid!r}")
    (_hist_dir() / f"{aid}.json").write_text(json.dumps(analysis))
    f = analysis.get("file", {})
    hl = analysis.get("headline", {})
    entry = {
        "id": aid,
        "name": f.get("name", ""),
        "size": f.get("size", 0),
        "analysed_at": f.get("analysed_at", ""),
        "verdict": hl.get("verdict", "UNKNOWN"),
        "headline": hl.get("title", ""),
        "source_path": f.get("source_path", ""),
    }
    entries = [e for e in _read_index() if e.get("id") != aid]
    entries.insert(0, entry)
    for old in entries[MAX_ENTRIES:]:
        try:
            (_hist_dir() / f"{old['id']}.json").unlink()
        except OSError:
            pass
    entries = entries[:MAX_ENTRIES]
    _write_index(entries)
    return entry


def get(aid: str) -> dict | None:
    if not aid or not _ID_RE.match(aid):
        return None
    p = _hist_dir() / f"{aid}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def delete(aid: str) -> bool:
    if not aid or not _ID_RE.match(aid):
        return False
    p = _hist_dir() / f"{aid}.json"
    existed = p.exists()
    try:
        p.unlink()
    except OSError:
        pass
    entries = _read_index()
    new = [e for e in entries if e.get("id") != aid]
    if len(new) != len(entries):
        _write_index(new)
        existed = True
    return existed


def list_entries() -> list[dict]:
    return _read_index()


_NOTES_MAX = 20000


def _notes_path(aid: str) -> Path:
    return _hist_dir().parent / "notes" / f"{aid}.txt"


def get_notes(aid: str) -> str:
    if not _ID_RE.match(str(aid)):
        return ""
    try:
        return _notes_path(aid).read_text(encoding="utf-8")
    except OSError:
        return ""


def set_notes(aid: str, text: str) -> str:
    if not _ID_RE.match(str(aid)):
        raise ValueError(f"bad analysis id: {aid!r}")
    clean = str(text or "")[:_NOTES_MAX]
    path = _notes_path(aid)
    try:
        if clean.strip():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(clean, encoding="utf-8")
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass
    return clean
