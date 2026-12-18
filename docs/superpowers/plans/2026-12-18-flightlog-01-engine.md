# FlightLog Engine Implementation Plan (Plan 1 of 3)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the FlightLog analysis engine end-to-end — parse a DataFlash `.BIN`, segment it into armed windows / airborne episodes / flights, compute metrics and chart series, run all rule-based checks, and emit the versioned Analysis JSON via a CLI (`flightlog analyse`).

**Architecture:** One-pass pymavlink reader → `ParsedLog` (columnar arrays + decoded events) → `series` helpers → `segments` (armed windows, airborne episodes, flights) → `metrics` → `checks` (one module per scorecard group, each returns `Finding`s) → `verdict`/`narrative` → `pipeline.analyse_file()` → Analysis JSON dict. Later plans add PDF (Plan 2) and web UI/server/packaging (Plan 3).

**Tech Stack:** Python ≥ 3.11, `pymavlink` (DataFlash reader), `numpy`, `pytest`, `ruff`; src layout; golden tests against the five real logs in `../` (the repo is `~/Desktop/km/flightlog/`, corpus is `~/Desktop/km/*.BIN`).

**Spec:** `docs/superpowers/specs/2026-12-17-flightlog-design.md` (rev. 2) — every rule, threshold and expected number comes from there. Read §3, §7, §10 before starting.

## Global Constraints

- Offline, deterministic, no network calls at runtime; no LLM.
- Runtime deps for this plan: `pymavlink`, `numpy` only (reportlab/matplotlib come in Plan 2).
- Analysis JSON `schema = 1`; statuses exactly `PASS|CAUTION|FAIL|UNKNOWN`; every check has ≥1 evidence string containing measured numbers.
- Golden numbers & tolerances are in spec §10; definitions in spec §7.3 (e.g. lane switches = MSG `EKF3 lane switch` count; `VIBE.Clip` deltas; lidar AGL = `Dist` − baseline; VT down-positive).
- Slow tests are marked `@pytest.mark.slow` and excluded by default (`addopts = "-m 'not slow'"`); run them with `pytest -m slow`.
- Commit after every task (conventional commits, imperative subject ≤ 72 chars).

## File map (Plan 1)

```
flightlog/
  pyproject.toml  .gitignore
  src/flightlog/__init__.py  __main__.py  cli.py
    core/__init__.py  model.py  parse.py  series.py  segments.py  metrics.py
         downsample.py  pipeline.py  verdict.py  narrative.py
         checks/__init__.py  power.py  gps.py  rc.py  vibration.py  attitude.py
                 propulsion.py  flight.py  integrity.py
  tests/conftest.py  test_enums.py  test_parse.py  test_series.py  test_segments.py
        test_metrics.py  test_downsample.py  test_checks_power.py  test_checks_gps_rc.py
        test_checks_vibe_att.py  test_checks_motor_flight.py  test_integrity_verdict.py
        test_golden.py  test_cli.py
```

---

### Task 1: Scaffold, packaging, enums

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/flightlog/__init__.py`, `src/flightlog/enums.py`, `tests/test_enums.py`

**Interfaces — Produces:**
```python
# flightlog.enums
LOG_EVENTS: dict[int, str]        # 10 ARMED, 11 DISARMED, 15 AUTO_ARMED, 17 LAND_COMPLETE_MAYBE,
                                  # 18 LAND_COMPLETE, 19 LOST_GPS, 54 MOTORS_EMERGENCY_STOPPED,
                                  # 55 ESTOP_CLEARED, 56 MOTORS_INTERLOCK_DISABLED, 57 MOTORS_INTERLOCK_ENABLED,
                                  # 60 EKF_ALT_RESET, 62 EKF_YAW_RESET, 67 GPS_PRIMARY_CHANGED, ...
MODE_REASONS: dict[int, str]      # 1 RC_COMMAND, 2 GCS_COMMAND, 3 RADIO_FAILSAFE, 4 BATTERY_FAILSAFE,
                                  # 5 GCS_FAILSAFE, 6 EKF_FAILSAFE, 7 GPS_GLITCH, 8 MISSION_END,
                                  # 10 FENCE_BREACHED, 19 CRASH_FAILSAFE, 25 FAILSAFE, 26 INITIALISED,
                                  # 31 STARTUP, 41 MISSION_CMD, 53 AUX_FUNCTION, ... (Appendix A.2)
ERR_SUBSYSTEMS: dict[int, str]    # 1 MAIN, 2 RADIO, 6 FAILSAFE_BATT, 8 FAILSAFE_GCS, 11 GPS,
                                  # 12 CRASH_CHECK, 17 FAILSAFE_EKFINAV, 24 EKF_PRIMARY, 25 THRUST_LOSS_CHECK, 29 FAILSAFE_VIBE, ... (A.4)
COPTER_MODES: dict[int, str]      # Appendix A.1 (0 STABILIZE ... 28 TURTLE)
def ev_name(ev_id: int) -> str            # known name or f"EV:{ev_id}"
def mode_reason(rsn: int) -> str          # known name or f"RSN:{rsn}"
def copter_mode(num: int) -> str          # known name or f"MODE:{num}"
def mode_name(profile: str, num: int) -> str  # copter table; other profiles -> maybe f"M{n}" for generic
def err_label(subsys: int, ecode: int) -> str  # f"{subsys_name}:{ecode}" (EKF_PRIMARY special: index kept)
```

- [ ] **Step 1: Write `tests/test_enums.py`**

```python
from flightlog.enums import (ev_name, mode_reason, copter_mode, err_label, vehicle_profile)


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
```

- [ ] **Step 2: Run `pytest tests/test_enums.py -v`** — expected FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Write `pyproject.toml`, `.gitignore`, `src/flightlog/__init__.py`, `src/flightlog/enums.py`**

`pyproject.toml`:
```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "flightlog"
version = "0.1.0"
description = "Forensic ArduPilot DataFlash flight-log analyser"
requires-python = ">=3.11"
dependencies = ["pymavlink>=2.4.40", "numpy>=1.26"]

