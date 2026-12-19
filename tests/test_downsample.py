import json

import numpy as np
from conftest import make_log

from flightlog.core import downsample as ds
from flightlog.core import segments as sg


def test_downsample_preserves_peaks():
    t = np.arange(10000.0)
    y = np.sin(t / 50.0)
    y[5000] = 100.0
    t2, y2 = ds.downsample(t, y, max_points=1000)
    assert len(t2) <= 1000 and len(t2) == len(y2)
    assert y2.max() >= 100.0
    assert t2[0] == t[0] and t2[-1] == t[-1]


def test_build_series_structure_and_json_safety():
    n = 20
    sec = np.arange(n, dtype=float)
    p = make_log(
        columns={
            "BARO": {"sec": sec, "I": np.zeros(n), "AltAMSL": 100 + sec},
            "GPS": {
                "sec": sec,
                "I": np.zeros(n),
                "Status": np.full(n, 4.0),
                "NSats": np.full(n, 20.0),
                "HDop": np.full(n, 0.6),
                "Alt": 100 + sec,
                "Lat": np.full(n, 20.0),
                "Lng": np.full(n, 73.0),
                "Spd": np.ones(n),
            },
            "BAT": {
                "sec": sec,
                "Inst": np.zeros(n),
                "Volt": np.linspace(50, 45, n),
                "VoltR": np.full(n, 51.0),
                "Curr": np.ones(n),
            },
            "RCOU": {"sec": sec, "C1": np.full(n, 1500.0), "C2": np.full(n, 1400.0)},
            "VIBE": {"sec": sec, "IMU": np.zeros(n), "VibeZ": np.ones(n)},
            "ATT": {"sec": sec, "Roll": np.zeros(n), "Pitch": np.zeros(n), "Yaw": np.zeros(n)},
        }
    )
    s = ds.build_series(p, sg.segment(p))
    assert s["alt"]["baro_amsl"] and len(s["alt"]["baro_amsl"]["t"]) == n
    assert s["voltage"]["measured"] and s["voltage"]["resting"]
    assert "mean" in s["motors"] and "imu0" in s["vibe"]
    json.dumps(s)
    assert "NaN" not in json.dumps(s)


def test_downsample_keeps_mid_bucket_spike():
    t = np.arange(100000.0)
    y = np.zeros_like(t)
    y[34567] = 99.0
    t2, y2 = ds.downsample(t, y, max_points=1000)
    assert y2.max() == 99.0
    assert len(t2) <= 1000
    assert t2[0] == 0.0 and t2[-1] == t[-1]


def test_zero_voltr_is_not_emitted_as_resting_line():
    from conftest import make_log

    sec = np.arange(0, 100, 1.0)
    n = len(sec)
    p = make_log(
        span_s=100.0,
        columns={
            "BAT": {
                "sec": sec,
                "Inst": np.zeros(n),
                "Volt": np.full(n, 50.0),
                "VoltR": np.zeros(n),
            }
        },
    )
    s = ds.build_series(p, sg.segment(p))
    assert s["voltage"]["measured"]
    assert "resting" not in s["voltage"] or s["voltage"]["resting"] is None
