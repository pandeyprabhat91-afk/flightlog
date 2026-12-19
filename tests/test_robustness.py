import numpy as np
from conftest import make_log

from flightlog.core import metrics as mt
from flightlog.core import segments as sg
from flightlog.core import series
from flightlog.core import verdict as vd
from flightlog.core.checks import run_checks
from flightlog.core.segments import Segments

STATUSES = ("PASS", "CAUTION", "FAIL", "UNKNOWN")


def test_empty_log_runs_all_checks_without_crashing():
    p = make_log(span_s=0.0)
    seg = Segments()
    res = mt.compute_metrics(p, seg)
    fs = run_checks(p, seg, res["metrics"])
    assert len(fs) > 30
    assert all(f.status in STATUSES for f in fs)
    assert all(f.evidence for f in fs)
    sc = vd.scorecard(fs)
    fx = vd.make_fixes(fs)
    hl = vd.headline(fs, sc, [], res["metrics"])
    assert hl["verdict"] in STATUSES and isinstance(fx, list)
    by = {f.id: f for f in fs}
    assert by["gps.fix_quality"].status == "UNKNOWN"
    assert by["power.voltage_range"].status == "UNKNOWN"
    assert by["vibration.level"].status == "UNKNOWN"


def test_plane_log_analyses_without_crashing():
    ident = {
        "firmware": "ArduPlane V4.7.2",
        "board": "x",
        "frame": "X",
        "profile": "plane",
        "vehicle": "ArduPlane",
    }
    p = make_log(span_s=100.0, identity=ident, params={"FRAME_CLASS": 1})
    seg = sg.segment(p)
    assert seg.flights == []
    res = mt.compute_metrics(p, seg)
    fs = run_checks(p, seg, res["metrics"])
    assert all(f.status in STATUSES for f in fs)


def test_baro_ground_air_start_log_uses_low_water_mark():
    sec = np.arange(0, 200, 1.0)
    alt = np.where(sec < 100, 500.0, 300.0)
    p = make_log(columns={"BARO": {"sec": sec, "I": np.zeros_like(sec), "AltAMSL": alt}})
    g = series.baro_ground_amsl(p)
    assert 295.0 <= g <= 305.0


def test_baro_ground_normal_log_uses_pre_takeoff_median():
    sec = np.arange(0, 60, 1.0)
    alt = np.where(sec < 5, 300.0, 300.0 + (sec - 5) * 10.0)
    p = make_log(columns={"BARO": {"sec": sec, "I": np.zeros_like(sec), "AltAMSL": alt}})
    assert series.baro_ground_amsl(p) == 300.0
