import numpy as np
import pytest
from conftest import make_log

from flightlog.core import metrics as mt
from flightlog.core import segments as sg


def ev(t, name, kind="ev"):
    return {
        "t": float(t),
        "kind": kind,
        "name": name,
        "code": name,
        "text": name,
        "severity": "info",
        "raw": {},
    }


def test_longest_constant():
    sec = np.arange(0, 20, 0.5)
    v = np.where((sec >= 5) & (sec < 15), 51.1, sec * 0.1 + 40.0)
    res = mt.longest_constant(sec, v)
    assert res is not None
    assert res["value"] == pytest.approx(51.1)
    assert res["t0"] == pytest.approx(5.0)
    assert res["t1"] == pytest.approx(14.5)


def test_battery_metrics_on_synthetic_log():
    sec = np.arange(0, 20, 0.5)
    volt = np.linspace(50, 30, sec.size)
    voltr = np.where((sec >= 5) & (sec < 15), 51.0, np.linspace(48, 40, sec.size))
    fs_ev = ev(12.0, "FS_BATT:1", kind="err")
    fs_ev["raw"] = {"Subsys": 6, "ECode": 1}
    p = make_log(
        columns={
            "BAT": {
                "sec": sec,
                "Inst": np.zeros_like(sec),
                "Volt": volt,
                "VoltR": voltr,
                "Curr": np.full_like(sec, 0.02),
                "CurrTot": np.linspace(0, 1.5, sec.size),
                "RemPct": np.full_like(sec, 99.0),
            }
        },
        events=[ev(0.5, "ARMED"), ev(19.0, "DISARMED"), fs_ev],
        params={
            "BATT_LOW_VOLT": 45.0,
            "BATT_CRT_VOLT": 42.0,
            "BATT_MONITOR": 4,
            "BATT_FS_VOLTSRC": 1,
        },
        span_s=20.0,
    )
    seg = sg.segment(p)
    b = mt.compute_metrics(p, seg)["metrics"]["battery"]
    assert b["voltR_plateau"]["value"] == pytest.approx(51.0)
    assert b["voltR_plateau"]["t0"] == pytest.approx(5.0)
    assert b["voltR_plateau"]["t1"] == pytest.approx(14.5)
    assert len(b["runs_below_low"]) == 1
    assert b["runs_below_low"][0]["t0"] == pytest.approx(5.0, abs=0.6)
    assert b["failsafe_events"] and b["failsafe_events"][0]["t"] == pytest.approx(12.0)
    assert b["mah"] == pytest.approx(1.5)


def test_gps_lost_fix_and_jump():
    sec = np.arange(0, 10, 0.5)
    n = sec.size
    status = np.full(n, 4.0)
    status[(sec >= 3) & (sec < 4)] = 1.0
    nsats = np.full(n, 12.0)
    nsats[(sec >= 3) & (sec < 4)] = 0.0
    lat = np.full(n, 20.0)
    lat[(sec >= 6) & (sec < 7)] = 20.0 + 1000.0 / 111320.0
    lng = np.full(n, 73.0)
    p = make_log(
        columns={
            "GPS": {
                "sec": sec,
                "I": np.zeros(n),
                "Status": status,
                "NSats": nsats,
                "HDop": np.full(n, 0.6),
                "Lat": lat,
                "Lng": lng,
                "Spd": np.zeros(n),
                "GWk": np.full(n, 2443),
                "GMS": np.full(n, 1.0),
                "Alt": np.full(n, 100.0),
            },
            "POS": {"sec": sec, "Lat": np.full(n, 20.0), "Lng": lng},
        }
    )
    seg = sg.segment(p)
    rec = mt.compute_metrics(p, seg)["metrics"]["gps"]["receivers"][0]
    assert rec["fix_pct"] == pytest.approx(90.0)
    assert rec["lost_fix_s"] == pytest.approx(0.5, abs=0.1)
    assert len(rec["jumps"]) == 1
    assert rec["jumps"][0]["max_gap_m"] == pytest.approx(1000.0, rel=0.02)