[project.optional-dependencies]
pdf = ["reportlab>=4.0", "matplotlib>=3.8"]
dev = ["pytest>=8", "ruff>=0.5", "pypdf>=4"]

[project.scripts]
flightlog = "flightlog.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
markers = ["slow: analyses the real logs in ../ (FLIGHTLOG_CORPUS)"]
addopts = "-m 'not slow'"

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]
```

`.gitignore`: `.venv/`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/`, `.ruff_cache/`, `dist/`, `build/`.

`src/flightlog/__init__.py`: `__version__ = "0.1.0"`.

`src/flightlog/enums.py`: dictionaries verbatim from spec Appendix A.1/A.2/A.3/A.4 (add the extra ids used: LOG_EVENTS 21 FLIP_START, 22 FLIP_END, 25 SET_HOME, 28 NOT_LANDED; ERR_SUBSYSTEMS full list; MODE_REASONS full list), functions per Interfaces block. `vehicle_profile(firmware)` checks the prefix `ArduCopter`/`ArduPlane`/`ArduRover`/`ArduSub` → copter/plane/rover/sub else generic.

- [ ] **Step 4: Setup venv and run tests**

```bash
cd /Users/prabhat/Desktop/km/flightlog
python3 -m venv .venv
.venv/bin/pip install -q -e ".[dev]"
.venv/bin/pytest tests/test_enums.py -v && .venv/bin/ruff check src tests
```
Expected: 4 passed; ruff clean.

- [ ] **Step 5: Commit**: `git add -A && git commit -m "feat: scaffold flightlog package and ArduPilot enums"`

---

### Task 2: ParsedLog model + DataFlash parser

**Files:**
- Create: `src/flightlog/core/__init__.py`, `src/flightlog/core/model.py`, `src/flightlog/core/parse.py`
- Test: `tests/test_parse.py`, plus `tests/conftest.py` (shared `PARAMS`-less synthetic `ParsedLog` builder `make_log(columns, events, params, **kw)`).

**Interfaces — Produces:**
```python
@dataclass
class ParsedLog:
    path: str; name: str; size: int; sha256: str
    records: int; span_s: float
    params: dict[str, float]
    counts: dict[str, int]
    columns: dict[str, dict[str, np.ndarray]]   # type -> field -> float64 array (always has "sec")
    events: list[dict]       # {t, kind: msg|ev|err|mode|arm|ver, code, name, text, severity, raw}
    identity: dict           # firmware, board, frame, profile, vehicle
    utc_start: str | None; utc_end: str | None; utc_source: str | None
    boot_banners: int; timer_resets: int
    def col(self, mtype: str, field: str) -> np.ndarray | None
    def sec(self, mtype: str) -> np.ndarray | None
    def has(self, mtype: str) -> bool
    def events_of(self, kind: str) -> list[dict]

SELECTED: frozenset[str]   # ATT BARO BAT POWR RCOU MOTB RCIN RCI2 VIBE GPS GPA POS AHR2 XKF1 XKF4
                           # XKFS CTUN RFND RTC CMD
def parse_log(path: str, progress=None) -> ParsedLog
```
`progress(stage: str, pct: float)` optional callback (stage `"parse"`).

- [ ] **Step 1: Write `tests/conftest.py` helper + `tests/test_parse.py`**

```python
# tests/conftest.py
import numpy as np
import pytest
from flightlog.core.model import ParsedLog


def make_log(columns=None, events=None, params=None, **kw):
    base = dict(path="x", name="x.BIN", size=0, sha256="0" * 64, records=1, span_s=100.0,
                params=params or {}, counts={}, columns=columns or {}, events=events or [],
                identity=dict(firmware="ArduCopter V4.7.2", board="CubeOrangePlus", frame="HEXA/X",
                              profile="copter", vehicle="ArduCopter"),
                utc_start=None, utc_end=None, utc_source=None, boot_banners=1, timer_resets=0)
    base.update(kw)
    return ParsedLog(**base)


@pytest.fixture
def corpus_dir():
    import os, pathlib
    return pathlib.Path(os.environ.get("FLIGHTLOG_CORPUS",
                        pathlib.Path(__file__).resolve().parents[2]))
```

```python
# tests/test_parse.py
import pytest
from flightlog.core.parse import parse_log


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
    # events decoded
    ev = [e for e in p.events_of("ev") if e["name"] == "ARMED"]
    assert len(ev) == 3 and abs(ev[0]["t"] - 154.3) < 0.2
    mode = [e for e in p.events_of("mode") if e["name"] == "LAND"][0]
    assert abs(mode["t"] - 1724.2) < 0.3 and "EKF_FAILSAFE" in mode["text"]
    errs = {(e["raw"]["Subsys"], e["raw"]["ECode"]) for e in p.events_of("err")}
    assert (6, 1) in errs and (12, 1) not in errs
```
Mark it `@pytest.mark.slow` (add decorator).

- [ ] **Step 2: Run** `.venv/bin/pytest -m slow tests/test_parse.py -v` — expected FAIL.

- [ ] **Step 3: Implement `core/model.py` + `core/parse.py`**

