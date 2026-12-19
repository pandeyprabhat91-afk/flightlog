from conftest import make_log

from flightlog.core.checks import (
    Context,
    attitude,
    flight,
    power,
    propulsion,
    rc,
    vibration,
)
from flightlog.core.segments import Segments


def _flight(n=1, start=0.0, end=100.0, outcome="landed"):
    return {
        "n": n,
        "kind": "flight",
        "label": f"Flight {n}",
        "start_s": start,
        "end_s": end,
        "duration_s": end - start,
        "window": [start, end],
        "outcome": outcome,
        "mode": "LOITER",
    }


def _battery(**kw):
    b = {
        "volt_start": 55.0,
        "volt_min": 20.0,
        "volt_end": 20.0,
        "volt_min_airborne": 22.0,
        "current_mean": 0.02,
        "current_max": 0.05,
        "has_current": True,
        "mah": 23.0,
        "monitor": 4,
        "fs_voltsrc": 1,
        "monitored": "resting",
        "rem_pct_min": 99.0,
        "rem_pct_max": 99.0,
        "runs_below_low": [],
        "runs_below_crt": [],
        "failsafe_events": [],
        "voltR_plateau": {"value": 51.1, "dur": 1800.0, "t0": 1554.0, "t1": 3382.0},
    }
    b.update(kw)
    return b


def _ctx(m=None, flights=None, params=None, findings=None):
    seg = Segments()
    if flights is not None:
        seg.flights = flights
    return Context(p=make_log(params=params or {}), seg=seg, m=m or {}, findings=findings or [])


def test_failsafe_fired_fail_pass_unknown():
    fl = [_flight(1, 0, 100, "fell")]
    b = _battery(runs_below_low=[{"t0": 50.0, "t1": 70.0, "dur": 20.0}])
    c = _ctx({"battery": b}, fl, params={"BATT_LOW_VOLT": 45, "BATT_LOW_TIMER": 10})
    assert power.failsafe_fired(c).status == "FAIL"
    b2 = _battery(
        runs_below_low=[{"t0": 50.0, "t1": 70.0, "dur": 20.0}],
        failsafe_events=[{"t": 69.0, "text": "Battery Failsafe", "phase": "airborne"}],
    )
    c2 = _ctx({"battery": b2}, fl, params={"BATT_LOW_VOLT": 45, "BATT_LOW_TIMER": 10})
    assert power.failsafe_fired(c2).status == "PASS"
    c3 = _ctx({"battery": _battery(volt_min=None)}, fl)
    assert power.failsafe_fired(c3).status == "UNKNOWN"


def test_current_sensor_and_sag():
    c = _ctx({"battery": _battery()})
    assert power.current_sensor(c).status == "FAIL"
    c3 = _ctx({"battery": _battery(monitor=3, has_current=False)})
    assert power.current_sensor(c3).status == "UNKNOWN"
    assert power.sag_compensation(c).status == "FAIL"
    assert "51.10" in " ".join(power.sag_compensation(c).evidence)
    c0 = _ctx({"battery": _battery(fs_voltsrc=0)})
    assert power.sag_compensation(c0).status == "PASS"


def test_critical_action():
    assert power.critical_action(_ctx(params={"BATT_FS_CRT_ACT": 0})).status == "CAUTION"
    assert power.critical_action(_ctx(params={"BATT_FS_CRT_ACT": 1})).status == "PASS"
    assert power.critical_action(_ctx()).status == "UNKNOWN"


def test_rc_link_quality_unknown_and_failsafe_config():
    c = _ctx(
        {
            "rc": {
                "rssi_type": 0,
                "protocol": "SBUS",
                "rcin_span": 400.0,
                "fs_thr_enable": 0,
                "fs_gcs_enable": 0,
                "cam1_type": 0,
                "cam2_type": 0,
            }
        }
    )
    f = rc.link_quality_logged(c)
    assert f.status == "UNKNOWN" and "cannot" in f.summary.lower()
    assert rc.jamming_verdict(c).status == "UNKNOWN"
    assert rc.failsafe_config(c).status == "CAUTION"
    c2 = _ctx({"rc": {"rssi_type": 1, "fs_thr_enable": 1, "fs_gcs_enable": 0}})
    assert rc.link_quality_logged(c2).status == "PASS"
    assert rc.failsafe_config(c2).status == "PASS"


