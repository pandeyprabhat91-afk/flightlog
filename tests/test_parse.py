import pytest

from flightlog.core.parse import parse_log


@pytest.mark.slow
def test_parse_00000003_identity_and_utc(corpus_dir):
    p = parse_log(str(corpus_dir / "00000003.BIN"))
    assert p.identity["profile"] == "copter"
    assert p.identity["frame"] == "HEXA/X"
    assert p.identity["firmware"].startswith("ArduCopter V4.7.2")
    assert "CubeOrangePlus" in p.identity["board"]
    assert p.utc_source == "gps"
    assert p.utc_start == "2026-12-10T05:12:14Z"
    assert abs(p.span_s - 3011.45) < 0.5
    assert p.boot_banners == 15 and p.timer_resets == 0
    assert p.params["BATT_LOW_VOLT"] == 45.0
    assert p.counts["EV"] == 402 and p.counts["MODE"] == 23 and p.counts["ERR"] == 463
    assert p.col("GPS", "Lat") is not None
    ev = [e for e in p.events_of("ev") if e["name"] == "ARMED"]
    assert len(ev) == 3 and abs(ev[0]["t"] - 154.3) < 0.2
    mode = [e for e in p.events_of("mode") if e["name"] == "LAND"][0]
    assert abs(mode["t"] - 1724.2) < 0.3
    assert "EKF_FAILSAFE" in mode["text"]
    errs = {(e["raw"]["Subsys"], e["raw"]["ECode"]) for e in p.events_of("err")}
    assert (6, 1) in errs and (12, 1) not in errs
