import numpy as np
import pytest
from conftest import make_log

from flightlog.core import compare as cp
from flightlog.core import quality, track
from flightlog.core.checks import Context
from flightlog.core.checks.gps import compass, compass_throttle
from flightlog.core.checks.power import board_voltage
from flightlog.core.checks.propulsion import esc_health
from flightlog.core.checks.vibration import imu_consistency
from flightlog.core.segments import Segments
from flightlog.core.spectrum import SpectrumAccumulator


def _ctx(p, m=None):
    return Context(p=p, seg=Segments(), m=m or {}, findings=[])


def test_spectrum_recovers_tone():
    acc = SpectrumAccumulator()
    rate = 1024.0
    n = 1024
    t = np.arange(n) / rate
    tone = np.round(1000 * np.sin(2 * np.pi * 100 * t)).astype(int)
    acc.head(0, {"type": 0, "instance": 0, "smp_cnt": n, "smp_rate": rate})
    for seq in range(32):
        sl = slice(seq * 32, (seq + 1) * 32)
        acc.feed(0, seq, tone[sl], tone[sl], tone[sl])
    out = acc.finish()
    assert out["blocks"] == 1
    best = max(out["peaks"], key=lambda p: p["rel_db"])
    assert abs(best["freq_hz"] - 100.0) <= 4.0
    assert best["rel_db"] > -1.0


def _mag_log(scale=1.0, health=1):
    n = 100
    sec = np.arange(n, dtype=float) * 0.1
    return make_log(
        span_s=10.0,
        columns={
            "MAG": {
                "sec": sec,
                "I": np.zeros(n),
                "MagX": np.full(n, 250.0 * scale),
                "MagY": np.full(n, 200.0 * scale),
                "MagZ": np.full(n, 250.0 * scale),
                "OfsX": np.zeros(n),
                "OfsY": np.zeros(n),
                "OfsZ": np.zeros(n),
                "Health": np.full(n, health),
            }
        },
    )


def test_compass_check_pass_and_fail():
    ok = compass(_ctx(_mag_log(1.0, 1)))
    assert ok.status == "PASS"
    bad = compass(_ctx(_mag_log(1.0, 0)))
    assert bad.status == "CAUTION"
    spend = compass(
        _ctx(
            make_log(
                span_s=10.0,
                columns={
                    "MAG": {
                        "sec": np.arange(50.0),
                        "I": np.zeros(50),
                        "MagX": np.linspace(200, 700, 50),
                        "MagY": np.zeros(50),
                        "MagZ": np.zeros(50),
                        "OfsX": np.zeros(50),
                        "OfsY": np.zeros(50),
                        "OfsZ": np.zeros(50),
                        "Health": np.ones(50),
                    }
                },
            )
        )
    )
    assert spend.status == "CAUTION"  # no airborne flight in this fixture: bench-only downgrade


def test_compass_throttle_check():
    n = 100
    sec = np.arange(n, dtype=float) * 0.1
    mag = np.full(n, 300.0)
    mag[50:] = 500.0
    log = make_log(
        span_s=10.0,
        columns={
            "MAG": {
                "sec": sec,
                "I": np.zeros(n),
                "MagX": mag,
                "MagY": np.zeros(n),
                "MagZ": np.zeros(n),
                "OfsX": np.zeros(n),
                "OfsY": np.zeros(n),
                "OfsZ": np.zeros(n),
                "Health": np.ones(n),
            },
            "CTUN": {"sec": sec, "ThO": np.r_[np.full(50, 0.1), np.full(50, 0.9)]},
        },
    )
    res = compass_throttle(_ctx(log))
    assert res.status == "FAIL"


def test_board_voltage_and_esc_checks():
    n = 20
    sec = np.arange(n, dtype=float)
    p = make_log(span_s=20.0, columns={"POWR": {"sec": sec, "Vcc": np.full(n, 5.0)}})
    assert board_voltage(_ctx(p)).status == "PASS"
    p2 = make_log(span_s=20.0, columns={"POWR": {"sec": sec, "Vcc": np.full(n, 4.2)}})
    assert board_voltage(_ctx(p2)).status == "FAIL"
    p3 = make_log(
        span_s=20.0,
        columns={
            "ESC": {
                "sec": sec,
                "Instance": np.zeros(n),
                "Err": np.zeros(n),
                "Temp": np.full(n, 55.0),
                "MotTemp": np.full(n, 60.0),
            }
        },
    )
    assert esc_health(_ctx(p3)).status == "PASS"
    p4 = make_log(
        span_s=20.0,
        columns={
            "ESC": {
                "sec": sec,
                "Instance": np.zeros(n),
                "Err": np.ones(n),
                "Temp": np.full(n, 55.0),
                "MotTemp": np.full(n, 60.0),
            }
        },
    )
    assert esc_health(_ctx(p4)).status == "FAIL"
    assert esc_health(_ctx(make_log(span_s=1.0))).status == "UNKNOWN"


def test_imu_consistency_check():
    n = 50
    sec = np.repeat(np.arange(n, dtype=float) * 0.1 + 0.1, 2)
    inst = np.tile([0.0, 1.0], n)
    accz = np.tile([-9.8, -9.8], n)
    log = make_log(
        span_s=5.0,
        columns={
            "IMU": {
                "sec": sec,
                "I": inst,
                "AccX": np.zeros(2 * n),
                "AccY": np.zeros(2 * n),
                "AccZ": accz,
            }
        },
    )
    assert imu_consistency(_ctx(log)).status == "PASS"
    bad = make_log(
        span_s=5.0,
        columns={
            "IMU": {
                "sec": sec,
                "I": inst,
                "AccX": np.zeros(2 * n),
                "AccY": np.zeros(2 * n),
                "AccZ": accz + np.tile([0.0, 3.0], n),
            }
        },
    )
    assert imu_consistency(_ctx(bad)).status == "FAIL"