def test_vibration_clipping_delta():
    c = _ctx(
        {"vibe": {"clip_first": {"0": 0}, "clip_last": {"0": 75}, "clip_pre_impact": {"0": 0}}}
    )
    f = vibration.clipping(c)
    assert f.status == "PASS"
    c2 = _ctx({"vibe": {"clip_first": {"0": 0}, "clip_last": {"0": 7034}}})
    assert vibration.clipping(c2).status == "FAIL"
    assert vibration.clipping(_ctx({})).status == "UNKNOWN"


def test_attitude_ending_and_flight_completion():
    c = _ctx(flights=[_flight(1, 0, 100, "tip_over")])
    assert attitude.ending(c).status == "FAIL"
    c2 = _ctx(
        flights=[_flight(1, 0, 100, "landed")],
        m={"attitude": {"rest": {"roll": 1.0, "pitch": -2.0, "yaw": 10.0, "std": 0.05}}},
    )
    assert attitude.ending(c2).status == "PASS"

    class _Seg(Segments):
        pass

    c3 = _ctx(flights=[_flight(1, 0, 100, "cut_off")])
    c3.seg.armed_windows = [{"start_s": 0.0, "end_s": 100.0, "open_at_end": True}]
    assert flight.completion(c3).status == "FAIL"
    c4 = _ctx(flights=[_flight(1, 0, 100, "landed")])
    c4.seg.armed_windows = [{"start_s": 0.0, "end_s": 100.0, "open_at_end": False}]
    assert flight.completion(c4).status == "PASS"


def test_thrust_loss_and_saturation():
    c = _ctx({"motors": {"thrust_loss_msgs": 2, "channels": ["C1"]}})
    assert propulsion.thrust_loss(c).status == "FAIL"
    c0 = _ctx({"motors": {"thrust_loss_msgs": 0, "channels": ["C1"]}})
    assert propulsion.thrust_loss(c0).status == "PASS"
    c2 = _ctx({"motors": {"channels": ["C1"], "saturation_s": 25.0}})
    assert propulsion.saturation(c2).status == "FAIL"
    c3 = _ctx({"motors": {"channels": ["C1"], "saturation_s": 2.0}})
    assert propulsion.saturation(c3).status == "CAUTION"


def test_failsafe_fired_run_running_past_landing():
    fl = [_flight(1, 0, 100, "fell")]
    params = {"BATT_LOW_VOLT": 45, "BATT_LOW_TIMER": 10}
    b = _battery(runs_below_low=[{"t0": 80.0, "t1": 160.0, "dur": 80.0}])
    assert power.failsafe_fired(_ctx({"battery": b}, fl, params=params)).status == "FAIL"
    b2 = _battery(runs_below_low=[{"t0": 120.0, "t1": 160.0, "dur": 40.0}])
    assert power.failsafe_fired(_ctx({"battery": b2}, fl, params=params)).status == "PASS"
    b3 = _battery(runs_below_low=[{"t0": -5.0, "t1": 30.0, "dur": 35.0}])
    assert power.failsafe_fired(_ctx({"battery": b3}, fl, params=params)).status == "FAIL"


def test_voltage_sag_handles_ctun_fraction():
    import numpy as np

    from flightlog.core.checks import integrity as ig

    sec = np.arange(0, 120, 1.0)
    thr = np.where((sec.astype(int) // 5) % 2 == 0, 0.2, 0.8)
    volt = 50.0 - 5.0 * thr
    seg = Segments()
    seg.flights = [_flight(1, 0, 120, "landed")]
    p = make_log(
        columns={
            "BAT": {"sec": sec, "Inst": np.zeros_like(sec), "Volt": volt},
            "CTUN": {"sec": sec, "ThO": thr},
        }
    )
    f = ig.voltage_sag(Context(p=p, seg=seg, m={}))
    assert f.status == "PASS" and "r = -1.00" in f.evidence[0]
    p2 = make_log(
        columns={
            "BAT": {"sec": sec, "Inst": np.zeros_like(sec), "Volt": volt},
            "CTUN": {"sec": sec, "ThO": np.full_like(sec, 0.5)},
        }
    )
    assert ig.voltage_sag(Context(p=p2, seg=seg, m={})).status == "UNKNOWN"


def test_rc_receiver_present_handles_missing_rcin():
    c1 = _ctx({"rc": {"protocol": "SBUS", "rcin_span": None}})
    c2 = _ctx({"rc": {"protocol": "SBUS", "rcin_span": 300.0}})
    c3 = _ctx({"rc": {"protocol": "None", "rcin_span": None}})
    assert rc.receiver_present(c1).status == "UNKNOWN"
    assert rc.receiver_present(c2).status == "PASS"
    assert rc.receiver_present(c3).status == "FAIL"