`core/model.py`: dataclass as above with the three helper methods (`col` returns `columns.get(mtype, {}).get(field)`, `sec` returns `col(mtype, "sec")`, `events_of(kind)` filters).

`core/parse.py` essentials:
```python
SELECTED = frozenset({"ATT","BARO","BAT","POWR","RCOU","MOTB","RCIN","RCI2","VIBE","GPS","GPA",
                      "POS","AHR2","XKF1","XKF4","XKFS","CTUN","RFND","RTC","CMD"})

def parse_log(path, progress=None):
    # 1) sha256 + size (stream file), 2) pymavlink pass:
    log = mavutil.mavlink_connection(path, dialect="ardupilotmega")
    cols, counts, params, events = {}, {}, {}, []
    first = last = None; n = 0; prev_tus = None; resets = 0; banners = 0; fws = None
    for m in log.recv_match():
        n += 1; t = m.get_type(); counts[t] = counts.get(t, 0) + 1
        ts = getattr(m, "_timestamp", None)
        if ts is not None:
            if first is None: first = ts
            last = ts
        if t == "PARM":
            params[m.Name] = float(m.Value); continue
        d = m.to_dict(); d.pop("mavpackettype", None)
        tus = d.get("TimeUS")
        if isinstance(tus, (int, float)):
            if prev_tus is not None and tus < prev_tus - 1_000_000: resets += 1
            prev_tus = tus
        sec = (ts - first) if ts is not None and first is not None else 0.0
        if t == "MSG":
            text = str(d.get("Message", ""))
            if BOOT_RE.match(text): banners += 1
            events.append(_event(sec, "msg", text, d)); continue
        if t in ("EV","ERR","MODE","ARM","VER"):
            events.append(_decode_event(t, sec, d)); 
            if t == "VER": fws = d.get("FWS")
            continue
        if t not in SELECTED: continue
        c = cols.get(t)
        if c is None:
            c = cols[t] = {k: [] for k in d.keys()}; c["sec"] = []
        # append: for fields missing in this row append nan
        for k in c:
            if k == "sec": c[k].append(sec)
            else: c[k].append(d.get(k, np.nan))
    # convert lists -> np.float64 arrays (fields whose values are non-numeric are skipped)
```
`_decode_event` returns `{t, kind, code, name, text, severity, raw}`; codes: EV→`f"EV:{Id}"` name `ev_name(Id)`; MODE→`f"MODE:{ModeNum}"` name `copter_mode` (profile resolved later; at parse time use copter_mode for Ardu* copter or generic `MODE:{n}`; refine in second pass if profile != copter), text e.g. `"LOITER (reason RC_COMMAND)"`, raw `{ModeNum, Rsn}`; ERR→code `err_label(Subsys, ECode)`, name code, raw `{Subsys, ECode}`, severity `"info"` if ECode == 0 else `"error"` (failsafe subsystems 5,6,8,9,17,26,29,31 → `"failsafe"`; CRASH_CHECK 12 ecode 1 → `"failsafe"`); MSG severity: contains "Failsafe"/"Thrust Loss"/"Crash"/"EKF variance" → `"failsafe"`, "PreArm"/"Glitch"/"unhealthy"/"low " → `"warn"`, else `"info"`; EV severity: `LOST_GPS`/`MOTORS_EMERGENCY_STOPPED` → `"warn"`, else info; MODE severity: reason in {3,4,5,6,10,19,25,50} → `"failsafe"` else info; ARM/VER info.
Identity derive: `firmware` = fws or first firmware-banner MSG; `board` = MSG following a "ChibiOS" line; `frame` = regex `r"^Frame:\s*(.+)$"` from MSG else from `FRAME_CLASS`/`FRAME_TYPE`; `profile` = `vehicle_profile(firmware)`. UTC: helper `_derive_utc(cols, span, params)`: GPS rows where `GWk>2000`, `Status>=3`, `GMS>0` → first such row gives `t=GPS epoch + GWk weeks + GMS ms − 18 s`, `utc_zero = t − sec_of_row`; utc_start = iso(utc_zero), utc_end = iso(utc_zero + span_s), source "gps". Else RTC (`Epoch` µs first valid row) source "rtc". Else None.
`span_s = last - first`. `sha256` chunked read (1 MB). `counts` includes every type seen.
Events need UTC later — leave UTC out of events (UI adds it from utc_start).

- [ ] **Step 4: Run** `.venv/bin/pytest -m slow tests/test_parse.py -v` and `.venv/bin/ruff check src tests`. Expected PASS. Then `pytest tests/ -q` (fast suite still green).

- [ ] **Step 5: Commit**: `feat(core): add ParsedLog model and one-pass DataFlash parser`

---

### Task 3: Series helpers (`core/series.py`)

**Files:** Create `src/flightlog/core/series.py`; Test `tests/test_series.py`.

