# FlightLog — Forensic ArduPilot Flight-Log Analyser

- **Date:** 2026-12-17 (rev. 2 — 2026-12-18, after full data-analysis pass over all five `.BIN` logs)
- **Status:** Approved design, revised by data pass; ready for implementation plan
- **Project root:** `~/Desktop/km/flightlog/` (new git repo; existing `~/Desktop/km/analysis/` scripts and reports are untouched)

## 1. Problem & goal

Every trial produces an ArduPilot DataFlash `.BIN` log. Reading one today means hand-picking
time windows in Python scripts and hand-writing findings into a PDF. The goal is a single
offline application: **drop a `.BIN` file, get the complete forensic read-out** — what the
aircraft did, what each system did, what failed, and what to fix — with a modern UI and a
one-click PDF report.

Success means: given any of the five existing logs, the tool reproduces the facts the logs
actually contain (Section 3 — checked field-by-field against the raw data, including places
where the hand-made PDFs were imprecise), and works on new logs without per-log edits.

## 2. Scope

### 2.1 In scope (v1)

- Input: any ArduPilot DataFlash `.BIN` log. ArduCopter (4.x) is the verified target; other
  ArduPilot vehicles decode and get generic checks with a "generic profile" note.
- Automatic analysis: identity, boot/armed/airborne segmentation, flight phases and events,
  metrics, rule-based checks, scorecard, ranked fixes, narrative headline.
- Deliverables per analysis:
  - Interactive analysis view in a local web UI (12 sections, Section 4).
  - One-click PDF report in a new light "dossier" print design (Section 8).
  - Analysis JSON export (versioned model, Section 6).
- Modes: browser UI (default), CLI `report` / `analyse`.
- Distribution: self-contained single-file executables per OS. Fully offline: no internet, no
  CDN, no Python install, no installer.
- History of the last 20 analyses, stored locally.

### 2.2 Out of scope (v1)

- Non-DataFlash formats (`.tlog`, PX4 `.ulg`), live telemetry, log editing/replay.
- Multi-user/server deployment, accounts, cloud sync.
- Native mobile apps.
- Code signing / notarisation (documented Gatekeeper/SmartScreen workaround instead).
- LLM-generated narrative (narrative is deterministic templates, fully offline).
- Offline street-map tiles for the route chart (route plotted on a local tangent-plane grid
  with scale bar and north arrow; optional map background deferred).

### 2.3 Constraints

- Offline-first on Windows, macOS and Linux.
- Single-file executables; no external runtime dependency on the target machine.
- Deterministic, rule-based results — every number traceable to the log; no estimation.
- Minimal dependency surface: `pymavlink`, `numpy`, `reportlab`, `matplotlib` (runtime);
  `pytest`, `ruff`, `pypdf` (dev/test only).

## 3. Reference corpus (verified against raw data, 2026-12-18)

Five logs were decoded field-by-field, and each claim in the five existing PDFs was checked
against the raw values. This section records **what the data actually says**; these numbers
become the golden tests. Where a hand report and the data disagree, the data wins (noted).

### 3.1 The five logs

| Log | Bytes / span / records | Vehicle | What actually happened | What the analysis must surface |
|---|---|---|---|---|
| `00000001.BIN` | 452,132,864 / 17,536 s / ~1.75 M | HEXA/X, CubeOrange+, ArduCopter 4.7.2; GPS UTC 2026-12-05 13:39:04 (GWk 2447) | Armed 2.95 s → disarmed 17,387.3 s. Airborne 7.4 → impact 3,381.0 s (56 min); rests 3 h 56 m at 37.7° nose-down (roll −3.5°, yaw 170.1°, σ 0.04°). Path 49.1 km, max out 48,288 m; GPS-median cruise 781.8 AMSL (622 AGL) at 15.0 m/s; max speed 16.79; fall 598 m at ~12.2 m/s (XKF VD) | Pack measured `Volt` 58.9 → 21.4 V at impact (min 21.41, end 5.85; `CurrTot` 23.1 mAh, `Curr` ≤ 0.11 A, `RemPct` stuck 99). Resting estimate `VoltR` — the source `BATT_FS_VOLTSRC=1` checks — sits in **stale plateaus** (57.57 V 6–391 s · 55.55 392–472 · 54.71 473–640 · 54.35 749–1,467 · 51.57 1,467–1,554 · **51.10 V 1,554–3,382 s**) because the resistance estimate skips when current ≤ 0. First `Battery 1 is critical 29.50V` + ERR `FS_BATT:1` only at **3,392.0 s — 11 s after impact** (`BATT_FS_CRT_ACT=0` anyway). 128 `EKF3 lane switch` msgs; VIBE peak 119.4/119.4/129.3 at impact; clip counters 0 in flight → 75/74/94 at impact; IMU2 VibeZ mean 10.3 vs 5.5 (max 129.3, 53 in flight); RC "RC Protocol: None"; `FS_THR_ENABLE=0`, `FS_GCS_ENABLE=1` (GCS failsafe ×2 at 843.5/856.5 s), `RSSI_TYPE=0`; GPS clean (Status 4: 86,173 / 3: 1,509; 24–32 sats; HDop 0.42–0.58; HAcc 0.12–0.78; VAcc 0.17–0.66); crash-disarm MSG `AngErr=36>30` + ERR `CRASH_CHECK:1` at **17,387.3 s** (4 h after impact) followed by 5 PreArm refusals and mode changes 17,383–17,478 s. Params: `BATT_MONITOR=4`, LOW 45 / CRT 42, LOW_TIMER 10, FS_LOW_ACT 2, FS_CRT_ACT 0, FS_VOLTSRC 1, CAP 50000, `LOIT_SPEED=15`, `LAND_SPD=0.5`, `MOT_THST_HOVER=0.367`, `MOT_PWM 1000/2000` |
| `00000003.BIN` | 86,966,272 / 3,011.45 s / 2 GPS instances | HEXA/X, CubeOrange+, ArduCopter 4.7.2; GPS1 UTC 2026-12-10 05:12:14 (GWk 2448) | 15 boot banners with continuous timers (0 restarts; single FMT/PARM block). Armed windows 4.6–103.9 (99.3 s), 154.3–164.3 (10.0), 172.2–528.2 (356.0), **1,344.2 → end (open)**. F1 short hover flight (84 s airborne, ~10 m, 54 % power, landed/disarmed); F2 ground motor spin (bench, 10 s); F3 clean — 354 s, peak ~110–118 m rel, 634 m out, 56 % power, landed (batt 54.0 V); F4 1,665 s airborne, recorded peak ~3,026–3,032 m AGL (3,223 AMSL) at t≈2,588 | F4: GPS1 no-fix **165.4 s (1,520.5–1,685.9)** + 4.8 s (1,792.3–1,797.1); then **GPS1 fix jumps 329 km** from EKF `POS` around ~1,690–1,720 while still claiming Status 4 / 14 sats; EKF failsafe at 1,723–1,724 (ERR `FS_EKFINAV`, LAND reason `EKF_FAILSAFE`); 359 lane switches; 16 `GPS_PRIMARY_CHANGED`; GPS2 (instance 1): 50–60 sats, HDOP fixed 0.20, `GWk=0`, Status 5→1, gap vs POS first >100 m at 1,723.3, max 329 km at 1,757, **end 7,430 m**; 23 MODE changes; **battery failsafe at 1,909.0** (RTL reason `BATTERY_FAILSAFE`; ERR `FS_BATT:1` twice 1,909/2,211) after **11.0 s continuous < 45 V** (runs 9.0 s then 11.0 s — `BATT_LOW_TIMER=10`); pack min 14.2 V; uncontrolled descent ends at GPS `VZ` 19.6 m/s, **log ends mid-fall** at 3,011 s (armed, open); **IMU2 VibeZ peak 195 m/s², clip counter 7,034** (IMU0/1 = 0) — missed by the hand report; XKF4 max SV 8.06 / SP 291 / SH 131 / SM 1.54 (SP/SH blow-ups coincide with GPS loss). `BATT_MONITOR=3` (voltage-only → `Curr` NaN, `VoltR` 0, `RemPct` 255); `FS_VOLTSRC=0`, LOW 45 / CRT 43, LOW_ACT 2 / CRT_ACT 1, CAP 60000; `FENCE_ENABLE=0`, ALT_MAX 1000 |
| `2026-11-07 12-16-30.bin` | 140,360,626 / 861.3 s | OCTAQUAD/X, CubeOrangePlus, SBUS, TF03 lidar; UTC 2026-11-07 06:46:30 (GWk 2443) | Single banner at 6.2 s (after 6 s of motor-test MSGs). Armed windows **398.0–436.2 (38.2 s)** and **556.4–582.6 (26.2 s)**; lidar baseline 0.37 m → AGL max **0.31 / 0.24 m** — bench runs, no flight | 9 "starting motor test" MSGs 0.0–69.5 s; **no battery / thrust-loss / mag messages at all** (the old summary PDF copied those from log 2 — data wins); IMU1 clip counter starts at 3 and stays 3; pack peak 115.5 V / 196 A (Inst 0; Inst 1 = 24.3 V flat), 559.5 mAh; GPS 808 samples all Status 4, 32 sats, HDop 0.48–0.52; XKF4 max SV 0.14 / SP 0.04 / SH 0.17 / SM 0.28; `BATT_LOW_VOLT=98`, `CRT=0`, `LOW_ACT=0`, `FS_THR_ENABLE=0`, `FS_GCS_ENABLE=0`, `RSSI_TYPE=0`, `SERIAL4` protocol 9 @115200, `RNGFND1_TYPE=27` down, `EK3_RNG_USE_HGT=-1`, `VISO_TYPE=0`, `CAM1/2_TYPE=0` |
| `2026-11-07 14-05-07.bin` | 109,322,579 / 359.8 s | same | Banner at 0.2 s + **burst of 3 at 333.16–333.32 s** (4 total; timers continuous); sensor data **ends at 128.0 s** (only RTC/MSG afterwards; GCS connect 330.7 s). Armed window **3.2–113.1 (109.9 s)**; AGL max **2.97 m** (raw 3.34 − baseline 0.37) — clean hover | Battery low **95.44 V at 87.1 s** ("used 3,413 mAh", ERR `FS_BATT:1`; `BATT_LOW_VOLT=98`); `RemPct` 100→0; pack peak 113.6 V / 261 A; 4,554.6 mAh; **thrust loss ×2 at 110.9 / 112.6 s** (ERR `THRUST_LOSS:1`); mag check 218>100; e-stop 108.1, disarm 113.1; GPS 637 samples Status 4, 32 sats, HDop 0.50–0.54, HAcc 0.39–0.49, VAcc 0.64–0.88; XKF4 max SV 0.29 / SP 0.05 / SH 0.19 / **SM 1.94** (mag rejected) |
| `2026-11-07 15-09-51.bin` | 223,772,672 / 466.7 s | same | UTC 09:39:51; 1 banner; armed windows **11.3–122.2 (110.9 s)** and **346.9–377.4 (30.5 s)**; lidar baseline 0.36 → flight 1 AGL max **2.90 m**, hop **0.93 m** → **tip-over** | `Crash: Disarming: AngErr=178>30` + ERR `CRASH_CHECK:1` at 377.4; after tip lidar pins **180.00** (Stat 4→3); VIBE max **153.9**; clip deltas **184/182/60**; pack 99.6→0 V (at end 0), `Curr` max 1,325; PreArm mag 415/109/110>100; GPS clean 1,309 samples Status 4, 32 sats, HDop 0.46–0.60; XKF4 max SV 1.01 / SP 0.16 / SH 0.37 / SM 1.43; e-stop 374.1, disarm 377.4 |