@pytest.mark.slow
def test_metrics_00000001(parsed_logs):
    p = parsed_logs("00000001.BIN")
    seg = sg.segment(p)
    m = mt.compute_metrics(p, seg)["metrics"]
    b = m["battery"]
    assert b["volt_start"] == pytest.approx(58.91, abs=0.2)
    assert b["volt_min"] == pytest.approx(5.73, abs=0.2)
    assert b["volt_min_airborne"] == pytest.approx(22.4, abs=0.6)
    assert 19.0 < b["volt_at_impact"] < 24.0
    assert b["voltR_plateau"]["value"] == pytest.approx(51.10, abs=0.1)
    assert b["voltR_plateau"]["t0"] == pytest.approx(1554, abs=10)
    assert b["voltR_plateau"]["t1"] == pytest.approx(3382, abs=10)
    assert b["mah"] == pytest.approx(23.1, abs=0.5)
    assert b["rem_pct_max"] == 99.0
    assert b["has_current"] and b["current_max"] < 0.5
    fs = b["failsafe_events"]
    assert len(fs) == 1 and fs[0]["t"] == pytest.approx(3392.0, abs=1.0)
    assert fs[0]["phase"] == "post-impact"
    assert m["path"]["max_out_m"] == pytest.approx(48288, abs=200)
    assert m["path"]["max_speed_ms"] == pytest.approx(16.79, abs=0.1)
    assert m["path"]["cruise_speed_ms"] == pytest.approx(15.0, abs=0.05)
    assert 630 < m["path"]["peak_agl_m"] < 650
    assert m["vibe"]["clip_delta"] == {"0": 75, "1": 74, "2": 94}
    assert m["vibe"]["peak_z"]["2"] == pytest.approx(129.3, abs=1.0)
    assert m["vibe"]["peak_t"] == pytest.approx(3381.0, abs=0.3)
    assert m["attitude"]["rest"]["pitch"] == pytest.approx(-37.7, abs=0.3)
    assert m["attitude"]["rest"]["roll"] == pytest.approx(-3.5, abs=0.5)
    assert m["ekf"]["lane_switches"] == 128
    r0 = m["gps"]["receivers"][0]
    assert r0["fix_pct"] == pytest.approx(100.0, abs=0.2)
    assert (r0["sats_min"], r0["sats_max"]) == (24, 32)
    assert r0["hdop_min"] == pytest.approx(0.42, abs=0.02)
    assert r0["hdop_max"] == pytest.approx(0.58, abs=0.02)
    assert r0["hacc_max"] == pytest.approx(0.78, abs=0.05)
    assert r0["vacc_max"] == pytest.approx(0.66, abs=0.05)
    assert m["rc"]["protocol"] == "None"
    assert m["rc"]["fs_thr_enable"] == 0 and m["rc"]["fs_gcs_enable"] == 1
    assert m["rc"]["rssi_type"] == 0
    assert m["fall"]["height_m"] == pytest.approx(598, abs=15)
    assert 45 < m["fall"]["duration_s"] < 70
    assert m["impact"]["t"] == pytest.approx(3381.0, abs=1.0)
    assert m["impact"]["vibe_peak"] == pytest.approx(129.3, abs=5)
    assert m["motors"]["cruise_pct"] == pytest.approx(56, abs=3)
    assert len(m["motors"]["final_pct"]) == 6
    assert max(m["motors"]["final_pct"]) > 90 and min(m["motors"]["final_pct"]) < 50
    assert m["motors"]["thrust_loss_msgs"] >= 3


@pytest.mark.slow
def test_metrics_00000003(parsed_logs):
    p = parsed_logs("00000003.BIN")
    seg = sg.segment(p)
    m = mt.compute_metrics(p, seg)["metrics"]
    b = m["battery"]
    assert b["monitor"] == 3 and b["has_current"] is False
    assert b["volt_min"] == pytest.approx(14.25, abs=0.3)
    assert b["voltR_plateau"] is None
    fs = b["failsafe_events"]
    assert any(abs(e["t"] - 1909.0) < 1.5 and e["phase"] == "airborne" for e in fs)
    r0, r1 = m["gps"]["receivers"][0], m["gps"]["receivers"][1]
    assert r0["fix_pct"] == pytest.approx(92.2, abs=1.0)
    assert r0["sats_min"] <= 10 and r0["sats_max"] >= 24
    assert r0["lost_fix_s"] == pytest.approx(170, abs=4)
    assert len(r0["jumps"]) >= 1
    assert max(j["max_gap_m"] for j in r0["jumps"]) > 300000
    assert r1["sats_min"] >= 50 and r1["hdop_max"] <= 0.25
    assert len(r1["jumps"]) >= 1
    assert m["ekf"]["lane_switches"] == 359
    assert m["ekf"]["failsafe_events"] >= 1
    assert m["vibe"]["clip_delta"].get("2") == 7034
    assert m["vibe"]["peak_z"]["2"] == pytest.approx(195.1, abs=1.0)
    assert m["gps"]["innovation"]["outliers"] >= 1
    assert m["motors"]["thrust_loss_msgs"] >= 4


@pytest.mark.slow
def test_metrics_2026_11_07_logs(parsed_logs):
    p1 = parsed_logs("2026-11-07 12-16-30.bin")
    m1 = mt.compute_metrics(p1, sg.segment(p1))["metrics"]
    assert m1["battery"]["failsafe_events"] == []
    assert m1["motors"]["motor_tests"] == 9
    assert m1["motors"]["thrust_loss_msgs"] == 0
    assert m1["lidar"]["baseline_m"] == pytest.approx(0.37, abs=0.02)
    assert m1["vibe"]["clip_first"]["1"] == 3
    assert m1["vibe"]["clip_delta"] == {"0": 0, "1": 0, "2": 0}
    r = m1["gps"]["receivers"][0]
    assert r["sats_min"] == 32 and r["sats_max"] == 32
    assert r["hdop_min"] == pytest.approx(0.48, abs=0.02)
    assert m1["rc"]["protocol"] == "SBUS"
    assert m1["rc"]["rssi_type"] == 0 and m1["rc"]["fs_thr_enable"] == 0

    p2 = parsed_logs("2026-11-07 14-05-07.bin")
    m2 = mt.compute_metrics(p2, sg.segment(p2))["metrics"]
    fs2 = m2["battery"]["failsafe_events"]
    assert any(abs(e["t"] - 87.1) < 1.0 and e["phase"] == "airborne" for e in fs2)
    assert m2["motors"]["thrust_loss_msgs"] == 2
    assert m2["lidar"]["baseline_m"] == pytest.approx(0.37, abs=0.02)

    p3 = parsed_logs("2026-11-07 15-09-51.bin")
    m3 = mt.compute_metrics(p3, sg.segment(p3))["metrics"]
    assert m3["vibe"]["clip_delta"] == {"0": 184, "1": 182, "2": 60}
    assert max(m3["vibe"]["peak_z"].values()) == pytest.approx(153.9, abs=1.0)
    assert m3["lidar"]["baseline_m"] == pytest.approx(0.36, abs=0.02)
    assert m3["battery"]["failsafe_events"] == []