**Interfaces — Produces:**
```python
def interp(sec_out, sec_in, val_in) -> np.ndarray
def lidar_baseline(p: ParsedLog) -> float | None    # min Dist where Stat==4 & Dist<50
def lidar_agl(p) -> tuple[np.ndarray, np.ndarray] | None   # (sec, agl) Stat==4, Dist<50, agl = max(Dist-min, 0)
def baro_amsl(p) -> tuple[np.ndarray, np.ndarray] | None   # I==0
def baro_ground_amsl(p) -> float | None             # median AltAMSL with sec <= 5 (fallback: 10th pct)
def baro_agl(p) -> tuple[np.ndarray, np.ndarray] | None
def best_agl(p) -> tuple[np.ndarray, np.ndarray, str] | None   # lidar if present else baro ("lidar"|"baro")
def primary_gps_instance(p) -> int | None           # I==0 if present else min I
def ground_speed(p) -> tuple[np.ndarray, np.ndarray] | None    # GPS Spd, Status>=3
def vertical_speed(p) -> tuple[np.ndarray, np.ndarray] | None # down-positive m/s: XKF1(C==0).VD else GPS VZ(Status>=3)
def motor_channels(p) -> list[str]                  # "C1".."C14" present in RCOU with max > 1050
def motor_pct_matrix(p) -> tuple[np.ndarray, np.ndarray] | None  # (sec, [n, m] pct via MOT_PWM_MIN/MAX params)
def motor_pct(p) -> tuple[np.ndarray, np.ndarray] | None         # (sec, mean over channels)
def smooth(x, win_samples) -> np.ndarray            # rolling median via numpy (odd window, min_periods=1)
def runs_below(values, threshold) -> list[tuple[int, int, float]]  # index runs where values < threshold → (i0, i1, duration_used_by_caller)
```
`MOT_PWM_MIN` default 1000, `MOT_PWM_MAX` default 2000 (params override).

- [ ] **Step 1: Tests (`tests/test_series.py`)** using `make_log` with tiny arrays:
  - `test_lidar_agl_subtracts_baseline`: Dist `[2.37, 2.68, 3.34, 51.0, 0.37]`, Stat `[4,4,4,4,4]` → baseline 0.37; agl `[2.0, 2.31, 2.97]` (51 excluded, 0.37→0).
  - `test_baro_ground_and_agl`: AltAMSL `sec=[0,4,8,12]`, vals `[160,160,260,360]` → ground 160, agl `[0,0,100,200]`.
  - `test_motor_pct_scaling`: RCOU `C1=[1100,1500]`, `C2=[1200,1700]`, `C3=[nan,nan]` (constant 1000 → excluded? rule: channel with max>1050 → `C1`,`C2` only) → pct rows `[15,60]`; with `MOT_PWM_MIN=1050, MOT_PWM_MAX=1950`: C1 `[5,50]`.
  - `test_vertical_speed_prefers_xkf1`: XKF1 with `C=[0,0,1,1]`, `sec=[1,2,1,2]`, `VD=[0.5,3.2,9,9]`, GPS absent → returns only C==0 rows `[0.5,3.2]`.
  - `test_best_agl_falls_back_to_baro`: no RFND → source `"baro"`.
- [ ] **Step 2: Run tests** → FAIL. **Step 3: Implement** per interfaces (pure numpy; linear `np.interp`; `smooth` = uniform filter via `np.convolve` or `pd`-free rolling median using `np.lib.stride_tricks.sliding_window_view`). **Step 4: Run tests + ruff** → PASS. **Step 5: Commit** `feat(core): add altitude/speed/motor series helpers`.

---

### Task 4: Segmentation (`core/segments.py`)

**Files:** Create `src/flightlog/core/segments.py`; Test `tests/test_segments.py`.

**Interfaces — Produces:**
```python
@dataclass
class Segments:
    armed_windows: list[dict]   # {start_s, end_s, open_at_end: bool}
    airborne: list[dict]        # {start_s, end_s, flight: int|None, outcome: str}
    ground_periods: list[dict]  # {start_s, end_s, kind}
    flights: list[dict]         # {n, kind: "flight"|"bench", start_s, end_s, window: [s,e],
                                #  duration_s, outcome, mode}
    markers: list[dict]         # {t, kind, label, flight}

EV_ARM = {"ARMED", "AUTO_ARMED"}; EV_DISARM = {"DISARMED"}

def armed_windows(p: ParsedLog) -> list[dict]
def detect_liftoff(sec, agl) -> float | None          # first index agl>=1.5 held 2 s; else None
def detect_fall(sec, vs) -> tuple[float, float] | None  # (start, end): vs>=3 for >=2 s; end when vs<1 for 1 s
def segment(p: ParsedLog) -> Segments
```

Rules (spec §7.2):
- Armed windows: from EV events (`kind=="ev"`): start on `ARMED`/`AUTO_ARMED`, end on `DISARMED`; merge windows with gap < 0.5 s; if no EV arming events → infer from `motor_pct`: armed when mean ≥ ~10 % for ≥ 1 s, disarmed when < 5 % for ≥ 2 s (set `armed_source` field in dict: `"ev"`/`"inferred"`).
- Within each armed window: AGL = `best_agl(p)`; liftoff = `detect_liftoff`. Flight if liftoff is not None **or** crash/tip-over event within window (`MSG` contains "Crash: Disarming", or `ERR CRASH_CHECK`, or |roll|/|pitch| at end ≥ 45°, or `MOTORS_EMERGENCY_STOPPED` right at the end with tip) **or** sustained horizontal movement (speed > 2 m/s for ≥ 3 s). Else bench.
- Outcome per flight window:
  - `tip_over` if crash disarm MSG / ERR CRASH_CHECK in window or last-5-s |roll| or |pitch| ≥ 45°;
  - else `fell` if `detect_fall` returns an interval ending with a VIBE spike ≥ 25 above flight baseline (use per-IMU `VibeZ` series; VIBE rows have IMU column; use any);
  - else `cut_off` if window `open_at_end` and end AGL > 5;
  - else `landed` if the window ends with DISARMED at low AGL (< 1.5 m within last 5 s);
  - else `unknown`.
  - `start_s` of a flight = liftoff time if known else window start; `end_s` = impact/fall end (fell), crash event (tip_over), disarm / window end otherwise.