### 3.2 Extraction catalogue (what every report contains, hence what the engine produces)

- Header/identity: firmware, board, frame, UTC window, span, records, boot banners, message
  counts, relevant parameters, primary battery instance.
- Segments: boot banners vs timer resets; armed windows; **airborne episodes** inside armed
  windows; bench vs flight; rest/post-flight ground periods; "open at end".
- Flight phases & markers: takeoff, climb, cruise, descent, fall (down-positive vertical
  speed), impact, rest, landing, tip-over, crash-check disarm; speed discipline.
- Motion: path length (step < 80 m), max out, bearing, altitude cross-sources (baro, GPS,
  EKF/POS, lidar with baseline), vertical speed, impact VIBE spike, rest pose/duration.
- GPS/EW: fix %, satellites, HDOP, HAcc/VAcc, lost-fix seconds, glitch msgs, EKF innovation
  ratios, primary changes, **position consistency vs EKF (jumps)**, GPS2 divergence/trust,
  jamming verdict or "not determinable".
- RC/EW: protocol, valid-input/failsafe flags, radio errors, stick activity, failsafe config
  (`FS_THR_ENABLE`, `FS_GCS_ENABLE`), whether link quality is logged (`RSSI_TYPE`), camera/
  VTX config, verdict or "not determinable".
- Power: measured `Volt` range, resting estimate `VoltR` plateau (sag source), current, mAh,
  capacity, thresholds, actions, low-timer run, failsafe timing (airborne vs post-impact),
  current-sensor health, peak V/A, thrust-loss.
- Propulsion: cruise %, saturation duration, per-motor imbalance, thrust-loss warnings,
  motor-test counts, `MOTB` lift/throttle stats.
- Vibration/EKF: per-IMU VIBE levels, **cumulative clip-counter deltas (flight vs impact)**,
  lane switches (MSG count canonical), innovation ratios, impact, rest.
- Attitude/control: tilt range/stability, heading, rest pose, crash-check disarm, turn kicks.
- Events: MODE (name + reason), EV (LogEvent name), ERR (subsystem + code), MSG — full
  decodable list with severity and phase.
- Integrity: boot/banner classification, duplicate blocks, timer continuity, log truncation,
  source-independence correlations, voltage↔throttle sag, climb feasibility, GPS2 trust.
- Outputs: scorecard, ranked fixes, narrative, charts, route chart, appendix.

### 3.3 Field semantics & engine decisions fixed by the data pass

1. **Armed window ≠ flight.** `00000001` stays armed 2.95 → 17,387.3 s: after the 3,381 s
   impact it lies crashed on the ground *still armed* for ~4 h until `Crash: Disarming` /
   DISARMED at 17,387.3 s, then GCS/RTL mode changes and 5 PreArm refusals. The tool must
   separate **armed windows** from motion-derived **airborne episodes** (takeoff → landing /
   impact / rest). Armed window end = EV `DISARMED(11)` (not `MOTORS_ESTOP(54)` — using 11
   reproduces the report durations 38.2/26.2 s, 109.9 s, 110.9/30.5 s, 356.0 s).
