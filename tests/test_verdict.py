from flightlog.core.checks import Finding
from flightlog.core.verdict import GROUPS, headline, make_fixes, scorecard


def _f(fid, group, status, summary="x"):
    return Finding(fid, group, "t", status, summary, ["ev"])


def test_scorecard_aggregation():
    fs = [
        _f("a", "power", "FAIL"),
        _f("b", "power", "PASS"),
        _f("c", "rc", "CAUTION"),
        _f("d", "flight", "PASS"),
        _f("e", "integrity", "UNKNOWN"),
    ]
    sc = {s["group"]: s["status"] for s in scorecard(fs)}
    assert sc["power"] == "FAIL"
    assert sc["rc"] == "CAUTION"
    assert sc["flight"] == "PASS"
    assert sc["integrity"] == "UNKNOWN"
    assert sc["navigation"] == "UNKNOWN"
    assert [g for g, _ in GROUPS] == [s["group"] for s in scorecard(fs)]


def test_fixes_priority_and_generic_fallback():
    fs = [
        _f("power.current_sensor", "power", "FAIL", "Current sensor dead"),
        _f("flight.speed_discipline", "flight", "CAUTION", "Flat out"),
        _f("weird.thing", "rc", "FAIL", "Something odd"),
    ]
    fx = make_fixes(fs)
    assert fx[0]["priority"] == "CRITICAL"
    assert fx[0]["from"] == "power.current_sensor"
    assert [f["priority"] for f in fx] == ["CRITICAL", "HIGH", "MEDIUM"] or fx[-1][
        "priority"
    ] == "MEDIUM"
    assert any(f["from"] == "weird.thing" and f["priority"] == "HIGH" for f in fx)


def test_headline_verdict_precedence():
    fs = [_f("a", "power", "PASS", "ok"), _f("b", "rc", "CAUTION", "weak link")]
    sc = scorecard(fs)
    h = headline(fs, sc, [])
    assert h["verdict"] == "CAUTION"
    assert h["title"] == "weak link"
    fs2 = [_f("a", "power", "FAIL", "dead"), _f("b", "rc", "CAUTION", "weak")]
    h2 = headline(fs2, scorecard(fs2), [])
    assert h2["verdict"] == "FAIL" and h2["title"] == "dead"
    fs3 = [_f("a", "power", "PASS", "ok")]
    assert headline(fs3, scorecard(fs3), [])["verdict"] == "PASS"