- `airborne` list = the flight-kind episode ranges; `ground_periods` = bench windows + rest-after-impact from impact to window end when window stays open past the episode (+ arbitrary ground gaps).
- Mode: from MODE events inside window → most frequent `name` (or first).
- Markers: `takeoff` (flight start), `fall_start`, `impact`, `disarm` (window end), `crash_disarm` (from MSG "Crash: Disarming" time).

- [ ] **Step 1: Tests** — synthetic: EV armed 10 s / disarmed 50 s only → one window; lidar flat 0.2 → bench. Synthetic fall: `vs` array with 3 s at 5 m/s → detect_fall interval. Golden (slow, 5 tests): assert windows per log (`abs` tolerance 0.3 s):
  - 00000001: 1 window (2.95, 17387.3); flight 1 kind flight, outcome `fell`, start≈7.4, end≈3381.0 (tol ±3 s), impact marker 3381.0±0.5.
  - 00000003: windows `(4.6,103.9) (154.3,164.3) (172.2,528.2) (1344.2, 3011.4)`; kinds `[bench, bench, flight, flight]`; outcomes `["landed", "cut_off"]` for the two flights (F4 ends open).
  - log1: `(398.0,436.2),(556.4,582.6)` both bench.
  - log2: `(3.2,113.1)` flight landed.
  - log3: `(11.3,122.2),(346.9,377.4)` → outcomes `landed`, `tip_over` (crash at 377.4 ±0.5).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_segments.py -v; .venv/bin/pytest -m slow tests/test_segments.py -v` → FAIL.
- [ ] **Step 3: Implement** `segments.py` per rules (use numpy on arrays returned by `series.py`; handle missing series with None-safe code; no crashes when a message type is absent). Mode name: if profile != "copter" → `f"MODE:{n}"`.
- [ ] **Step 4: Run** fast + slow tests, ruff → PASS.
- [ ] **Step 5: Commit**: `feat(core): add armed-window and airborne-episode segmentation`

---

### Task 5: Metrics (`core/metrics.py`)

**Files:** Create `src/flightlog/core/metrics.py`; Test `tests/test_metrics.py`.

**Interfaces — Produces:**
```python
def compute_metrics(p: ParsedLog, seg: Segments) -> dict
# returns {"metrics": {...}, "markers": seg.markers + impact/fall markers, "warnings": [...]}
```
`metrics` keys (spec §6/§7.3): `site` {lat, lng, ground_amsl_m, bearing_max_deg}, `battery` {pack_instance, monitor_type, fs_voltsrc, volt_start, volt_min, volt_min_airborne, volt_end, current_mean, current_max, mah, rem_pct_min, rem_pct_max, voltR_plateau {value, t0, t1}, runs_below_low [{t0,t1,dur}], failsafe_events [{t, text, phase}], volt_at_impact}, `motors` {channels, cruise_pct, final_pct: [...], mean_pct, saturation_s, thrust_loss_msgs}, `vibe` {per_imu: {mean_x/y/z? just means and max_z}, peak_z {imu: val}, peak_t, clip_before {imu: n}, clip_delta {imu: n}, clip_at_impact {imu: n}}, `attitude` {flight: {roll_mean, pitch_mean, roll_std, pitch_std, yaw_mean, tilt_max}, rest: {roll, pitch, yaw, std, t0}}, `gps` {receivers: [{i, samples, fix_pct, sats_min, sats_max, hdop_min, hdop_max, hacc_max, vacc_max, lost_fix_s, lost_fix_runs: [{t0,t1}], jumps: [{t, gap_m, dur_s, max_gap_m}], n_primary_changes, glitch_msgs}], innovation {sv, sp, sh, sm, outliers}}, `rc` {protocol, rci2_flags_ok_pct?, radio_errors, fs_thr_enable, fs_gcs_enable, rssi_type, cam_types}, `ekf` {lane_switches, ekf_failsafe}, `fall` {start, end, height_m, duration_s, mean_vs, max_vs}, `impact` {t, vibe_peak}, `lidar` {baseline_m}, `path` {path_m, max_out_m, max_speed_ms, cruise_speed_ms, peak_agl_m}, `throttle {t, thr}` etc. as needed by checks.

Detailed computations to implement (deterministic, guard everything with `if p.has(...)`):
- **site**: first valid GPS fix (Status>=3) lat/lng; ground AMSL via `baro_ground_amsl`; bearing of farthest point.
- **path**: local tangent plane from first valid fix: `path_m` = Σ steps < 80 m over valid fixes (flight 1 airborne window if any else whole log); `max_out_m`; `max_speed_ms`; `cruise_speed_ms` (median ground speed while airborne & > 2 m/s); `peak_agl_m`.
- **battery**: primary `Inst==0` (or lowest float). `volt_start` = first value in first armed window; `volt_min`; `volt_min_airborne` (min over airborne windows if any); `volt_end`; `current_mean/max`; `mah` = max CurrTot − min; `rem_pct` min/max; `voltR_plateau`: longest constant run of `VoltR` (diff==0) among runs ≥ 5 s → (value, t0, t1); `runs_below_low`: contiguous runs (sample gaps ≤ 0.5 s) where Volt < BATT_LOW_VOLT and t ≥ first armed window start → list `{t0,t1,dur}`; `failsafe_events`: ERR `FS_BATT` (subsys 6) + MSG text contains "Battery Failsafe" or "Battery 1 is critical"/"Battery 1 is low" → dedupe within 1 s by t: `{t, text, phase}` where phase = "airborne" if inside any flight window (start..end) else "post-impact"/"after".
- **motors**: from `motor_pct_matrix`: cruise % = mean over airborne window excluding final 60 s; final 10 s per-channel means; saturation seconds where ≥ 90 (count samples × median dt); thrust-loss MSG count.
- **vibe**: VIBE rows grouped by `IMU`; per IMU: mean X/Y/Z, max of sqrt? Report uses per-axis values; use mean of columns VibeX/Y/Z and max over axes; `peak_z` = max VibeZ; clip: per IMU first, last, delta, and value just before/after impact; peak time.
- **attitude**: use ATT rows within flight windows (excluding last 5 s); roll/pitch/yaw mean/std; tilt_max = max(|roll|, |pitch| roll-over? define as max sqrt(roll²+pitch²) or max absolute — use max abs of roll/pitch); rest = ATT rows after last flight end (or after impact) → mean roll/pitch/yaw + std.
- **gps** per receiver `I`: status counts, fix_pct (Status>=3 with NSats>0), sats min/max (where status>=3; treat 0 excluded? use rows with status>=3), hdop min/max excluding >=90, hacc/vacc from GPA max (per instance if I exists else all), lost-fix runs: contiguous `Status<3 or NSats==0` with sample gaps <1 s → duration = last-first; jumps: compare receiver valid fixes vs EKF POS (`POS.Lat/Lng`) using `np.searchsorted` nearest within 0.6 s → gap; contiguous > 100 m runs → `{t0,t1,dur,max_gap}`; primary changes = EV name `GPS_PRIMARY_CHANGED` count; glitch msgs = MSG contains "GPS Glitch".
  innovation: XKF4 columns `SV/SP/SH/SM`; max over rows with sec inside armed windows; `outliers` = count of rows where max ratio > 10.
- **rc**: protocol = first MSG starting "RC Protocol: " → after colon; RCI2 Flags column: % flags==1; radio errors = ERR subsys 2 or 5 count; params `FS_THR_ENABLE`, `FS_GCS_ENABLE`, `RSSI_TYPE`, `CAM1_TYPE`/`CAM2_TYPE`; `rcin_activity` = RCIN C1..C4 range.
- **ekf**: lane_switches = count of MSG starting "EKF3 lane switch"; ekf_failsafe = count ERR subsys 17 + MSG "EKF Failsafe" + MODE reason EKF_FAILSAFE.
- **fall/impact**: use `vertical_speed` over first flight with outcome fell: detect_fall → height_m = AGL at start − AGL at end; mean/max vs; impact t = end of fall index where VIBE Z peaks nearest within ±3 s; vibe_peak = max over IMUs at that time.
- **lidar baseline** from series.

- [ ] **Step 1: Tests** — `tests/test_metrics.py`: synthetic minimal logs for battery plateau detection (`VoltR` `[50]*10 + [51.1]*50 + [30,20]`), `runs_below_low` (contiguous threshold runs), fall metrics synthetic; plus golden (slow) asserts from spec §10 (00000001: voltage 58.9/21.4, VoltR plateau 51.10 & 1554–3382 ±5 s, clip delta 75/74/94, lane switches 128, rest pitch −37.7±0.2, cruise speed 15.0, max out 48,288±50, vibe peak 119.4; 00000003: clip delta IMU2 7034, lane 359, GPS1 lost 165.4±1 s, GPS2 end gap 7,430±100 m, GPS2 jumps first 1,723.3±2 s, min volt 14.2, bay failsafe ±; log1/log2/log3 metrics from §3.1).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** `metrics.py` (helper `_nearest_index`, `_run_intervals`). **Step 4: Run** fast+slow + ruff → PASS. **Step 5: Commit** `feat(core): compute flight metrics from parsed logs`.

---

### Task 6: Chart series + downsampling (`core/downsample.py`)

**Files:** Create `src/flightlog/core/downsample.py`; Test `tests/test_downsample.py`.

**Interfaces — Produces:**
```python
def downsample(t: np.ndarray, *ys: np.ndarray, max_points: int = 1200)
    -> tuple[np.ndarray, ...]            # min-max bucket preserving shape; None passthrough
