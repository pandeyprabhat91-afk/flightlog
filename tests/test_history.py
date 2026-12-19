from flightlog import history


def _analysis(aid="0123456789abcdef", name="x.BIN"):
    return {
        "id": aid,
        "file": {
            "name": name,
            "size": 10,
            "analysed_at": "2026-12-18T00:00:00Z",
            "source_path": "x",
        },
        "headline": {"verdict": "FAIL", "title": "something", "summary": ""},
    }


def test_history_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    e = history.add(_analysis())
    assert e["id"] == "0123456789abcdef" and e["verdict"] == "FAIL"
    assert history.list_entries()[0]["name"] == "x.BIN"
    assert history.get("0123456789abcdef")["headline"]["title"] == "something"
    assert history.delete("0123456789abcdef") is True
    assert history.get("0123456789abcdef") is None
    assert history.get("../../etc/passwd") is None
    assert history.delete("nope") is False


def test_history_lru_max(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTLOG_HOME", str(tmp_path))
    for i in range(25):
        history.add(_analysis(f"{i:016x}"))
    entries = history.list_entries()
    assert len(entries) == history.MAX_ENTRIES
    assert entries[0]["id"] == f"{24:016x}"
    assert history.get(f"{0:016x}") is None