def test_track_mission_and_exports():
    n = 30
    sec = np.arange(n, dtype=float)
    lat = 27.0 + sec * 1e-5
    lng = 71.0 + sec * 1e-5
    log = make_log(
        span_s=29.0,
        columns={
            "POS": {
                "sec": sec,
                "Lat": lat,
                "Lng": lng,
                "Alt": np.full(n, 200.0),
                "RelHomeAlt": np.zeros(n),
                "RelOriginAlt": np.zeros(n),
            },
            "CMD": {
                "sec": np.zeros(2),
                "CTot": [2.0, 2.0],
                "CNum": [0.0, 1.0],
                "CId": [16.0, 20.0],
                "Lat": [27.0, 0.0],
                "Lng": [71.0, 0.0],
                "Alt": [200.0, 0.0],
                "Frame": [0.0, 0.0],
                "Prm1": [0.0, 0.0],
                "Prm2": [0.0, 0.0],
                "Prm3": [0.0, 0.0],
                "Prm4": [0.0, 0.0],
            },
        },
    )
    tr = track.track_from_parsed(log)
    assert tr["available"] and tr["count"] == n
    ms = track.mission_from_parsed(log)
    assert len(ms) == 2 and ms[0]["lat"] == pytest.approx(27.0)
    track.annotate_mission(tr, ms)
    assert ms[0]["reached"] and ms[0]["closest_m"] < 20
    a = {
        "track": tr,
        "mission": ms,
        "markers": [],
        "file": {"name": "t.BIN"},
        "identity": {"utc_start": "2026-01-01T00:00:00Z"},
        "series": {"speed": {"ground": {"t": [0, 1], "v": [1, 2]}}},
    }
    kml = track.export_kml(a)
    assert "<coordinates>" in kml and "Waypoint" in kml
    assert "<trkpt" in track.export_gpx(a)
    import json

    gj = json.loads(track.export_geojson(a))
    assert gj["type"] == "FeatureCollection" and len(gj["features"]) >= 2
    csv = track.export_series_csv(a)
    assert "speed.ground,0,1" in csv


def test_quality_report():
    p = make_log(
        span_s=10.0,
        counts={"ATT": 10},
        columns={
            "ATT": {
                "sec": np.arange(10.0),
                "Roll": np.zeros(10),
                "Pitch": np.zeros(10),
                "Yaw": np.zeros(10),
            }
        },
    )
    q = quality.build_quality(
        p,
        [
            {"id": "x.pass", "title": "P", "status": "PASS", "evidence": []},
            {"id": "x.unk", "title": "U", "status": "UNKNOWN", "evidence": ["missing data"]},
        ],
        ["note"],
    )
    assert (
        q["checks"]["UNKNOWN"] == 1 and q["checks"]["unknown_items"][0]["reason"] == "missing data"
    )
    assert "Magnetometer" in q["missing"] and q["streams_present"] >= 1


def test_compare_analyses():
    a = {
        "id": "0" * 16,
        "file": {"name": "a.BIN"},
        "headline": {"verdict": "FAIL", "title": "A"},
        "identity": {"firmware": "ArduCopter V4.7.2", "frame": "HEXA/X", "vehicle": "ArduCopter"},
        "metrics": {"battery": {"volt_min": 14.2}, "path": {"max_speed_ms": 20.0}},
        "config": {"relevant": {"BATT_LOW_VOLT": 45.0, "FS_THR_ENABLE": 0}},
        "checks": [
            {
                "id": "power.voltage_range",
                "title": "Pack voltage",
                "status": "FAIL",
                "summary": "low",
            }
        ],
        "flights": [{"kind": "flight"}],
    }
    b = {
        "id": "1" * 16,
        "file": {"name": "b.BIN"},
        "headline": {"verdict": "PASS", "title": "B"},
        "identity": {"firmware": "ArduCopter V4.7.2", "frame": "HEXA/X", "vehicle": "ArduCopter"},
        "metrics": {"battery": {"volt_min": 21.0}, "path": {"max_speed_ms": 20.0}},
        "config": {"relevant": {"BATT_LOW_VOLT": 42.0, "FS_THR_ENABLE": 1}},
        "checks": [
            {
                "id": "power.voltage_range",
                "title": "Pack voltage",
                "status": "PASS",
                "summary": "ok",
            }
        ],
        "flights": [{"kind": "flight"}],
    }
    c = cp.compare_analyses(a, b)
    assert c["summary"]["better"] == 1 and c["summary"]["resolved"] == 1
    assert c["summary"]["params_changed"] == 2
    assert c["identity"]["firmware_same"] is True


def test_cli_compare_json(tmp_path, capsys):
    import json as _json

    from flightlog import cli

    def doc(volt):
        return {
            "id": "0" * 16,
            "file": {"name": "a.BIN"},
            "headline": {"verdict": "PASS", "title": "x"},
            "metrics": {"battery": {"volt_min": volt}},
            "config": {"relevant": {}},
            "checks": [],
            "flights": [],
            "identity": {},
        }

    pa, pb = tmp_path / "a.json", tmp_path / "b.json"
    pa.write_text(_json.dumps(doc(21.0)))
    pb.write_text(_json.dumps(doc(18.0)))
    rc = cli.main(["compare", str(pa), str(pb), "--json"])
    out = _json.loads(capsys.readouterr().out)
    assert rc == 0 and out["summary"]["worse"] == 1