def build_series(p: ParsedLog, seg: Segments) -> dict
    # {"t_unit":"s","alt":{"t":[..],"baro_amsl":[..],"gps_amsl":[..],"ekf_agl":[..],"lidar":[..]},
    #  "speed":{"t":[..],"ground":[..],"vertical":[..]},
    #  "voltage":{"t":[..],"measured":[..],"resting":[..],"low":45,"crt":42},
    #  "current":{"t":[..],"amps":[..]},
    #  "motors":{"t":[..],"mean":[..],"min":[..],"max":[..],"per_motor":{...}},
    #  "vibe":{"t":[..],"imu0":[..],...} ,
    #  "att":{"t":[..],"roll":[..],"pitch":[..],"yaw":[..]},
    #  "gps":{"t":[..],"nsats":[..],"hdop":[..]}}
```
- Downsampling: split into `max_points//2` buckets; per bucket keep first & last point (or min/max) → simple deterministic stride with min/max envelope. Lists must contain `None` for NaN (JSON-safe) — convert NaN → None at end (`_jsonable`).
- [ ] **Step 1: Tests**: `test_downsample_preserves_peaks` (sine + impulse: peak present, len ≤ max_points), `test_build_series_keys` (synthetic log has expected keys and aligned lengths), `test_series_json_safe` (no NaN floats in lists).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**. **Step 4: Run + ruff** → PASS. **Step 5: Commit** `feat(core): add downsampled chart series builder`.

