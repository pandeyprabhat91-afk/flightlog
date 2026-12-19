import pytest

from flightlog.core import metrics as mt
from flightlog.core import segments as sg
from flightlog.core import verdict as vd
from flightlog.core.checks import run_checks


def _run(p):
    seg = sg.segment(p)
    m = mt.compute_metrics(p, seg)["metrics"]
    fs = run_checks(p, seg, m)
    sc = vd.scorecard(fs)
    return seg, m, fs, sc, vd.make_fixes(fs), vd.headline(fs, sc, seg.flights, m)


def _by_id(fs):
    d = {}
    for f in fs:
        d.setdefault(f.id, []).append(f)
    return d


@pytest.mark.slow
def test_golden_00000001(parsed_logs):
    seg, m, fs, sc, fixes, hl = _run(parsed_logs("00000001.BIN"))
    d = _by_id(fs)
    assert hl["verdict"] == "FAIL"
    assert "fell" in hl["title"] and "battery safety net" in hl["title"]
    status = {s["group"]: s["status"] for s in sc}
    assert status["power"] == "FAIL" and status["flight"] == "FAIL" and status["attitude"] == "FAIL"
    assert d["power.sag_compensation"][0].status == "FAIL"
    assert d["power.current_sensor"][0].status == "FAIL"
    assert d["power.failsafe_fired"][0].status != "FAIL"
    assert d["attitude.ending"][0].status == "FAIL"
    assert d["rc.link_quality_logged"][0].status == "UNKNOWN"
    assert "51.10" in " ".join(d["power.sag_compensation"][0].evidence)
    assert any(f["from"] == "power.sag_compensation" and f["priority"] == "CRITICAL" for f in fixes)


@pytest.mark.slow
def test_golden_00000003(parsed_logs):
    seg, m, fs, sc, fixes, hl = _run(parsed_logs("00000003.BIN"))
    d = _by_id(fs)
    assert hl["verdict"] == "FAIL"
    for cid in (
        "gps.loss",
        "gps.second_receiver",
        "gps.position_consistency",
        "gps.jamming_signature",
        "ekf.failsafe",
        "integrity.climb_feasible",
        "vibration.clipping",
        "flight.completion",
    ):
        assert d[cid][0].status == "FAIL", cid
    assert d["power.failsafe_fired"][0].status == "PASS"
    ev = " ".join(d["gps.second_receiver"][0].evidence)
    assert "1723.3" in ev and "329" in ev
    outcomes = [f["outcome"] for f in seg.flights if f["kind"] == "flight"]
    assert outcomes == ["landed", "landed", "cut_off"]


@pytest.mark.slow
def test_golden_2026_11_07_log1(parsed_logs):
    seg, m, fs, sc, fixes, hl = _run(parsed_logs("2026-11-07 12-16-30.bin"))
    d = _by_id(fs)
    assert hl["verdict"] == "CAUTION"
    assert not [f for f in fs if f.status == "FAIL"]
    assert d["propulsion.thrust_loss"][0].status == "PASS"
    assert d["rc.link_quality_logged"][0].status == "UNKNOWN"
    assert not [f for f in seg.flights if f["kind"] == "flight"]


@pytest.mark.slow
def test_golden_2026_11_07_log2(parsed_logs):
    seg, m, fs, sc, fixes, hl = _run(parsed_logs("2026-11-07 14-05-07.bin"))
    d = _by_id(fs)
    assert hl["verdict"] == "FAIL"
    assert d["propulsion.thrust_loss"][0].status == "FAIL"
    assert d["power.failsafe_fired"][0].status == "PASS"
    assert d["integrity.splice"][0].status == "CAUTION"


@pytest.mark.slow
def test_golden_2026_11_07_log3(parsed_logs):
    seg, m, fs, sc, fixes, hl = _run(parsed_logs("2026-11-07 15-09-51.bin"))
    d = _by_id(fs)
    assert hl["verdict"] == "FAIL"
    assert "Tipped over" in hl["title"]
    assert d["attitude.ending"][0].status == "FAIL"
    assert d["vibration.clipping"][0].status == "FAIL"
    assert d["rc.link_quality_logged"][0].status == "UNKNOWN"
    assert any(f["outcome"] == "tip_over" for f in seg.flights)
    assert any(f.status == "FAIL" for f in d["flight.outcome"])
