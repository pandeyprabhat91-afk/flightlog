from flightlog.enums import (
    copter_mode,
    err_label,
    ev_name,
    mode_reason,
    vehicle_profile,
)


def test_ev_names():
    assert ev_name(10) == "ARMED"
    assert ev_name(15) == "AUTO_ARMED"
    assert ev_name(11) == "DISARMED"
    assert ev_name(999) == "EV:999"


def test_mode_names_and_reasons():
    assert copter_mode(5) == "LOITER"
    assert copter_mode(9) == "LAND"
    assert copter_mode(99) == "MODE:99"
    assert mode_reason(4) == "BATTERY_FAILSAFE"
    assert mode_reason(6) == "EKF_FAILSAFE"
    assert mode_reason(53) == "AUX_FUNCTION"
    assert mode_reason(999) == "RSN:999"


def test_err_labels():
    assert err_label(6, 1) == "FS_BATT:1"
    assert err_label(11, 2) == "GPS:2"
    assert err_label(12, 1) == "CRASH_CHECK:1"
    assert err_label(24, 2) == "EKF_PRIMARY:2"
    assert err_label(999, 1) == "ERR999:1"


def test_vehicle_profile():
    assert vehicle_profile("ArduCopter V4.7.2 (fb773567)") == "copter"
    assert vehicle_profile("ArduPlane V4.7.2") == "plane"
    assert vehicle_profile("ArduRover V4.7.2") == "rover"
    assert vehicle_profile("ArduSub V4.7.2") == "sub"
    assert vehicle_profile("SomethingElse") == "generic"