---

### Task 7: Checks framework + power checks

**Files:** Create `src/flightlog/core/checks/__init__.py`, `src/flightlog/core/checks/power.py`; Test `tests/test_checks_power.py`.

**Interfaces — Produces:**
```python
@dataclass
class Finding:
    id: str; group: str; title: str; status: str; summary: str
    evidence: list[str]; metrics: dict = field(default_factory=dict)

@dataclass
class Context:
    p: ParsedLog; seg: Segments; m: dict   # m = compute_metrics(...)["metrics"]
    def param(self, name, default=None)

def run_checks(ctx: Context) -> list[Finding]   # registry: CHECKS: list[callable[[Context], Finding]]
def check(fn): ...                               # decorator registering into CHECKS
```
Group = module name for the finding's `group` (power → "power"; gps → "navigation"? use group names = scorecard group keys: `navigation`, `rc`, `power`, `propulsion`, `vibration`, `attitude`, `flight`, `integrity`).

Power findings (ids, titles, logic from spec §7.4): `power.voltage_range`, `power.failsafe_fired`, `power.current_sensor`, `power.sag_compensation`, `power.critical_action`, `power.capacity_usage`, `power.peak`. Each returns a `Finding` with `status`, evidence strings with numbers. Unknown when data missing: evidence e.g. "voltage not logged".
- [ ] **Step 1: Tests** (`tests/test_checks_power.py`) with synthetic `Context` (make_log + manual `m` dict):
  - failsafe_fired: low-crossing run of 15 s with no FS_BATT → FAIL; with FS_BATT event inside → PASS; no param → UNKNOWN.
  - current_sensor: monitor 4 + current 0.05 + sag 10 V → FAIL; monitor 3 → UNKNOWN ("voltage-only").
  - sag_compensation: FS_VOLTSRC 1 + dead current + plateau evidence → FAIL mentioning plateau value/duration; FS_VOLTSRC 0 → PASS.
  - critical_action: CRT_ACT 0 → CAUTION; 1 → PASS.
  - capacity_usage: RemPct 99 with min volt 21 → FAIL; RemPct 255 → UNKNOWN.
  - voltage_range: critical → FAIL, low only → CAUTION, above → PASS.
  - every Finding: status in allowed set; ≥1 evidence string.
- [ ] **Step 2: run → FAIL. Step 3: implement** framework + `power.py` per spec table. **Step 4: run + ruff.** **Step 5: commit** `feat(checks): add checks framework and power checks`.

---

### Task 8: GPS + RC checks

**Files:** `src/flightlog/core/checks/gps.py`, `rc.py`; Test `tests/test_checks_gps_rc.py`.

GPS checks (`group="navigation"`): `gps.fix_quality`, `gps.loss`, `gps.glitch`, `gps.position_consistency`, `gps.ekf_innovations`, `gps.primary_changes`, `gps.jamming_signature`, `gps.second_receiver` — rules per spec table. `gps.jamming_signature` aggregates previous results (use ctx.m / previous findings via helper `findings_for(ctx, ids)` from registry result? simplest: `checks/__init__.py` runs sequentially and stores `ctx.findings` dict as it goes so later checks can read earlier ones).
RC checks (`group="rc"`): `rc.receiver_present`, `rc.valid_input`, `rc.radio_errors`, `rc.failsafe_config`, `rc.link_quality_logged`, `rc.jamming_verdict`.

Tests: synthetic contexts covering:
- fix_quality PASS/FAIL; loss with lost_fix_s>0 → FAIL; position jump list → FAIL/CAUTION; innovation ratios / outliers; second_receiver implausible (sats 50–60, hdop 0.2) → FAIL; jamming clean vs interference.
- rc receiver protocol None → FAIL; link_quality_logged with RSSI_TYPE 0 → UNKNOWN and summary mentions "cannot be determined"; FS_THR_ENABLE 0 & FS_GCS_ENABLE 0 → CAUTION.
- [ ] Steps as Task 7 (test → fail → implement → pass → commit `feat(checks): add GPS and RC link checks`).

---

### Task 9: Vibration/EKF + attitude checks

**Files:** `src/flightlog/core/checks/vibration.py`, `attitude.py`; Test `tests/test_checks_vibe_att.py`.
Findings: `vibration.level`, `vibration.clipping`, `vibration.lane_switches`, `ekf.failsafe`, `vibration.post_impact`; `attitude.stability`, `attitude.heading`, `attitude.ending`, `attitude.turn_kicks`. Rules per spec.
Tests: levels PASS (<30) / CAUTION (30–60) / FAIL (>60); clip_delta>0 → FAIL; lane_switches 128 → CAUTION; ekf_failsafe present → FAIL; rest tilt 37.7 → ending FAIL; turn kicks synthetic pitch spike 20° within 1 s → CAUTION.
Steps → commit `feat(checks): add vibration, EKF and attitude checks`.

### Task 10: Propulsion + flight checks

**Files:** `src/flightlog/core/checks/propulsion.py`, `flight.py`; Test `tests/test_checks_motor_flight.py`.
Findings: `propulsion.saturation`, `propulsion.imbalance`, `propulsion.thrust_loss`, `propulsion.hover_power`; `flight.outcome`, `flight.speed_discipline`, `flight.completion`.
`flight.outcome` returns one Finding per flight or aggregated? Spec says "per-flight" — implement as one Finding per flight (`id="flight.outcome"` plus metrics contains `flight: n`); registry allows multiple findings with same id? Make ids unique by suffix `flight.outcome.1` etc; scorecard groups aggregate by group so fine. Keep `id="flight.outcome"` and `metrics={"flight": n}`; the runner allows duplicates.
Tests per spec rules (saturation, thrust loss MSG count, imbalance final spread, speed discipline vs LOIT_SPEED, completion open window → FAIL).
Steps → commit `feat(checks): add propulsion and flight checks`.

