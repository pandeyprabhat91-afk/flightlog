import numpy as np
import pytest
from conftest import make_log

from flightlog.core import series


def _cols(**cols):
    return {k: np.asarray(v, dtype=float) for k, v in cols.items()}


def test_lidar_agl_subtracts_baseline():
    p = make_log(
        columns={
            "RFND": _cols(
                sec=[0, 1, 2, 3, 4],
                Dist=[2.37, 2.68, 3.34, 51.0, 0.37],
                Stat=[4, 4, 4, 4, 4],
            )
        }
    )
    assert series.lidar_baseline(p) == pytest.approx(0.37)
    sec, agl = series.lidar_agl(p)
    assert sec.tolist() == [0, 1, 2, 4]
    assert np.allclose(agl, [2.0, 2.31, 2.97, 0.0], atol=1e-6)


def test_baro_ground_and_agl():
    p = make_log(
        columns={"BARO": _cols(sec=[0, 4, 8, 12], AltAMSL=[160, 160, 260, 360], I=[0, 0, 0, 0])}
    )
    assert series.baro_ground_amsl(p) == pytest.approx(160.0)
    sec, agl = series.baro_agl(p)
    assert np.allclose(agl, [0, 0, 100, 200])


def test_motor_pct_scaling():
    p = make_log(
        columns={
            "RCOU": _cols(
                sec=[0, 1],
                C1=[1100, 1500],
                C2=[1200, 1700],
                C3=[1000, 1000],
            )
        }
    )
    assert series.motor_channels(p) == ["C1", "C2"]
    sec, pct = series.motor_pct(p)
    assert np.allclose(pct, [15.0, 60.0])

    p2 = make_log(
        columns={"RCOU": _cols(sec=[0, 1], C1=[1100, 1500], C2=[1200, 1700])},
        params={"MOT_PWM_MIN": 1050.0, "MOT_PWM_MAX": 1950.0},
    )
    _, pct2 = series.motor_pct(p2)
    assert pct2[0] == pytest.approx((5.5556 + 16.6667) / 2, abs=1e-3)
    assert pct2[1] == pytest.approx((50.0 + 72.2222) / 2, abs=1e-3)


def test_vertical_speed_prefers_xkf1():
    p = make_log(columns={"XKF1": _cols(sec=[1, 2, 1, 2], C=[0, 0, 1, 1], VD=[0.5, 3.2, 9, 9])})
    sec, vs = series.vertical_speed(p)
    assert sec.tolist() == [1, 2]
    assert np.allclose(vs, [0.5, 3.2])


def test_best_agl_falls_back_to_baro():
    p = make_log(
        columns={
            "BARO": _cols(
                sec=[0, 1, 2, 10],
                AltAMSL=[100, 100, 100, 110],
                I=[0, 0, 0, 0],
            )
        }
    )
    sec, agl, src = series.best_agl(p)
    assert src == "baro" and np.allclose(agl, [0, 0, 0, 10])


def test_runs_below_and_interp():
    assert series.runs_below([5, 1, 1, 6, 0], 2) == [(1, 2), (4, 4)]
    out = series.interp([0.5, 1.5], [0, 1], [0, 10])
    assert np.allclose(out, [5, 10])