2. **`BAT.Volt` vs `BAT.VoltR`.** `Volt` = measured voltage; `VoltR` = *estimated resting
   voltage* (`voltage + current×resistance`). `BATT_FS_VOLTSRC=1` makes the failsafe check
   `max(Volt, VoltR)` (= `VoltR`). ArduPilot's `update_resistance_estimate()` returns early
   when current ≤ 0, so with a dead current sensor (`BATT_MONITOR=4`, `Curr≈0`) `VoltR`
   **sticks at stale plateaus** — the hand report's "frozen at 54.7 V for the entire flight"
   is wrong: the plateaus were 57.57/55.55/54.71/54.35/51.57/**51.10 V** (last one for 30 min).
   The engine reports the plateau value/duration as evidence, never a hard-coded number.
3. **Failsafe checks need a sustained-low test + phase.** Low-voltage failsafe fires after
   `BATT_LOW_TIMER` seconds continuously below the threshold (`00000003`: runs of 9.0 s then
   11.0 s, failsafe at 1,909.0). `00000001`'s first critical/failsafe is at 3,392.0 s —
   *11 s after impact* — because `VoltR` only dropped then; with `BATT_FS_CRT_ACT=0` it had
   no action anyway. Airborne vs post-impact failsafe events are reported separately.
4. **`BATT_MONITOR` types matter.** `3` = voltage-only: `Curr` NaN, `VoltR` 0, `RemPct` 255 →
   "no current sensor fitted" (not "dead sensor"); `4` = analog V+I (00000001); `9` =
   DroneCAN (bench logs, `BAT` has **two instances**: Inst 0 = main pack 99–115 V, Inst 1 =
   24.3 V flat, 0 A). Primary pack = Inst 0; other instances ignored in checks.
5. **UTC** = GPS `GWk`/`GMS` (ms of week) − 18 s leap on an instance with valid `GWk`
   (GPS2 in `00000003` has `GWk=0`); `RTC.Epoch` (µs, 1/s) as fallback (can drift a few s).
   Verified: 2026-12-05 13:39:04, 2026-12-10 05:12:14, and 06:46:30 / 08:35:07 / 09:39:51.
6. **GPS fields**: `Status` 4 = DGPS (3D+SBAS), 3 = 3D fix, 1 = no fix; `HDop` shows
   `99.99` when no fix; `NSats` 0 possible. GPS2 in `00000003` claims 50–60 sats and a fixed
   HDOP 0.20 — implausible. **Position consistency**: compare each receiver (valid Status
   ≥ 3 only) to EKF `POS` — `00000003` GPS1 jumps 329 km around ~1,690–1,720 s, GPS2 at
   1,723.3 s (first >100 m; max 329 km at 1,757; end 7,430 m). Exclude no-fix rows from
   any receiver-to-receiver comparison (they carry frozen/garbage coords).
7. **Innovation ratios (XKF4 SV/SP/SH/SM)** are taken as max over armed windows; blow-ups
   during a GPS outage (SP 291, SH 131 in `00000003`) are flagged as outage artefacts in
   evidence, not treated as ordinary values. `SM` = mag rejection, not GPS.
8. **Lane switches** = count of MSG `EKF3 lane switch` (128 and 359 — exactly matching the
   reports). XKF4 `PI` changes undercount (129 / 356) → fallback only.
9. **`VIBE.Clip` is a cumulative clip counter.** Report deltas: 0 in flight → 75/74/94 at
   impact (`00000001`); IMU2 = 7,034 (`00000003`, a real finding the hand report missed);
   IMU1 = 3 at boot, no delta (log 1). Never sum the samples.
10. **Lidar / RFND**: `Dist` carries a ~0.37 m sensor-ground baseline → AGL = `Dist` −
    baseline (baseline = at-rest minimum). Only `Stat == 4` samples and non-tipped periods
    are used: 0.68−0.37=0.31, 3.34−0.37=2.97, 3.26−0.37=2.90 ✓. After a tip-over the lidar
    pins at 180.00 (Stat 4→3) — excluded; during the hop, readings during the tip are
    excluded (report's 0.93 m = pre-tip).
11. **Ground baseline**: take it from pre-liftoff samples (e.g. before the first takeoff),
    not "first 30 s" (`00000001` lifts off at 7.4 s — a 30 s median is +17 m biased). Baro
    AMSL at launch: 159.8 (00000001), 197.0 (00000003); report's 163.4/118 m figures use
    GPS or a different anchor — golden tests use tolerances and the engine documents its own
    definition.
12. **Vertical speed sign**: DataFlash `XKF1.VD` and GPS `VZ` are **down-positive** (≈12–13
    in `00000001`'s fall; 19.62 at the end of `00000003`). Fall = `VD ≥ 3 m/s` for ≥ 2 s
    while AGL drops ≥ 10 m. Impact = end of the fall (VIBE peak 3,381.01 s ✓).
13. **Boots / banners**: `00000003` has 15 `ArduCopter V` banners with backward-free timers;
    `log2` has 4 banners (0.16 + burst at 333.16–333.32 s), timers continuous, **sensor data
    ends at 128.0 s**, only RTC/MSG to 359.8 s. `log1`'s first banner is at 6.2 s after 6 s
    of motor-test MSGs. Count banners; `timer_resets` from backward TimeUS jumps; do not call
    a burst a "restart" without a timer reset.
14. **Motor %** uses `MOT_PWM_MIN/MAX` from params (1000/2000, except `00000003` 1050/1950).
15. **Correlations that are usable**: voltage vs `CTUN.ThO` (or first-differences) is the
    meaningful sag test in flight (`00000003`: r = −0.68 level, −0.76 on diffs); raw
    Volt-vs-mean-RCOU is weak there (−0.25) and ≈ 0 on the DroneCAN bench logs (BMS
    smoothing) → degrade to N/A when throttle variance is low. Baro-vs-GPS altitude
    correlation must be done on **detrended residual/difference noise**, not raw levels (raw
    levels r≈1 for any two altimeters); report's +0.21 is method-sensitive (we got 0.48 on
    diffs), so threshold only for near-copy (r ≥ 0.95) and disclose the method.
16. **Events decode**: ERR subsystem 24 `EKF_PRIMARY` carries the primary index in ECode
    (0/1/2) and pairs with lane switches; `GPS:2` = glitch, `GPS:0` = cleared; `FS_BATT:1` +
    MSG "Battery Failsafe" at 3,392.0 (`00000001`) and 87.1/1,909.0/2,211.3; `CRASH_CHECK:1`
    at crash-disarm; `THRUST_LOSS:1` (00000003 ×4, log2 ×2); `FS_VIBE:1` at 3,383.1.
    Mode reasons validated: `BATTERY_FAILSAFE=4` at 1,909.0, `EKF_FAILSAFE=6` at 1,724.2,
    `AUX_FUNCTION=53`, `GCS_COMMAND=2`, `RC_COMMAND=1`.
17. **`ARM` log message** exists but is sparse (1 / 6 / 3 / 2 / 4 rows); EV arming is the
    reliable signal. **`LOG_EVENT` EV 62 = EKF_YAW_RESET`** occurs 129× in 00000001 — not a
    lane switch; only MSG lane-switch lines count.
18. **Hand-report inaccuracies found (do not encode into the tool)**: `00000001` "frozen at
    54.7 V the whole flight" (actual: plateaus ending 51.10 V) and "failsafes never fired"
    (critical failsafe at 3,392.0, post-impact); `log1` summary bullets that belong to
    `log2` (battery low at 87 s, thrust loss ×2, mag check 218>100); "169k clips" in log 3
    (actual clip deltas 184/182/60); `00000003` "3,032 m" (raw 3,026 AGL / 3,223 AMSL) and
    GPS2 "drifts 7.4 km" (after 329 km jumps during the outage, end gap 7.43 km);
    `00000003`'s missed IMU2 195 m/s² / 7,034 clips.

## 4. Product & UX

Working name **FlightLog** — *Forensic flight-log analyser*.

### 4.1 Flow

1. Launch the executable → local server starts on `127.0.0.1:<random port>` (token-protected)
   → default browser opens the UI.
2. **Home**: drag-drop zone ("Drop a `.BIN` flight log here, or click to browse"), a note
   "Runs offline — nothing leaves this machine", and a **Recent analyses** list.
3. Drop/pick file → **Progress** view (stage label + percent):
   `Reading records → Segmenting flights → Computing metrics → Running checks → Building report`.
4. **Analysis view** opens (Section 4.2.3). Header: file name, size, duration, verdict chip,
   **Export PDF**, **Analyse another**.
5. Export PDF → file downloads as `<logname>_flight_report.pdf`.

### 4.2 Screens

#### 4.2.1 Home

- Hero drop zone (drag & drop anywhere on page also works; file picker fallback).
- Recent analyses: name, size, date, verdict chip, duration; click to reopen from cache;
  delete button per entry.

#### 4.2.2 Progress

- Determinate bar with the five stage labels; elapsed timer; cancel button (aborts job, temp
  file deleted). Error state shows reason and a "try another file" button.

#### 4.2.3 Analysis view — left rail + sections

Left rail: section list with a status dot on verdict-bearing sections. Content is one
scrollable column (max-width ~1100 px), sections in this order:

1. **Overview** — verdict banner (colour + icon + verdict word + one-line title), generated
   "what happened" paragraph, 4–6 stat tiles (airborne time, distance / max out, peak height,
   max speed, descent rate / impact if any, pack start→end V), scorecard grid (8 groups,
   status chips), count of fixes by priority.
2. **Flights** — whole-log strip chart: boots, armed windows, flights, ground/bench periods,
   post-impact rest, drawn to scale over log time. Flight cards: index, label (Flight / Bench
   run), UTC + elapsed window, duration, mode(s), peak height AGL/AMSL, max out, top speed,
   motor power %, outcome chip, notes. Altitude + speed chart with event markers.
3. **GPS** — verdict chip (*No jamming signature* / *Interference signature at t=…* /
   *Cannot be determined*); stats grid (fix %, satellites min–max, HDOP range, HAcc/VAcc
   ranges, lost-fix seconds, glitch count, EKF innovation ratios, primary changes, position
   consistency); GPS quality chart over time; GPS2 sub-panel when present (used?, divergence,
   plausibility).
4. **RC link** — verdict chip; rows for protocol, RCI2 valid/failsafe flags, radio errors,
   stick activity, failsafe enables (`FS_THR_ENABLE`, `FS_GCS_ENABLE`), RSSI/link-quality
   logging (`RSSI_TYPE`), camera/VTX config; explicit callout **"What the log cannot
   answer"** when evidence is absent.
5. **Power** — voltage chart with low/critical threshold lines + monitored-vs-measured line
   when sag compensation is on, current chart, stats (start/min/end V, mean/max A, mAh,
   capacity, peak W), checks list (thresholds, failsafe fired?, current sensor health, sag
   source, critical action, charge estimate).
6. **Propulsion** — motor-output chart over flight time (band weakest–strongest + optional
   per-motor lines), cruise vs end bars, per-motor table (cruise %, final %), thrust-loss
   warnings, motor-test count, `MOTB` lift/throttle stats.
7. **Vibration & EKF** — per-IMU VIBE bars and chart with 30/60 lines, clip-counter delta
   (flight vs impact), lane switch/primary-change timeline and per-5-min chart, impact
   spike, rest stillness, EKF innovation test ratios.
8. **Attitude** — roll/pitch/yaw chart, in-flight tilt range/std, heading hold, rest pose
   (tilt + heading), crash-check disarm.
9. **Events** — filter chips (All / Modes / Events / Errors / Messages) + table: time (elapsed
   + UTC), kind badge, decoded name/text, severity; rows with failsafe/crash/error events
   highlighted.
10. **Integrity** — checklist rows with status + evidence: boot banners vs timer resets,
    FMT/PARM blocks, duplicate data blocks, timer continuity, log truncation mid-flight,
    GPS-alt vs baro independence (r), voltage↔throttle sag (r), climb feasibility, GPS2 trust.
11. **Checks & Fixes** — full check list grouped by scorecard group: status chip, title,
    summary, evidence lines with numbers; then ranked fix cards (CRITICAL / HIGH / MEDIUM)
    with title + detail.
12. **Appendix** — aircraft identity (firmware, board, frame), log stats (size, records,
    span, UTC), relevant parameters table, message type counts, method notes.

### 4.3 Design language (app)

- **Theme:** dark "instrument panel": page `#0E1620`, panels `#16212D`, border `#243242`,
  ink `#E8EEF4`, muted `#8FA0B0`.
- **Accents:** cyan `#3FB6C9` (primary/action), amber `#F2A93B` (CAUTION), red `#E5484D`
  (FAIL/critical), green `#3DD68C` (PASS), slate `#8FA0B0` (UNKNOWN). Verdicts always carry
  icon + word, never colour alone.
- **Typography:** bundled OFL fonts (one sans for UI, one mono for numbers/time), tabular
  figures for metrics; fallback `system-ui`.
- **Components:** stat tile (big number + label + sub-line), status chip, section card, data
  table (sticky header, zebra), chart card, callout, fix card, filter chips, toast for
  export errors.
- **Charts:** custom lightweight SVG renderer in `charts.js` (line, area, threshold line,
  band, step, bars, event markers, hover crosshair with nearest sample read-out). No chart
  library, no CDN. All colours from tokens.
- **Layout:** left rail (220 px) + content; below 900 px the rail collapses to a horizontal
  scrolling tab strip; cards reflow 4→2→1 columns.
- **Accessibility:** WCAG AA contrast for text/chips, visible focus rings, semantic HTML
  (`nav`, `main`, `table`, `h1..h3`), keyboard-operable drop zone/file input, `aria-live`
  for progress and toast, reduced-motion preference respected.

### 4.4 Empty & error states

- Wrong file: "This doesn't look like an ArduPilot DataFlash .BIN log" + what was expected.
- Corrupt/truncated log: analyse what was decoded; `warnings` banner "Log ended prematurely
  (truncated)".
- Missing data: check shows `UNKNOWN — not logged`; section shows a small "not logged in this
  log" note instead of empty charts.
- Parse failure: error panel with the exception message and "try another file".
- Upload too large: streamed to disk; only a disk-full/write error is possible and reported.

## 5. Architecture

### 5.1 Components

```
┌─────────────┐   multipart   ┌──────────────────────────────────────────────┐
│  Browser UI │ ────────────► │  Local server (stdlib http.server, 127.0.0.1) │
│  (HTML/CSS/ │ ◄──────────── │  token-gated /api, static SPA assets           │
│   JS, SVG)  │   JSON/PDF    └───────────────┬──────────────────────────────┘
└─────────────┘                               │ in-process
                              ┌───────────────▼──────────────────────────────┐
                              │  Engine (pure Python)                         │
                              │  parse → segments → metrics → checks → model  │
                              │  → narrative → Analysis JSON                  │
                              │  PDF builder (ReportLab + matplotlib)         │
                              │  History store (app-data dir)                 │
                              └──────────────────────────────────────────────┘
```

Single process, single Python package. The server is a thin job runner: upload → temp file →
background thread → engine → cached `Analysis` JSON. The browser never computes analysis; it
only renders the model and visible charts.

### 5.2 Pipeline

```
.BIN ─► Parse (streaming, one pass) ─► Segments/flights/events ─► Metrics ─► Checks ─►
Scorecard + Fixes + Narrative ─► Analysis JSON ─┬─► UI sections
                                                 └─► PDF (ReportLab)
```

### 5.3 Module layout

```
flightlog/
  pyproject.toml
  src/flightlog/
    __init__.py  __main__.py  cli.py  server.py  jobs.py  history.py
    core/
      model.py         # dataclasses for the Analysis model + to_dict()
      parse.py         # DataFlash one-pass reader, identity, params, counts, events, series
      enums.py         # LogEvent, ModeReason, ERR subsystems, Copter modes, vehicle profiles
      segments.py      # boots/armed windows/airborne episodes/bench classification, phases, markers
      metrics.py       # distances, altitudes, speeds, power, motors, vibration, attitude
      checks/          # one module per scorecard group
        __init__.py    # registry + run_all(context) -> list[Finding]
        power.py  propulsion.py  gps.py  rc.py  vibration.py  attitude.py
        flight.py  integrity.py
      verdict.py       # scorecard aggregation, fix ranking, headline
      narrative.py     # deterministic text templates
      downsample.py    # chart-series reducing (LTTB/min-max buckets) & chart spec builder
    pdf/
      report.py  style.py  charts.py
    web/
      index.html  app.js  charts.js  styles.css  tokens.css  fonts/ (OFL + licences)
  tests/
  scripts/build.sh  scripts/build.ps1  scripts/dev.sh
  .github/workflows/build.yml  .github/workflows/test.yml
  docs/superpowers/specs/2026-12-17-flightlog-design.md
```

### 5.4 Local HTTP API

All `/api/*` calls require the per-session cookie set when the browser first opens
`http://127.0.0.1:<port>/?t=<token>` (302 → clean URL). Bind only to `127.0.0.1`.

| Method & path | Purpose |
|---|---|
| `GET /` + static assets | SPA (index.html, js, css, fonts) |
| `POST /api/upload` (multipart, field `file`) | Stream upload to temp file → `202 {job_id, id}` |
| `GET /api/jobs/{job_id}` | `{stage, pct, done, error?, id?}` |
| `GET /api/analysis/{id}` | Analysis JSON (from cache, or re-read after job done) |
| `GET /api/analysis/{id}/pdf` | PDF bytes, `Content-Disposition: attachment; filename="<log>_flight_report.pdf"` |
| `GET /api/history` | `[{id, name, size, analysed_at, verdict, headline}]` |
| `DELETE /api/analysis/{id}` | Remove cache entry + history row |
| `GET /api/health` | `{status:"ok", version}` |

Uploads are streamed to a temp file in the app-data `tmp/` dir; filenames are never used as
paths (entry name is stored as metadata only). Temp file is removed after analysis; the
original is not copied into history.

### 5.5 Storage & history

App-data dir:
- macOS `~/Library/Application Support/FlightLog/`
- Windows `%APPDATA%\FlightLog\`
- Linux `~/.local/share/flightlog/`

Contents: `history/index.json` (ordered list, max 20, LRU-evicted) and
`history/<id>.json` (Analysis JSON). `id` = first 16 hex of the source file's SHA-256 (full
hash is in `file.sha256`). Reopening a history entry renders entirely from the cached JSON.
A "source_path" is stored for display only.

### 5.6 CLI

```
flightlog                              # UI mode: start server, open browser
flightlog serve [--port N] [--no-open]
flightlog analyse <log.bin> [-o out.json]   # run engine, write Analysis JSON
flightlog report  <log.bin> [-o out.pdf]    # run engine, write PDF (default <log>_flight_report.pdf)
flightlog version
```

Exit codes: 0 success, 1 analysis/IO error, 2 usage error. CLI never needs the browser or
the server.

### 5.7 Performance targets

- 452 MB / 1.75 M-record log: ≤ 90 s end-to-end on a laptop; peak RAM ≤ 1.5 GB.
- Charts: ≤ 1500 points per series line (min-max bucket or LTTB downsampling).
- High-rate message types (IMU batch sampler, XKF family, SURF, raw IMU) are aggregated on
  the fly; raw arrays are kept only for low/medium-rate types needed by checks/series
  (GPS, BARO, BAT, POWR, RCOU, MOTB, RCIN, RCI2, ATT, POS, AHR2, VIBE, RFND, CTUN, XKF1,
  XKF4, XKFS, EV, ERR, MODE, MSG, VER, PARM, RTC — whichever exist).
- Progress percentage from file read offset; stage changes at parse→metrics→checks.

## 6. Data model (Analysis JSON)

Single versioned object used by UI, PDF, CLI and history. `schema = 1`.

```jsonc
{
  "schema": 1,
  "id": "9f86d081884c7d65",
  "file": {"name": "00000001.BIN", "size": 452132864, "sha256": "...",
           "analysed_at": "2026-12-17T12:00:00Z", "source_path": "..."},
  "identity": {
    "vehicle": "ArduCopter", "profile": "copter",            // copter|plane|rover|sub|generic
    "firmware": "ArduCopter V4.7.2 (fb773567)",
    "board": "CubeOrangePlus 001F0034 30345109 31393234", "frame": "HEXA/X",
    "utc_start": "2026-12-05T13:39:04Z", "utc_end": "2026-12-05T18:31:20Z",
    "utc_source": "gps", "span_s": 17536.1, "records": 1750000,
    "record_counts": {"ATT": 175000, "...": 0},
    "boot_banners": 1, "timer_resets": 0, "log_boot_delay_s": 59.1
  },
  "config": {"relevant": {"BATT_FS_VOLTSRC": 1, "...": 0}},   // curated param list
  "segments": {
    "boots": [{"start_s": 0, "end_s": 17536}],
    "armed_windows": [{"start_s": 2.95, "end_s": 17387.3, "flight": 1}],
    "airborne": [{"start_s": 7.4, "end_s": 3381.0, "flight": 1}],
    "ground_periods": [{"start_s": 3381.0, "end_s": 17387.3, "kind": "rest-after-impact"}]
  },
  "flights": [{
    "n": 1, "kind": "flight", "mode": "LOITER",
    "start_s": 7.4, "end_s": 3381.0, "start_utc": "...", "duration_s": 3373.6,
    "disarm_s": 17387.3, "armed_window": [2.95, 17387.3],
    "peak_agl_m": 621.96, "peak_amsl_m": 781.8, "max_out_m": 48288, "path_m": 49124,
    "max_speed_ms": 16.79, "cruise_speed_ms": 15.0, "motor_pct_mean": 56,
    "outcome": "fell", "notes": []
  }],
  "metrics": { "site": {}, "battery": {"pack_instance": 0, "source_mode": "volt_resting",
               "collapsed": true, "stale_plateaus": [], "runs_below_low": []},
               "motors": {}, "vibe": {"clip_delta": {}, "clip_before": {}},
               "attitude": {}, "gps": {"receivers": []}, "rc": {}, "ekf": {},
               "impact": {}, "fall": {}, "lidar": {"baseline_m": 0.37} },
  "markers": [{"t": 7.37, "kind": "takeoff", "label": "Lift-off", "flight": 1}],
  "series": {"t": "s", "alt": {"t": [], "baro_amsl": [], "gps_amsl": [], "ekf_agl": [], "lidar": []},
             "speed": {}, "voltage": {}, "current": {}, "motors": {}, "vibe": {}, "att": {},
             "gps": {}, "ekf": {}},
  "events": [{"t": 3330.1, "utc": "...", "kind": "mode|ev|err|msg", "code": "MODE:9",
              "name": "LAND", "text": "...", "severity": "info|warn|error|failsafe", "flight": 1}],
  "checks": [{"id": "power.failsafe_fired", "group": "power", "title": "...",
              "status": "PASS|CAUTION|FAIL|UNKNOWN", "summary": "...",
              "evidence": ["..."], "metrics": {}}],
  "scorecard": [{"group": "power", "title": "Power & safety net", "status": "FAIL"}],
  "fixes": [{"priority": "CRITICAL|HIGH|MEDIUM", "title": "...", "detail": "...", "from": "power.current_sensor"}],
  "headline": {"verdict": "FAIL", "title": "...", "summary": "..."},
  "warnings": ["..."]
}
```

Rules:
- All `*_s` are seconds since first record; UTC fields may be `null` when no GPS/RTC time.
- `status` vocabulary is exactly `PASS`, `CAUTION`, `FAIL`, `UNKNOWN`.
- Every check has ≥1 evidence string containing the measured numbers.
- Chart series include a `t` list aligned by index with each value list; gaps are `null`.

## 7. Analysis engine

### 7.1 Parsing

- `pymavlink.mavutil.mavlink_connection(path, dialect="ardupilotmega")`, `recv_match()` loop.
- Collect: `PARM` dict; `FMT` names (message-name set + field layouts); record counts per
  type; all `MSG`, `EV`, `ERR`, `MODE` (and `RTC`, `VER`, `ARM`) with timestamps and raw
  fields; arrays of selected coordinates for analysis types; streaming aggregates for
  high-rate types (IMU batch samples: clip counters, sums/max for VIBE if needed; XKF series
  downsampled for charts plus sums for innovation ratios).
- Time: `sec = record._timestamp - first_timestamp`; `TimeUS` continuity check for
  `timer_resets` (backward jumps). UTC: from an instance of GPS with valid `GWk`/`GMS`
  (ms of week → UTC, minus 18 s leap); else `RTC.Epoch` (µs); else `null`.
- Identity: firmware from `VER.FWS` / first `MSG` "ArduCopter V…"; board from banner text;
  frame from `MSG` "Frame: …" and/or `FRAME_CLASS`/`FRAME_TYPE` params (name map); vehicle
  family from the firmware prefix (`ArduCopter`, `ArduPlane`, `ArduRover`, `ArduSub`, other →
  generic).
- Boots: `boot_banners` = count of firmware start banner lines (`ArduCopter V…` etc.);
  `timer_resets` = count of backward jumps of TimeUS; banner repeats without resets are
  reported as "banner repeats / possible reboot" (log2 burst at 333.16–333.32 s; 00000003's
  15 banners).
- Battery instances: keep `BAT` per `Inst`; `pick_primary` = lowest instance with the
  highest voltage & non-trivial current capability (Inst 0 in all five logs). Secondary
  instances listed in appendix only.
- Data/format errors are collected into `warnings`, never crash the run.

### 7.2 Boots, armed windows, airborne episodes, flights

- **Armed windows**: start at EV `ARMED(10)`/`AUTO_ARMED(15)`; end at `DISARMED(11)` or next
  arming / end of log (do NOT end at `MOTORS_ESTOP(54)`); merge windows separated by < 0.5 s.
  Fallback when no EV arming: RCOU motor output > 1100 µs for ≥ 1 s (armed) and < 1050 µs for
  ≥ 2 s (disarmed), `armed_source: "inferred"`. Open at log end → `open_at_end: true`.
  Verified windows: 00000001 → 2.95–17387.3; 00000003 → 4.6–103.9, 154.3–164.3, 172.2–528.2,
  1344.2→end; log1 → 398.0–436.2, 556.4–582.6; log2 → 3.2–113.1; log3 → 11.3–122.2,
  346.9–377.4.
- **Airborne episodes** (motion-derived, inside armed windows): takeoff when AGL crosses
  ~1.5 m (or speed > 1 m/s with rising AGL) and stays above 1 m for ≥ 2 s; episode ends at
  landing / impact / rest (AGL back near ground and vertical speed ≈ 0, or impact marker).
  An armed window that stays on the ground after impact yields a `rest-after-impact` ground
  period (00000001: airborne 7.4–3381.0, rest 3381.0–17387.3, still armed).
- **Flight vs bench**: an armed window / episode is a `flight` if max height above ground
  ≥ 1.5 m using the best height source — **lidar AGL** when present (Stat==4, baseline
  subtracted, tip-over readings excluded), else baro/EKF AGL — **or** it ends in
  impact/tip-over/crash-check **or** contains sustained motion; otherwise `bench`.
  Ground baseline: median of pre-liftoff samples (before first takeoff), never "first 30 s".
- **Flight numbering**: flights numbered 1..N in log order; bench runs labelled "Bench run n"
  (cards still shown).
- **Phases/markers** per flight, from altitude AGL, vertical speed (down-positive; XKF1.VD
  or GPS VZ or baro derivative, smoothed over ≥1 s), ground speed, attitude, motors, events:
  - `takeoff`: first time AGL ≥ 1.5 m (or speed > 1 m/s).
  - `climb` / `cruise` / `descent`: sustained AGL trend (≥ +0.5 m/s / within band / ≤ −0.5 m/s).
  - `fall`: vertical speed (down-positive) ≥ 3 m/s sustained ≥ 2 s while AGL drops ≥ 10 m.
  - `impact`: end of a fall, selected at the first of: vertical speed returns near zero,
    VIBE spike ≥ 25 m/s² above flight baseline, ≥ 10° attitude jump within 1 s, clip-counter
    jump. (00000001: VIBE peak 3,381.01 s ✓)
  - `landing`: armed window ends via DISARMED/LAND_COMPLETE with low AGL (< 1.5 m) and no
    impact/tip-over.
  - `tip_over`: MSG "Crash: Disarming" / ERR `CRASH_CHECK` or final rest |roll|/|pitch| ≥ 45°.
  - `rest`: after final disarm/impact until log end, attitude stable (σ tilt < 0.5°).
  - `speed_discipline`: cruise ground speed vs configured limit (`LOIT_SPEED` / `WPNAV_SPEED`
    etc.) when present.
- From the five logs: 00000001 → flight 1 (fell at 3381.0, rest 3 h 56 m, armed until
  17387.3); 00000003 → flight F1 (hover, landed), bench F2, flight F3 (landed), flight F4 (cut off mid-fall, open); log1 →
  bench ×2; log2 → flight 1 (landed, 128.0 s sensor end); log3 → flight 1 (landed), flight 2
  (tip-over 377.4).

### 7.3 Metrics (definitions)

- **Positions**: local tangent plane at first good GPS fix (or EKF `POS` if GPS absent):
  north/east metres; `path` = Σ step (step < 80 m rejection); `max_out` = max distance from
  start; bearing = atan2(east, north).
- **Altitudes**: AMSL from baro (`BARO.AltAMSL`, fallback GPS Alt/POS); AGL = AMSL − ground
  baseline (pre-liftoff median); lidar AGL = `RFND.Dist` − baseline (0.37/0.36 m in our
  logs), using `Stat==4` only, excluding tip-over/post-crash samples (180.00 pin). Sources
  kept separately for the cross-check.
- **Speeds**: ground speed from GPS (or EKF velocity); vertical speed down-positive from
  XKF1.VD/GPS VZ; max/cruise/fall speed; cruise speed = median speed in the cruise segment
  (or airborne & >2 m/s).
- **Battery** (primary instance): `Volt` measured start/min/end; `VoltR` resting estimate
  with longest constant plateau + value + duration; current mean/max; mAh = `CurrTot` max (counter total since boot);
  peak power = V×A; low-timer runs below `BATT_LOW_VOLT` (contiguous seconds, compared with
  `BATT_LOW_TIMER`); thresholds `BATT_LOW_VOLT`, `BATT_CRT_VOLT`, `BATT_FS_VOLTSRC`,
  `BATT_FS_LOW_ACT`, `BATT_FS_CRT_ACT`, `BATT_CAPACITY`, `BATT_MONITOR`; failsafe events
  (ERR `FS_BATT` occurrence/resolve + MSG "Battery Failsafe"/"Battery 1 is critical") with
  phase (airborne vs post-impact).
- **Motors**: PWM→% via `MOT_PWM_MIN/MAX` params (1000/2000; 00000003 1050/1950);
  clamp((µs−min)/(max−min)×100); per-motor mean cruise / final 10 s; band weak–strong;
  saturation duration where ≥ 90 %; motor-test counts ("starting motor test" MSGs); `MOTB`
  `LiftMax/ThrOut/ThrAvMx/Thlim` stats.
- **Vibration**: `VIBE` per IMU mean/max; clip counters = **delta** `last−first` (flight) and
  counter jump at impact; cumulative value; per-IMU 5-min buckets for lane-switch chart; lane
  switches = count of MSG `EKF\d lane switch` (fallback XKF4 PI changes); innovation ratios
  (XKF4 SV/SP/SH/SM): max over armed windows with outage artefacts (>10× gate) reported
  separately.
- **Attitude**: roll/pitch/yaw mean/std, min/max; in-flight tilt range; heading hold; final
  rest roll/pitch/yaw.
- **GPS**: per instance: fix = `Status` ≥ 3; fix %; satellite min/max; HDOP min/max
  (exclude 99.99 sentinel); HAcc/VAcc ranges from `GPA`; lost-fix seconds (armed time with no
  fix / 0 sats); glitch msgs; primary changes (EV 67); position consistency vs EKF `POS` for
  valid-fix rows (max gap, first > 100 m time, duration); GPS2 presence → divergence vs
  POS/GPS1 (valid rows only), satellites/HDOP plausibility (e.g. 50–60 @ HDOP 0.20), time
  validity (`GWk==0`).
- **RC**: protocol string (MSG "RC Protocol: …"), RCIN activity (stick range), `RCI2.Flags`,
  radio ERR subsys 2/5/DRD; failsafe params; `RSSI_TYPE`; camera/VTX (`CAM1_TYPE`/`CAM2_TYPE`).
- **Fall**: start/end, height from AGL at start/end, duration, mean/max vertical speed.
- **Impact**: time = VIBE peak within the end-of-fall window; peak VIBE per IMU; attitude
  jump; clip-counter jump.

### 7.4 Checks catalogue

Status vocabulary: `PASS`, `CAUTION`, `FAIL`, `UNKNOWN` (`UNKNOWN` = cannot be determined;
summary states what is missing). Groups map 1:1 to scorecard rows.

Scoring aggregate per group: any `FAIL` → `FAIL`; else any `CAUTION` → `CAUTION`; else any
`PASS` → `PASS`; else `UNKNOWN`. `UNKNOWN` checks are reported as caveats, not failures.

#### `power` — Power & safety net

| id | question | rule |
|---|---|---|
| `power.voltage_range` | How far did the pack go vs configured limits? | PASS: stays above low; CAUTION: crosses low, not critical; FAIL: reaches critical / pack collapses; UNKNOWN: no voltage |
| `power.failsafe_fired` | Did the battery failsafe fire when the pack crossed its threshold (airborne)? | apply the low-timer: sustained below `BATT_LOW_VOLT` for `BATT_LOW_TIMER` (11.0 s run → fired at 1,909.0 ✓ 00000003) or below `BATT_CRT_VOLT` → expect `FS_BATT` ERR / mode reason `BATTERY_FAILSAFE`. FAIL: threshold qualified and no event while airborne; PASS: fired as configured; UNKNOWN: thresholds or voltage missing. Report airborne vs post-impact events separately (00000001 critical at 3,392.0 is post-impact) |
| `power.current_sensor` | Is current sensing alive? | `BATT_MONITOR=3` (voltage-only) → UNKNOWN "no current sensor fitted". Else FAIL: flight mean current < 0.5 A while pack sags ≥ 5 V (00000001: 0.11 A max, 23 mAh, pack collapses); CAUTION: spiky; PASS otherwise; UNKNOWN: current not logged |
| `power.sag_compensation` | Is a sag-compensated failsafe source used without reliable current? | FAIL when `BATT_FS_VOLTSRC=1` and (`current_sensor` dead or resting estimate stale): evidence = `VoltR` plateau value + duration (51.10 V for 1,554–3,382 s) vs measured min (21.41 V) at impact. PASS when FS_VOLTSRC=0; UNKNOWN if param absent |
| `power.critical_action` | Does the critical failsafe do anything? | CAUTION if `BATT_FS_CRT_ACT=0` (none); PASS otherwise; UNKNOWN: no param |
| `power.capacity_usage` | Is the reported charge plausible? | CAUTION: reported remaining ≥ 95 % when pack at/below low; FAIL: charge estimate stuck (RemPct 99) while pack collapses ≥ 10 V; UNKNOWN: capacity/RemPct unavailable (255) |
| `power.peak` | Abnormal pack peak? | CAUTION if peak A or peak W exceeds sane bound (e.g. > 300 A or > configured typical); PASS otherwise; UNKNOWN: no current |

#### `propulsion` — Propulsion

| id | question | rule |
|---|---|---|
| `propulsion.saturation` | Did motors run out of thrust? | FAIL: sustained ≥ 90 % for ≥ 10 s in flight; CAUTION: brief ≥ 90 %; PASS otherwise; UNKNOWN: no RCOU |
| `propulsion.imbalance` | Are motors evenly loaded? | CAUTION: per-motor spread > 25 % at cruise or final 10 s; FAIL: pinned/collapsed split; PASS otherwise |
| `propulsion.thrust_loss` | Did the autopilot report thrust loss? | FAIL: any "Potential Thrust Loss" MSG or ERR `THRUST_LOSS` (00000003 ×4, log2 ×2); PASS: none; UNKNOWN: no MSG data |
| `propulsion.hover_power` | Cruise power vs hover configuration | PASS/CAUTION from cruise mean vs `MOT_THST_HOVER`, `MOTB.LiftMax` stats; informational otherwise |

#### `gps` — Navigation & GPS

| id | question | rule |
|---|---|---|
| `gps.fix_quality` | Was the fix healthy? | PASS: fix ≥ 99 %, sats ≥ 6, HDOP ≤ 2 (excluding 99.99 sentinel), HAcc ≤ 2 m; CAUTION: minor dips; FAIL: fix lost / sats < 6 / HDOP > 2 while armed; UNKNOWN: no GPS |
| `gps.loss` | Was fix lost in flight? | FAIL: LOST_GPS event or ≥ 1 s armed with 0 sats / Status < 3 (00000003: 165.4 s at 1,520.5–1,685.9 + 4.8 s); PASS: never; UNKNOWN |
| `gps.glitch` | GPS glitch events? | FAIL: MSG/ERR GPS glitch while flying (00000001 post-impact "GPS Glitch or Compass error" at 3,383.3 — flag but phase-tagged); PASS: none |
| `gps.position_consistency` | Did a receiver's position jump? | per instance, valid Status ≥ 3 rows vs EKF `POS` (or GPS1): CAUTION jump > 100 m; FAIL > 1 km lasting ≥ 1 s (00000003 GPS1 329 km gap ~1,690–1,720 s; GPS2 1,723.3 s); evidence first time, max gap, duration; UNKNOWN: no POS |
| `gps.ekf_innovations` | Did EKF reject GPS as inconsistent? | XKF4 knock ratios vs 1.0: PASS all ≤ 1.0; CAUTION 1–2; FAIL > 2 sustained; max over armed windows; outage artefacts (> 10×) listed as "during GPS loss" not ordinary; `SM` failures labelled mag rejection; UNKNOWN: no XKF4 |
| `gps.primary_changes` | Did the primary GPS change? | CAUTION if > 0 (00000003 16); PASS if 0; UNKNOWN |
| `gps.jamming_signature` | Does the log show a GPS-interference signature? | CLEAN if above PASS; INTERFERENCE if lost fix + glitches/EKF rejections cluster while flying; else POSSIBLE; missing evidence → "cannot be determined" |
| `gps.second_receiver` | Is a second sat-nav present and trustworthy? | FAIL: GPS2 diverges > 500 m from POS/GPS1 on valid rows (first > 100 m at 1,723.3; max 329 km at 1,757; end 7,430 m) or implausible (50–60 sats @ HDOP 0.20, `GWk=0`); CAUTION unused drifting; PASS unused consistent; UNKNOWN/absent: no GPS2 |

#### `rc` — RC link

| id | question | rule |
|---|---|---|
| `rc.receiver_present` | Is an RC receiver present and live? | FAIL: "RC Protocol: None" or no RCIN data / sticks never move (00000001); PASS: protocol + live channels; UNKNOWN |
| `rc.valid_input` | Was receiver input valid? | PASS: RCI2 valid flags set / no receiver-failsafe bits; CAUTION: failsafe bits; FAIL: protocol failsafe; UNKNOWN: no RCI2 |
| `rc.radio_errors` | Radio link errors? | FAIL: ERR RADIO/FAILSAFE_RADIO or mode reason RADIO_FAILSAFE; PASS: none; UNKNOWN |
| `rc.failsafe_config` | Would a loss of RC trigger a failsafe? | CAUTION: `FS_THR_ENABLE=0` and `FS_GCS_ENABLE=0`; PASS: one enabled; evidence per-log (all five have `FS_THR_ENABLE=0`; `FS_GCS_ENABLE=1` only in 00000001/00000003) |
| `rc.link_quality_logged` | Can link quality be assessed? | PASS when RSSI/LQ data present → evaluate min RSSI / drops; UNKNOWN — "cannot be determined": `RSSI_TYPE=0` (all five logs) or no RSSI/RDIO records; evidence lists what is not logged and notes camera/VTX config (`CAM1_TYPE`=4 only in 00000001; 0 in others) |
| `rc.jamming_verdict` | Was RC jammed? | CLEAN/CAUSE only if link-quality data shows it; otherwise UNKNOWN with the explicit "not logged → cannot prove jam resistance" wording |

#### `vibration` — Vibration & EKF health

| id | question | rule |
|---|---|---|
| `vibration.level` | Are vibration levels acceptable? | per IMU: PASS max < 30 m/s²; CAUTION 30–60; FAIL > 60; evidence per-IMU means/max and impact spike (00000001 impact 119/119/129; 00000003 IMU2 peak 195, mean 47.8; log3 153.9); UNKNOWN: no VIBE |
| `vibration.clipping` | Did accelerometers clip? | per-IMU delta of cumulative `VIBE.Clip` counter: flight delta > 0 → FAIL with counts; impact jump reported separately; pre-existing counters noted (log1 IMU1 = 3 at boot; 00000001 flight 0, impact 75/74/94; 00000003 IMU2 7,034; log3 184/182/60); PASS if flight delta 0; UNKNOWN: no VIBE |
| `vibration.lane_switches` | Did EKF keep changing its primary? | count = MSG `EKF3 lane switch` (00000001 128; 00000003 359); PASS: 0; CAUTION: > 0; FAIL: > 1/min sustained or with EKF failsafe; evidence count + per-5-min chart |
| `ekf.failsafe` | EKF failsafe events? | FAIL: ERR `FS_EKFINAV` / mode reason `EKF_FAILSAFE` (00000003 at 1,724.2); PASS none |
| `vibration.post_impact` | After impact: still? | evidence: clip-counter jump, rest stillness, post-crash VIBE (log3 153.9 with 184/182/60 clips; 00000003 IMU2 7,034) |

#### `attitude` — Attitude & control

| id | question | rule |
|---|---|---|
| `attitude.stability` | Was the aircraft well-behaved in flight? | PASS: in-flight tilt within ~15° and pitch/roll std < 5°; CAUTION: larger; FAIL: uncontrolled; evidence numbers; UNKNOWN: no ATT |
| `attitude.heading` | Was heading held? | PASS: yaw std < 15° in cruise; CAUTION otherwise; evidence |
| `attitude.ending` | How did it end up? | PASS: upright on ground; FAIL: rest tilt ≥ 45° (tip) or crash-check disarm (00000001 −37.7° pitch; log3 AngErr 178); UNKNOWN |
| `attitude.turn_kicks` | Sudden pitch kicks? | CAUTION: peak pitch excursions > 15° within < 2 s during turns; else PASS |

#### `flight` — Flight & ending

| id | question | rule |
|---|---|---|
| `flight.outcome` | Did the flight complete normally? | PASS landed/disarmed; FAIL fell/impact or log cut off mid-flight or tip-over; per-flight (00000003 F4 ends mid-fall, open; log2 data ends 128 s) |
| `flight.speed_discipline` | Did it fly flat out with no reserve? | CAUTION when cruise ≥ ~90 % of configured limit for ≥ 50 % of flight; PASS otherwise; UNKNOWN if no limit param |
| `flight.completion` | Is the recording complete? | FAIL: log ends with armed window open / mid-fall (00000003 F4; open window at 1,344.2→end); PASS: ends disarmed/ground; note |

#### `integrity` — Recording integrity

| id | question | rule |
|---|---|---|
| `integrity.splice` | Is the log spliced/edited or multi-boot? | PASS: single FMT/PARM block, no duplicated data blocks; CAUTION: repeated boot banners (restarts reported); FAIL: duplicate data blocks / discontinuous timers inside a boot; evidence (00000003: 15 banners, no reset; log2: 4 banners incl. burst 333.16–333.32, data ends 128.0) |
| `integrity.timers` | Are timers continuous? | PASS: no backward jumps; FAIL: resets; evidence |
| `integrity.gps_alt_source` | Is GPS altitude independent of baro (not copied)? | PASS: detrended-residual/difference-noise correlation r < 0.8; FAIL: r ≥ 0.95; CAUTION 0.8–0.95; method disclosed; UNKNOWN: missing |
| `integrity.voltage_sag` | Is pack voltage real (sags with throttle)? | use `CTUN.ThO` or first differences in flight: PASS: r ≤ −0.5 (00000003: −0.68 level / −0.76 diffs); CAUTION weak; FAIL: no sag at high throttle; N/A/UNKNOWN when throttle variance is low or BMS smoothing (bench logs r≈0 with mean-RCOU) |
| `integrity.climb_feasible` | Is a large recorded climb credible on the recorded power? | energy/thrust budget via `MOTB.LiftMax`/`ThrOut` + hover throttle + battery: FAIL when sustained climb continues with lift margin collapsed (00000003: LiftMax 0.52 at peak, ThrOut 0.19–0.26, still climbing; report's "50 % hover at peak, 11 % at end"); PASS otherwise; UNKNOWN when MOTB missing |

### 7.5 Scorecard groups, fixes and headline

Scorecard groups (fixed order, always shown; `UNKNOWN` when not assessable):

1. `navigation` — "Navigation & GPS" (gps.*)
2. `rc` — "RC link" (rc.*)
3. `power` — "Power & safety net" (power.*)
4. `propulsion` — "Propulsion" (propulsion.*)
5. `vibration` — "Vibration & EKF" (vibration.*, ekf.*)
6. `attitude` — "Attitude & control" (attitude.*)
7. `flight` — "Flight & ending" (flight.*)
8. `integrity` — "Recording integrity" (integrity.*)

Fixes are generated from failing checks via per-check templates with the check's numbers and
explicit priority; sorted CRITICAL → HIGH → MEDIUM. Priority map:

| check | priority | fix template |
|---|---|---|
| `power.current_sensor` FAIL | CRITICAL | "Make the current sensor work — it read X A for the whole flight…" |
| `power.sag_compensation` FAIL | CRITICAL | "Stop using sag-compensated voltage until current works — set BATT_FS_VOLTSRC=0… (VoltR stuck at X V for N min while measured fell to Y V)" |
| `power.critical_action` CAUTION | CRITICAL | "Give the critical failsafe an action — BATT_FS_CRT_ACT=0 is 'none'…" |
| `gps.second_receiver` FAIL | HIGH | "GPS2: configure properly or disable — drifted/jumped X…" |
| `gps.position_consistency` FAIL | HIGH | "Investigate the GPS receiver position jumps — X km at t=…" |
| `gps.loss` FAIL | HIGH | "Find why GPS1 loses fix airborne — N s with 0 sats…" |
| `vibration.level` CAUTION/FAIL | HIGH | "Fix the IMU n vibration — X m/s² vs Y on the others…" |
| `vibration.clipping` FAIL | HIGH | "Investigate accelerometer clipping — IMU n +X clips…" |
| `rc.receiver_present` FAIL | HIGH | "Fit and prove an RC link — no receiver was present…" |
| `propulsion.saturation` FAIL | HIGH | "Investigate why motors saturate…" |
| `ekf.failsafe` FAIL | HIGH | "Investigate EKF failsafe — variance/failsafe at t=…" |
| `flight.speed_discipline` CAUTION | MEDIUM | "Fly to a power budget, not to the limit — …" |
| `attitude.turn_kicks` CAUTION | MEDIUM | "Balance + pitch tuning — …" |
| `integrity.climb_feasible` FAIL | HIGH | "Do not trust the recorded height claim — …" |
| `flight.completion` FAIL | HIGH | "Log ends mid-flight — recover the remainder…" |
| `rc.link_quality_logged` UNKNOWN | — (no fix; informational caveat) | — |

Also generic fixes: any FAIL group not covered → "Investigate <group> finding <title>".

**Headline** (verdict = worst check status; ties ordered: FAIL if any FAIL, else CAUTION if
any CAUTION, else PASS if any PASS, else UNKNOWN):
- title: one sentence, template-filled from dominant findings, e.g.
  *"Flew 49.0 km over 56 min, then fell 598 m — the voltage failsafe never fired in flight"*;
  *"Clean flight — no navigation or link faults"*;
  *"No interference seen — but this log cannot prove jamming resistance"*.
- summary: 2–3 sentences generated from the ordered findings, numbers included.

Narrative is composed only from `checks` (status + metrics) — deterministic templates, no
randomness, no network.

### 7.6 Degradation & vehicle coverage

- `ArduCopter` is the verified target (all five logs are ArduCopter 4.7.2). Mode names for
  Copter from Appendix A.1.
- Other firmwares (`ArduPlane`, `ArduRover`, `ArduSub`, unknown): parse + generic checks
  only; mode number is shown raw when no profile table; `identity.profile = "generic"` and a
  warning "Vehicle profile not tuned; mode/check coverage is generic". Checks that depend on
  missing message types return `UNKNOWN` ("not logged in this log").
- Missing data never aborts analysis. HTTP 4xx only for invalid uploads; engine errors are
  surfaced as `{error}` on the job with the exception message.

## 8. PDF report design

- Built server-side with ReportLab from the same `Analysis` JSON; charts via matplotlib
  rendered to PNG at 200 dpi (consistent with the tokens), embedded.
- **Light "dossier" theme**: page #F5F7F5, ink #1B2A38, panels #FFFFFF, rules #D5DDE3,
  accent navy #23405B, cyan #1D7F93, amber #A66A12, red #B03A2E, green #1E7A4C.
- A4 portrait, margins 18 mm; bundled OFL fonts (sans + mono) embedded so text renders
  identically everywhere; header: file name · ArduCopter FW · board · frame · UTC; footer:
  "FlightLog — Forensic flight-log analyser · page N of M".
- Page order (only sections with data are emitted):
  1. **Cover** — name, date, verdict banner (colour + icon + words), headline title,
     4–6 stat tiles, flight count.
  2. **What happened** — generated paragraph + top findings list.
  3. **Scorecard** — 8 groups with status chips + one-line summary, then fixes ranked.
  4. **Flights** — log timeline strip + per-flight cards.
  5. **Altitude & speed** — chart + stats.
  6. **GPS / Navigation** — verdict + stats + quality chart.
  7. **RC link** — verdict + rows + "cannot answer" callout.
  8. **Power** — voltage/current chart + checks; thresholds and monitored vs measured.
  9. **Propulsion** — motors chart + per-motor table + thrust loss.
  10. **Vibration & EKF** — per-IMU bars + swap chart + impact/rest.
  11. **Attitude** — chart + rest pose.
  12. **Integrity** — checklist.
  13. **Events** — highlights (failsafes, mode changes, errors, crash) in a compact table.
  14. **Appendix** — identity, parameters, record counts, method.
- One click from the UI → download `<logname>_flight_report.pdf`; CLI `report` writes the
  same document.

## 9. Packaging & build

- **PyInstaller `--onefile`** builds, hidden imports for pymavlink/numpy/matplotlib/reportlab,
  web assets/fonts bundled via data files; entry point `flightlog.cli:main`.
- **Artifacts**: `flightlog-windows-x64.exe`, `flightlog-macos-arm64`, `flightlog-macos-x64`,
  `flightlog-linux-x64` (expected 60–100 MB).
- **Build scripts**: `scripts/build.sh` (macOS/Linux, uses a venv + spec), `scripts/build.ps1`
  (Windows).
- **CI**: `.github/workflows/build.yml` — matrix `windows-latest`, `macos-14` (arm64),
  `macos-13` (x64), `ubuntu-latest` → uploads artifacts. `.github/workflows/test.yml` — lint
  + unit tests + synthetic tests on all OS.
- **Local verification on this Mac**: build the macOS arm64 binary and smoke test (launch,
  analyze a real log, export PDF, exit).
- **Unsigned binaries**: docs note for macOS ("right-click → Open" first time) and Windows
  SmartScreen ("More info → Run anyway"). Signing/notarisation is out of scope.
- Runtime on target: no Python install, no internet, no installer. Single file can be copied
  and run from any folder/USB.

## 10. Testing & verification

- **Unit tests** (`pytest`): enums, downsampling, metric math on synthetic arrays, each
  check's thresholds using small fake `Context` objects (pass, caution, fail, unknown), fix
  generation/priority, narrative templates, scorecard aggregation, PDF page/text generation
  on a tiny fixture model.
- **Golden tests on the five real logs** (marked `slow`, run locally): assert the Section 3
  numbers and statuses — tolerance ±1–2 % or ±0.5 in the displayed unit, with our documented
  definitions taking precedence over the hand-report's definitions where they differ:
  - 00000001: armed 2.95–17387.3; airborne 7.4–3381.0; path 49.1–49.5 km; max out 48,288 m;
    cruise 622 ± ~2 m AGL (GPS 800–3100 s median 781.8 AMSL); 15.0 m/s; max 16.79; fall
    ~598 m at ~12.2 m/s; impact VIBE 119.4/119.4/129.3 at 3,381.0; rest pitch −37.7 σ 0.04;
    cluster 128; clip 0 in flight → 75/74/94 at impact; Volt 58.9→21.41 min; Curr ≤ 0.11 A;
    CurrTot 23.1 mAh; RemPct 99; VoltR last plateau 51.10 V 1,554–3,382 s; ERR `FS_BATT:1`
    at 3,392.0; `CRASH_CHECK:1` at 17,387.3; GPS 24–32 sats, HDOP 0.42–0.58, HAcc ≤ 0.78,
    VAcc ≤ 0.66; GCS failsafe 843.5 & 856.5 s.
  - 00000003: 15 banners, 0 resets, single FMT/PARM; windows 4.6–103.9 / 154.3–164.3 /
    172.2–528.2 / 1344.2→open; F3 landed, F4 peak ~3,026–3,032 m AGL; GPS1 165.4 s no-fix at
    1,520.5–1,685.9; GPS1 jump 329 km vs POS ~1,690–1,720; GPS2 first > 100 m 1,723.3, max
    329 km 1,757, end 7,430 m, 50–60 sats, HDOP 0.20, GWk 0; 359 lane switches; 16 primary
    changes; EKF failsafe 1,724.2; battery failsafe 1,909.0 after 11.0 s run; min Volt 14.2;
    VZ end 19.6 m/s; IMU2 peak 195.1 & clip 7,034; log ends mid-fall.
  - 11-07 logs: log1 windows 398.0–436.2 & 556.4–582.6, AGL max 0.31/0.24 (baseline 0.37),
    9 motor-test msgs, IMU1 clip 3, **no battery/thrust/mag messages**; log2 window 3.2–113.1,
    AGL 2.97, low 95.44 V at 87.1 (ERR `FS_BATT:1`), thrust loss 110.9/112.6, 4 banners
    (burst 333.16–333.32), sensor data ends 128.0; log3 windows 11.3–122.2 & 346.9–377.4,
    AGL 2.90, tip 377.4 (`AngErr=178>30`, `CRASH_CHECK:1`), clip 184/182/60, VIBE 153.9;
    GPS clean; RC UNKNOWN ("cannot be determined", RSSI_TYPE=0).
- **API tests**: start the server on an ephemeral port in a thread; upload a small synthetic
  DataFlash fixture; poll job; fetch analysis JSON; export PDF (assert `%PDF` magic and
  `pypdf` text extraction contains the headline + "Scorecard"); history add/get/delete;
  auth rejects missing cookie.
- **CLI tests**: `analyse` writes JSON parseable with schema=1; `report` writes PDF; bad
  input exits 1 with a clear message.
- **Lint**: `ruff check` + `ruff format --check`.
- **Manual smoke of the built binary** (macOS): launch, drag/drop real log, PDF export,
  history reopen, quit/relaunch.
- **Definition of done per step**: tests + lint output shown; final verification run shown
  before completion claims.

## 11. Risks & mitigations

| Risk | Mitigation |
|---|---|
| PyInstaller one-file startup is slow (~3–5 s unpack) | Acceptable for an analysis tool; show a lightweight boot console message; document it |
| Unsigned macOS/Windows binaries blocked | Document right-click → Open / SmartScreen "Run anyway"; signing deferred |
| Windows/Linux binaries can't be cross-built here | Build scripts + CI matrix included; local macOS build tested here; document `build.ps1`/CI |
| Heuristic thresholds differ from hand reports | Golden tests assert raw-data numbers; engine definitions documented; tolerances stated |
| Memory blow-up on 450 MB logs | Streaming aggregates, capped arrays, ≤ 1500-pt chart series, temp-file upload |
| Multi-boot / corrupted logs | Boot/timer classification, warnings instead of crashes, truncated logs analysed partially |
| Non-Copter vehicles | Generic profile + explicit warning; checks degrade to UNKNOWN per missing data |
| Browser upload limits for big files | Same-origin fetch with FormData streams the file body to disk; server writes chunk by chunk |
| Font licence | Bundle OFL fonts with their licence text in `web/fonts/` and embed in PDF |
| Local API abused by a random web page | Bind 127.0.0.1; per-session random token + HttpOnly SameSite=Strict cookie; SameSite blocks CSRF |

## Appendix A — ArduPilot reference tables used by the engine

### A.1 ArduCopter mode numbers (`CopterMode::Number`)

0 STABILIZE · 1 ACRO · 2 ALT_HOLD · 3 AUTO · 4 GUIDED · 5 LOITER · 6 RTL · 7 CIRCLE ·
9 LAND · 11 DRIFT · 13 SPORT · 14 FLIP · 15 AUTOTUNE · 16 POSHOLD · 17 BRAKE · 18 THROW ·
19 AVOID_ADSB · 20 GUIDED_NOGPS · 21 SMART_RTL · 22 FLOWHOLD · 23 FOLLOW · 24 ZIGZAG ·
25 SYSTEMID · 26 AUTOROTATE · 27 AUTO_RTL · 28 TURTLE

### A.2 ModeReason values (mode-change reason, from `AP_Vehicle/ModeReason.h`)

0 UNKNOWN · 1 RC_COMMAND · 2 GCS_COMMAND · 3 RADIO_FAILSAFE · 4 BATTERY_FAILSAFE ·
5 GCS_FAILSAFE · 6 EKF_FAILSAFE · 7 GPS_GLITCH · 8 MISSION_END · 9 THROTTLE_LAND_ESCAPE ·
10 FENCE_BREACHED · 11 TERRAIN_FAILSAFE · 12 BRAKE_TIMEOUT · 13 FLIP_COMPLETE ·
14 AVOIDANCE · 15 AVOIDANCE_RECOVERY · 16 THROW_COMPLETE · 17 TERMINATE · 18 TOY_MODE ·
19 CRASH_FAILSAFE · 20–22 SOARING · 23–24 VTOL · 25 FAILSAFE · 26 INITIALISED ·
27 SURFACE_COMPLETE · 28 BAD_DEPTH · 29 LEAK_FAILSAFE · 30 SERVOTEST · 31 STARTUP ·
32 SCRIPTING · 33 UNAVAILABLE · 34–35 AUTOROTATION · 36–38 SOARING · 39–40 RTL_COMPLETE ·
41 MISSION_CMD · 42 FRSKY_COMMAND · 43 FENCE_RETURN_PREVIOUS_MODE · 44 QRTL_INSTEAD_OF_RTL ·
45 AUTO_RTL_EXIT · 46–47 LOITER_ALT · 48 RADIO_FAILSAFE_RECOVERY · 49 QLAND_INSTEAD_OF_RTL ·
50 DEADRECKON_FAILSAFE · 51 MODE_TAKEOFF_FAILSAFE · 52 DDS_COMMAND · 53 AUX_FUNCTION ·
54 FIXED_WING_AUTOLAND · 55 FENCE_REENABLE

### A.3 LogEvent ids (`AP_Logger/AP_Logger.h`)

10 ARMED · 11 DISARMED · 15 AUTO_ARMED · 17 LAND_COMPLETE_MAYBE · 18 LAND_COMPLETE ·
19 LOST_GPS · 21 FLIP_START · 22 FLIP_END · 25 SET_HOME · 28 NOT_LANDED ·
54 MOTORS_EMERGENCY_STOPPED · 55 ESTOP_CLEARED · 56 MOTORS_INTERLOCK_DISABLED ·
57 MOTORS_INTERLOCK_ENABLED · 60 EKF_ALT_RESET · 62 EKF_YAW_RESET · 67 GPS_PRIMARY_CHANGED ·
76–83 fence enable/disable events · 85–87 EK3 source set · 163+ surface/bottom events.
(Engine shows name when known, else `EV:<Id>`.)

### A.4 ERR subsystem / code names (`LogErrorSubsystem`, `LogErrorCode`)

Subsystems: 1 MAIN · 2 RADIO · 3 COMPASS · 5 FAILSAFE_RADIO · 6 FAILSAFE_BATT · 8 FAILSAFE_GCS ·
9 FAILSAFE_FENCE · 10 FLIGHT_MODE · 11 GPS · 12 CRASH_CHECK · 13 FLIP · 15 PARACHUTES ·
16 EKFCHECK · 17 FAILSAFE_EKFINAV · 18 BARO · 19 CPU · 21 TERRAIN · 22 NAVIGATION ·
24 EKF_PRIMARY · 25 THRUST_LOSS_CHECK · 26 FAILSAFE_SENSORS · 29 FAILSAFE_VIBE ·
30 INTERNAL_ERROR · 31 FAILSAFE_DEADRECKON.
Codes: 0 resolved/cleared · 1 occurred/failed · 2 subsystem-specific (RADIO_LATE_FRAME,
CRASH_CHECK_LOSS_OF_CONTROL, GPS_GLITCH, BARO_GLITCH, EKFCHECK_BAD_VARIANCE, …) ·
4 UNHEALTHY. Special case: `EKF_PRIMARY` ECode carries the primary core index (0/1/2).

### A.5 Battery log fields (`AP_BattMonitor/LogStructure.h`)

`BAT`: Volt = measured voltage; VoltR = estimated resting voltage (= `max(Volt, voltage +
current×resistance)`; the resting estimate is updated only when current > 0 — it goes stale
when current sensing is dead); Curr; CurrTot (mAh); RemPct (255 = unknown);
`BATT_FS_VOLTSRC`: 0 raw (`Volt`) · 1 sag-compensated (resting estimate); `BATT_MONITOR`:
3 voltage-only · 4 analog V+I · 9 DroneCAN (multiple instances).