### Task 11: Integrity checks

**Files:** `src/flightlog/core/checks/integrity.py`; Test `tests/test_checks_integrity.py`.
Findings: `integrity.splice`, `integrity.timers`, `integrity.gps_alt_source`, `integrity.voltage_sag`, `integrity.climb_feasible`.
Implementation notes: gps_alt_source: interpolate baro AMSL & GPS Alt (primary, valid) on 1 Hz grid inside first flight; subtract rolling 60 s mean (min_periods 5) from both; Pearson r on residuals; PASS r<0.8, CAUTION 0.8–0.95, FAIL ≥0.95. voltage_sag: 1 Hz interpolate Volt (primary) & `CTUN.ThO` (else mean motor pct) inside airborne windows; compute differenced series; if std(throttle) < 2 (% or normalised) → UNKNOWN; r = corr(diff(V), diff(thr)); PASS r ≤ −0.5, CAUTION −0.5<r≤−0.2, FAIL > −0.2. climb_feasible: `MOTB.LiftMax` min while climbing (AGL rising > 0.5 m/s) sustained: if LiftMax < 0.6 while AGL > 300 and rising → FAIL "not credible" with numbers; if MOTB missing → UNKNOWN.
Tests synthetic + golden (slow): 00000003 climb_feasible FAIL, 00000001 FAIL/pass; gps_alt correlation synthetic copied→FAIL.
Steps → commit `feat(checks): add recording integrity checks`.

### Task 12: Verdict, fixes, narrative

**Files:** `src/flightlog/core/verdict.py`, `src/flightlog/core/narrative.py`; Test `tests/test_integrity_verdict.py` (verdict part) + `tests/test_narrative.py`.
Interfaces:
```python
GROUPS = [("navigation","Navigation & GPS"),("rc","RC link"),("power","Power & safety net"),
          ("propulsion","Propulsion"),("vibration","Vibration & EKF"),("attitude","Attitude & control"),
          ("flight","Flight & ending"),("integrity","Recording integrity")]
def scorecard(findings) -> list[dict]        # [{group,title,status}]
def make_fixes(findings) -> list[dict]       # [{priority,title,detail,from}]
def headline(findings, scorecard, flights) -> dict   # {verdict,title,summary}
def what_happened(analysis_like) -> str              # in narrative.py
```
Rules: group status aggregation per spec §7.4; fixes mapping table spec §7.5 (implement entries for all named checks with formatted detail from evidence/numbers; dedupe by check id); generic fix for FAIL groups uncovered; sort CRITICAL→HIGH→MEDIUM.
Tests: group aggregation cases; fixes priority/sort; headline verdict precedence; narrative contains numbers.
Steps → commit `feat(core): add scorecard, fixes, narrative and headline`.

### Task 13: Pipeline, CLI `analyse`, golden suite

**Files:** `src/flightlog/core/pipeline.py`, `src/flightlog/cli.py`, `src/flightlog/__main__.py`; Tests `tests/test_golden.py`, `tests/test_cli.py`.
Interfaces:
```python
def analyse_file(path: str, progress=None) -> dict   # full Analysis JSON (schema 1)
def build_analysis(p, seg, m, findings, series, ...) -> dict   # model assembly (in pipeline)
```
CLI: `flightlog analyse <log.bin> [-o out.json]`, `flightlog version`; exit codes 0/1/2; prints JSON to stdout when no `-o`.
Model assembly per spec §6 (`schema`, `id` = sha[:16], `file`, `identity`, `config` (curated param list), `segments`, `flights`, `metrics`, `markers`, `series`, `events` (with severity & phase), `checks`, `scorecard`, `fixes`, `headline`, `warnings`).
`test_golden.py` (slow): run `analyse_file` on all five logs and assert the §10 golden numbers + key statuses (e.g. 00000001: contains FAIL on `power.sag_compensation`, `power.current_sensor`, `attitude.ending`; `power.failsafe_fired` not PASS; `rc.link_quality_logged` UNKNOWN; 00000003: `gps.second_receiver` FAIL, `gps.position_consistency` FAIL, `gps.loss` FAIL, `ekf.failsafe` FAIL, `integrity.climb_feasible` FAIL, `vibration.clipping` FAIL; log1: `rc.link_quality_logged` UNKNOWN and no `propulsion.thrust_loss` FAIL; log2: `propulsion.thrust_loss` FAIL, `vibration` PASS; log3: `attitude.ending` FAIL).
`test_cli.py`: `analyse` writes valid JSON to temp file; bad path exit 1.
Steps: write tests → fail → implement pipeline/cli → run fast + slow + ruff → commit `feat: analyse pipeline, CLI and golden tests`.

---

## Self-review notes

- Spec coverage for Plan 1: §3.3 items 1–18 → tasks 2–11; §6 model → task 13; §7.1–7.5 → tasks 2–12; §10 engine tests → tasks 3–13. PDF (§8), web server/UI/history/packaging (§4, §5.4–5.7, §9) = Plans 2–3.
- No placeholders; all test files contain concrete assertions; all new types/functions are introduced before use.
- Naming consistency: `Finding.status` uses `"PASS"|"CAUTION"|"FAIL"|"UNKNOWN"`; group keys match `GROUPS`.
