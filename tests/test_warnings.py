from conftest import make_log

from flightlog.core import metrics as mt
from flightlog.core.segments import Segments


def test_warnings_flag_multi_boot_open_window_and_missing_sensors():
    p = make_log(span_s=100.0, boot_banners=3, timer_resets=1)
    seg = Segments()
    seg.armed_windows = [{"start_s": 0.0, "end_s": 100.0, "open_at_end": True}]
    seg.flights = [
        {
            "n": 1,
            "kind": "flight",
            "label": "Flight 1",
            "start_s": 10.0,
            "end_s": 90.0,
            "duration_s": 80.0,
            "window": [0.0, 100.0],
            "outcome": "cut_off",
        }
    ]
    w = " | ".join(mt.compute_metrics(p, seg)["warnings"])
    assert "boot banners" in w and "timer reset" in w
    assert "open (log may be cut off)" in w
    assert "GPS not logged" in w and "battery not logged" in w


def test_warnings_flag_bench_only_log():
    p = make_log(span_s=20.0)
    seg = Segments()
    seg.armed_windows = [{"start_s": 1.0, "end_s": 10.0, "open_at_end": False}]
    seg.flights = [
        {
            "n": None,
            "kind": "bench",
            "label": "Bench run 1",
            "start_s": 1.0,
            "end_s": 10.0,
            "duration_s": 9.0,
            "window": [1.0, 10.0],
            "outcome": "bench",
        }
    ]
    ws = mt.compute_metrics(p, seg)["warnings"]
    assert any("No airborne flight" in x for x in ws)
