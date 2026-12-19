import numpy as np
import pytest
from conftest import make_log

from flightlog.core import segments as sg


def ev(t, name):
    return {
        "t": t,
        "kind": "ev",
        "name": name,
        "code": "",
        "text": name,
        "severity": "info",
        "raw": {},
    }


def test_armed_windows_from_events():
    p = make_log(events=[ev(10, "ARMED"), ev(50, "DISARMED"), ev(60, "AUTO_ARMED")], span_s=100.0)
    wins = sg.armed_windows(p)
    assert [(w["start_s"], w["end_s"], w["open_at_end"]) for w in wins] == [
        (10, 50, False),
        (60, 100, True),
    ]


def test_inferred_windows_from_motor():
    sec = np.arange(0, 20, 0.2)
    c1 = np.full(sec.size, 1000.0)
    c1[(sec >= 5) & (sec <= 10)] = 1500.0
    p = make_log(columns={"RCOU": {"sec": sec, "C1": c1}})
    wins = sg.armed_windows(p)
    assert len(wins) == 1
    assert abs(wins[0]["start_s"] - 5.0) < 1.0
    assert abs(wins[0]["end_s"] - 10.5) < 1.5
    assert wins[0]["armed_source"] == "inferred"


def test_detect_liftoff():
    sec = np.arange(20, dtype=float)
    agl = np.array([0, 0, 0, 0, 2, 3, 4, 5] + [5] * 12, dtype=float)
    assert sg.detect_liftoff(sec, agl) == 4.0


def test_detect_fall_interval():
    sec = np.arange(0, 20, 0.5)
    vs = np.zeros(sec.size)
    vs[(sec >= 5) & (sec < 9)] = 5.0
    res = sg.detect_fall(sec, vs)
    assert res is not None
    st, en = res
    assert abs(st - 5.0) <= 0.5
    assert 9.0 <= en <= 10.5


def test_detect_fall_none_for_short_dip():
    sec = np.arange(0, 10, 0.5)
    vs = np.zeros(sec.size)
    vs[4] = 6.0
    assert sg.detect_fall(sec, vs) is None


@pytest.mark.slow
def test_segments_00000001(parsed_logs):
    p = parsed_logs("00000001.BIN")
    seg = sg.segment(p)
    assert len(seg.armed_windows) == 1
    w = seg.armed_windows[0]
    assert abs(w["start_s"] - 2.95) < 0.3 and abs(w["end_s"] - 17387.3) < 1.0
    fl = [f for f in seg.flights if f["kind"] == "flight"]
    assert len(fl) == 1
    f = fl[0]
    assert f["outcome"] == "fell"
    assert abs(f["start_s"] - 7.4) < 4.0
    assert abs(f["end_s"] - 3381.0) < 2.0
    assert any(g["kind"] == "rest-after-impact" for g in seg.ground_periods)
    assert not any(m["kind"] == "crash_disarm" for m in seg.markers)


@pytest.mark.slow
def test_segments_00000003(parsed_logs):
    p = parsed_logs("00000003.BIN")
    seg = sg.segment(p)
    wins = [
        (round(w["start_s"], 1), round(w["end_s"], 1), w["open_at_end"]) for w in seg.armed_windows
    ]
    assert wins[:3] == [(4.6, 103.9, False), (154.3, 164.3, False), (172.2, 528.2, False)]
    assert wins[3][2] is True and wins[3][1] == pytest.approx(p.span_s, abs=0.1)
    kinds = [f["kind"] for f in seg.flights]
    assert kinds == ["flight", "bench", "flight", "flight"]
    f1, f3, f4 = [f for f in seg.flights if f["kind"] == "flight"]
    assert f1["outcome"] == "landed"
    assert f3["outcome"] == "landed"
    assert abs(f3["start_s"] - 174.4) < 8.0 and abs(f3["end_s"] - 528.2) < 1.0
    assert f4["outcome"] == "cut_off" and abs(f4["end_s"] - p.span_s) < 1.0


@pytest.mark.slow
def test_segments_2026_11_07_logs(parsed_logs):
    p1 = parsed_logs("2026-11-07 12-16-30.bin")
    s1 = sg.segment(p1)
    assert [(round(w["start_s"], 1), round(w["end_s"], 1)) for w in s1.armed_windows] == [
        (398.0, 436.2),
        (556.4, 582.6),
    ]
    assert [f["kind"] for f in s1.flights] == ["bench", "bench"]

    p2 = parsed_logs("2026-11-07 14-05-07.bin")
    s2 = sg.segment(p2)
    assert [(round(w["start_s"], 1), round(w["end_s"], 1)) for w in s2.armed_windows] == [
        (3.2, 113.1)
    ]
    assert [f["kind"] for f in s2.flights] == ["flight"]
    assert s2.flights[0]["outcome"] == "landed"

    p3 = parsed_logs("2026-11-07 15-09-51.bin")
    s3 = sg.segment(p3)
    assert [(round(w["start_s"], 1), round(w["end_s"], 1)) for w in s3.armed_windows] == [
        (11.3, 122.2),
        (346.9, 377.4),
    ]
    assert [f["outcome"] for f in s3.flights] == ["landed", "tip_over"]
    assert s3.flights[1]["end_s"] == pytest.approx(377.4, abs=0.5)


def _descent_log(with_vibe):
    sec = np.arange(0.0, 41.0, 1.0)
    agl = np.interp(sec, [0, 3, 10, 20, 24, 40], [0, 0, 14, 20, 0, 0])
    vd = -np.gradient(agl, sec)
    cols = {
        "BARO": {"sec": sec, "I": np.zeros_like(sec), "AltAMSL": 100.0 + agl},
        "XKF1": {"sec": sec, "C": np.zeros_like(sec), "VD": vd},
    }
    if with_vibe:
        cols["VIBE"] = {
            "sec": np.array([23.5, 24.0, 24.5]),
            "IMU": np.zeros(3),
            "VibeZ": np.array([10.0, 60.0, 8.0]),
        }
    events = [
        {
            "t": 0.5,
            "kind": "ev",
            "name": "ARMED",
            "code": "EV:10",
            "text": "ARMED",
            "severity": "info",
            "raw": {"Id": 10},
        },
        {
            "t": 40.0,
            "kind": "ev",
            "name": "DISARMED",
            "code": "EV:11",
            "text": "DISARMED",
            "severity": "info",
            "raw": {"Id": 11},
        },
    ]
    return make_log(columns=cols, span_s=41.0, events=events)


def test_controlled_fast_descent_is_not_fell():
    seg = sg.segment(_descent_log(False))
    fl = [f for f in seg.flights if f["kind"] == "flight"]
    assert len(fl) == 1 and fl[0]["outcome"] == "landed"


def test_fall_with_vibe_spike_is_fell():
    seg = sg.segment(_descent_log(True))
    fl = [f for f in seg.flights if f["kind"] == "flight"]
    assert len(fl) == 1 and fl[0]["outcome"] == "fell"
    assert any(m["kind"] == "impact" for m in seg.markers)
