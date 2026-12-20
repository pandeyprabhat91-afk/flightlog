# FlightLog

**Offline forensic analyser for ArduPilot DataFlash `.BIN` flight logs.** One pass decodes
the log, segments flights, applies deterministic rule checks, and produces a causal verdict,
ranked fixes, an Analysis JSON, a local web UI, and a one-click PDF dossier report.

[![Tests](https://github.com/pandeyprabhat91-afk/flightlog/actions/workflows/test.yml/badge.svg)](https://github.com/pandeyprabhat91-afk/flightlog/actions/workflows/test.yml)
[![Build](https://github.com/pandeyprabhat91-afk/flightlog/actions/workflows/build.yml/badge.svg)](https://github.com/pandeyprabhat91-afk/flightlog/actions/workflows/build.yml)
[![Latest release](https://img.shields.io/github/v/release/pandeyprabhat91-afk/flightlog?display_name=tag)](https://github.com/pandeyprabhat91-afk/flightlog/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

- **No network, no LLM, no telemetry.** Rules and thresholds are fixed; identical input
  bytes always produce identical findings.
- **Target:** ArduCopter 4.7.2 (`CubeOrangePlus`). Other vehicles or missing sensors
  degrade to `UNKNOWN` with an explanation instead of guessing.
- **Design:** forensic cockpit interface with bundled Roboto + IBM Plex Mono, ink sidebar, cobalt primary accent, verdict strip + fact ledger, track map hero, needs-attention stack and system health tiles.
- **Stack:** Python ≥ 3.11, `pymavlink`, `numpy`; `reportlab` + `matplotlib` for PDF;
  vanilla JS + SVG UI served by the Python standard-library HTTP server.

![FlightLog home screen](docs/screenshots/home.png)

## Download & run

Prebuilt single-file binaries (no Python install needed) are attached to
[Releases](https://github.com/pandeyprabhat91-afk/flightlog/releases/latest):

| Platform | File | Notes |
|---|---|---|
| macOS (Apple Silicon) | `flightlog-macos-arm64` | ~47 MB, verified locally |
| Windows (x64) | `flightlog-windows-x64.exe` | built in CI |
| Linux (x64) | `flightlog-linux-x64` | built in CI |

```bash
# macOS / Linux — run from anywhere
chmod +x flightlog-macos-arm64
xattr -dr com.apple.quarantine flightlog-macos-arm64   # only if macOS downloaded it
./flightlog-macos-arm64
```

The binary starts a local server on **`127.0.0.1:8765`**, prints the tokenised launch URL
and opens your default browser. `Ctrl+C` stops it. Same commands as the CLI:
`serve [--port N] [--no-open]`, `analyse LOG -o out.json`, `report LOG -o out.pdf`,
`version`, `--help`.

> Binaries are unsigned: on macOS right-click → **Open** the first time (or run the
> `xattr` command above); on Windows SmartScreen → **More info → Run anyway**.

Build from source instead:

```bash
git clone https://github.com/pandeyprabhat91-afk/flightlog.git
cd flightlog
python3 -m venv .venv
.venv/bin/pip install -e ".[pdf,dev]"       # core engine only: -e .
```

```bash
.venv/bin/flightlog                        # start the local UI (serve is default)
.venv/bin/flightlog serve --port 8765      # fixed port (default anyway; random if busy)
.venv/bin/flightlog serve --no-open        # print the URL only
.venv/bin/flightlog analyse log.BIN -o analysis.json
.venv/bin/flightlog report  log.BIN -o log_flight_report.pdf
.venv/bin/flightlog version
```

`GET /` without the token in `/?t=<token>` returns a styled 403 page. Opening the printed
token URL sets an `HttpOnly`, `SameSite=Strict` cookie. The token is generated once and
stored `0600` in app data (`~/Library/Application Support/FlightLog` on macOS,
`~/.local/share/flightlog` on Linux, `%LOCALAPPDATA%\FlightLog` on Windows; override with
`FLIGHTLOG_HOME`), so an open tab keeps working across restarts.

## Web UI

- Drop a `.BIN` anywhere (home or while reading an analysis) or pick one with **browse
  files**; raw upload to `127.0.0.1` with live progress while parsing.
- Sections: Overview, Verdict & Fixes, Flights, GPS / Navigation, RC link, Power &
  Propulsion, Vibration, Attitude, Events, Integrity, All checks, Appendix.
- Top bar: full-text search (`/`), **Charts: flights / whole log** range toggle,
  **Only problems** filter (persisted), **Export PDF**, **JSON** download, **Analyse
  another**.
- Every `from check:` link on a fix jumps to and flashes the originating check.
- **Interactive charts**: hover readout with shared cursor, wheel zoom, drag pan, double-click
  reset, mode-coloured background bands, Expand overlay, PNG/SVG download, and three chart
  ranges — flight windows, whole log, and a 30 s incident window around the fall/impact.
- **Self-contained HTML report** (`/api/analysis/<id>/html`): offline single file with verdict,
  fixes, filterable checks/evidence, data quality, flights, track summary, mission and notes.
- **Data quality & coverage** section: stream coverage, recording gaps/dropouts, frozen
  streams, unavailable checks and their reasons, raw batch-spectrum availability.
- **Flight track map** (offline local plane): colour by height, home/impact markers,
  planned mission waypoints with closest approach, extrapolated end position when the log
  stops mid-air, and KML / GPX / GeoJSON / CSV exports.
- **RC input channels**, raw **accelerometer spectrum** (Welch FFT from ISBH/ISBD batches)
  with peak frequencies, and **compare two analyses** (measurements moved worse/better,
  findings appeared/resolved, parameters changed, firmware/frame identity check).
- **Analyst notes** stored locally per analysis and included in the PDF and evidence
  bundle; **Evidence bundle (ZIP)** with analysis JSON, PDF, notes, tracks, series CSV,
  manifest and `SHA256SUMS`.
- History keeps the last 20 analyses; reference logs `00000001.BIN` (crash with a blind
  battery safety net) and `00000003.BIN` (GPS receiver jump-off during a climb) are two
  verified examples.

| Overview: causal verdict, KPIs, key findings | GPS / navigation |
|---|---|
| ![Overview](docs/screenshots/overview.png) | ![GPS](docs/screenshots/gps.png) |

![Verdict & Fixes](docs/screenshots/fixes.png)

## What the engine checks

One module per scorecard group in `src/flightlog/core/checks/`:

| Group | Examples |
|---|---|
| `navigation` | fix quality, fix loss, glitch/errors, EKF innovations, position consistency, second receiver, primary changes, jamming signature, **compass health & throttle interference**, **baro-vs-GPS altitude drift** |
| `rc` | receiver present, valid input, radio errors, failsafe config, RSSI/link quality |
| `power` | voltage range/thresholds, current sensor alive, failsafe fired, sag compensation, capacity, per-flight voltage sag, **board voltage (POWR.Vcc)**, **fitted pack internal resistance** |
| `propulsion` | motor saturation, imbalance, thrust loss, motor tests, **ESC telemetry health (errors/temperature)** |
| `vibration` | VIBE levels, clipping, IMU swap/scale, EKF lane switches, **IMU accel & gyro consistency**, **raw accelerometer Welch spectrum** |
| `attitude` | attitude tracking, heading hold, turn kicks, ending pose / tip-over / fall |
| `flight` | per-flight outcome, speed discipline, recording completeness |
| `integrity` | UTC source, boot banners, timer resets, lidar baseline, copy-paste detection, voltage sag, **parameter safety audit (ARMING_CHECK / failsafe configuration)** |

All tuned constants live in `src/flightlog/core/thresholds.py`. Every finding carries its
evidence; anything that cannot be judged from the log is `UNKNOWN` with the reason, and the
**Data quality & coverage** report states what the file could not support. Track, mission
waypoint and environment (pressure/temperature/density altitude) reconstruction live in
`core/track.py`; log-quality checks in `core/quality.py`; cross-log comparison in
`core/compare.py`; streaming Welch FFT in `core/spectrum.py`.

## PDF report

`Export PDF` (or `flightlog report`) renders a print-ready dossier from the same Analysis
JSON: cover with verdict banner and stat tiles, top findings, scorecard and ranked fixes,
log timeline and flight table, altitude/speed/GPS/voltage/current/motor/vibration/attitude
charts, checks per group, notable events, and an appendix with identity, record counts, all
checks and safety-relevant parameters. Built with ReportLab + matplotlib; bundled OFL fonts
(Fira Sans + IBM Plex Mono, licences in `src/flightlog/pdf/fonts/`) are embedded so it
renders identically on any machine. Output: `<logname>_flight_report.pdf`.

| Data quality & coverage | PDF dossier |
|---|---|
| ![Data quality](docs/screenshots/quality.png) | ![PDF fixes](docs/screenshots/report-fixes.png) |

## Tests and lint

```bash
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/pytest -q            # fast tests (synthetic logs), no corpus needed
.venv/bin/pytest -q -m slow    # golden tests on the five real logs in ../
```

The first slow run parses the five reference logs (~2 min); parsed logs are cached under
`.pytest_cache/parsed/<src-hash>/` and invalidated automatically when engine sources change.

## Single-file builds

`scripts/build.sh` (macOS/Linux) and `scripts/build.ps1` (Windows) create a clean build
venv, install `.[pdf]` + PyInstaller, build `packaging/flightlog.spec`, and write:

- `dist/flightlog-macos-arm64` / `dist/flightlog-macos-x64`
- `dist/flightlog-linux-x64`
- `dist/flightlog-windows-x64.exe`

Startup takes a few seconds while the one-file archive unpacks; the first PDF export in a
one-file build also takes ~10 s while matplotlib builds its temporary font cache. CI:
`.github/workflows/test.yml` (lint + format + fast tests on Linux and Windows) and
`.github/workflows/build.yml` (builds the Windows/Linux artifacts and publishes the GitHub
Release with `SHA256SUMS` on `v*` tags, or on manual dispatch; the macOS arm64 binary is
attached from the local build).

## Repository layout

```
src/flightlog/
  cli.py, server.py, jobs.py, history.py
  core/       parse.py series.py segments.py metrics.py downsample.py
              verdict.py narrative.py pipeline.py thresholds.py
  core/checks/   power gps rc vibration attitude propulsion flight integrity
  core/        track.py quality.py compare.py spectrum.py
  pdf/        __init__.py style.py charts.py fonts.py fonts/ (OFL)
  web/assets/ index.html tokens.css styles.css charts.js app.js
tests/        fast synthetic tests + slow golden tests
packaging/    PyInstaller entry + spec
scripts/      build.sh / build.ps1
docs/         screenshots + design spec and implementation plan
```

## Privacy and security

- The server binds `127.0.0.1` only, requires the token cookie for every API route, sets
  CSP / `X-Frame-Options: DENY` / `nosniff` / `no-referrer`, and caps uploads at 2 GB.
- Logs never leave the machine; there is no outbound network call and no analytics.
- Uploaded files are stored in the app-data `tmp/` directory only while being analysed.

## Known limitations

- Uploads are verified against the ArduCopter 4.7.2 log layout; unsupported vehicle
  profiles and missing sensors surface as `UNKNOWN` checks rather than failures.
- The history store is per-user and not encrypted; delete entries from the home screen to
  remove them.

## License

MIT — see [LICENSE](LICENSE). Bundled fonts (Fira Sans, IBM Plex Mono) are under the SIL
Open Font License; their licence texts are in `src/flightlog/pdf/fonts/`.
