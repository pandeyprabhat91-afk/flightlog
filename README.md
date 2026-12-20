# FlightLog

Offline forensic analyser for ArduPilot DataFlash `.BIN` flight logs. One pass decodes the
log, segments flights, applies deterministic rule checks, and produces a causal verdict,
ranked fixes, an Analysis JSON, a local web UI, and a one-click PDF dossier report.

- **No network, no LLM, no telemetry.** Rules and thresholds are fixed; identical input
  bytes always give identical findings.
- **Target:** ArduCopter 4.7.2 (`CubeOrangePlus`). Other vehicles / missing sensors degrade
  to `UNKNOWN` with an explanation instead of guessing.
- **Stack:** Python ≥ 3.11, `pymavlink`, `numpy`; optional `reportlab` + `matplotlib` for
  PDF; vanilla JS + SVG UI served by the standard library HTTP server.

## Quick start

```bash
cd flightlog
python3 -m venv .venv
.venv/bin/pip install -e ".[pdf,dev]"    # core only: -e .
```

```bash
.venv/bin/flightlog                     # start the local UI and open the default browser
.venv/bin/flightlog serve --port 8765   # fixed port
.venv/bin/flightlog serve --no-open     # print the token URL only
.venv/bin/flightlog analyse log.BIN -o analysis.json
.venv/bin/flightlog report  log.BIN -o log_flight_report.pdf
.venv/bin/flightlog version
```

`serve` is the default command and listens on `127.0.0.1:8765` (falls back to a random
port if 8765 is busy). `GET /` without the token in `/?t=<token>` returns a styled 403 page;
opening the printed token URL sets an `HttpOnly`, `SameSite=Strict` session cookie. The
token is generated once and stored `0600` in the app-data directory, so an already-open tab
or browser cookie keeps working across server/binary restarts.

## Web UI

- Drop or pick a `.BIN` file (raw upload to `127.0.0.1`); live progress while parsing.
- Sections: Overview, Verdict & Fixes, Flights, GPS / Navigation, RC link, Power &
  Propulsion, Vibration, Attitude, Events, Integrity, All checks, Appendix.
- Top-bar actions: **Charts: flights / whole log**, **Only problems** (persisted), **Export
  PDF**, **Download JSON**, **Analyse another**.
- Every `from check:` link on a fix jumps to and flashes the originating check.
- History keeps the last 20 analyses in the per-user app-data directory
  (`~/Library/Application Support/FlightLog` on macOS, `~/.local/share/FlightLog` on Linux,
  `%LOCALAPPDATA%\FlightLog` on Windows; override with `FLIGHTLOG_HOME`).
- Reference implementations: `00000001.BIN` (crash with a blind battery safety net) and
  `00000003.BIN` (GPS receiver jump-off during a climb) in the corpus directory one level up.

## What the engine checks

One module per scorecard group in `src/flightlog/core/checks/`:

| Group | Examples |
|---|---|
| `navigation` | fix quality, fix loss, glitch/errors, EKF innovations, position consistency, second receiver, primary changes, jamming signature |
| `rc` | receiver present, valid input, radio errors, failsafe config, RSSI/link quality |
| `power` | voltage range/thresholds, current sensor alive, failsafe fired, sag compensation, capacity, per-flight voltage sag |
| `propulsion` | motor saturation, imbalance, thrust loss, motor tests |
| `vibration` | VIBE levels, clipping, IMU swap/scale, EKF lane switches |
| `attitude` | attitude tracking, heading hold, turn kicks, ending pose / tip-over / fall |
| `flight` | per-flight outcome, speed discipline, recording completeness |
| `integrity` | UTC source, boot banners, timer resets, lidar baseline, copy-paste detection, voltage sag |

All tuned constants live in `src/flightlog/core/thresholds.py`. Every finding carries its
evidence; anything that cannot be judged from the log is `UNKNOWN` with the reason.

## PDF report

`Export PDF` (or `flightlog report`) renders the dossier from the same Analysis JSON:
cover with verdict banner and stat tiles, top findings, scorecard and ranked fixes, log
timeline and flight table, altitude/speed/GPS/voltage/current/motor/vibration/attitude
charts (matplotlib PNG embedded), checks per group, notable events, and an appendix with
identity, record counts, all checks and safety-relevant parameters. Built with ReportLab;
requires the `pdf` extra (`reportlab`, `matplotlib`). Bundled OFL fonts (Fira Sans + IBM Plex
Mono, licences in `src/flightlog/pdf/fonts/`) are embedded so the report renders identically
on any machine. Output filename: `<logname>_flight_report.pdf`.

## Tests and lint

```bash
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/pytest -q            # fast tests (synthetic logs), no corpus needed
.venv/bin/pytest -q -m slow    # golden tests on the five real logs in ../
```

The first slow run parses the five logs (~2 min); parsed logs are cached under
`.pytest_cache/parsed/<src-hash>/`, invalidated automatically when engine sources change.

## Single-file builds

`scripts/build.sh` (macOS/Linux) and `scripts/build.ps1` (Windows) create a clean build venv,
install `.[pdf]` + PyInstaller, build `packaging/flightlog.spec` and write:

- `dist/flightlog-macos-arm64` / `dist/flightlog-macos-x64`
- `dist/flightlog-linux-x64`
- `dist/flightlog-windows-x64.exe`

Copy the binary anywhere (USB, air-gapped laptop) and run it — no Python install needed.
It behaves like `flightlog`: opens the browser on launch; `--help` shows `serve`, `analyse`,
`report`. Startup takes a few seconds while the one-file archive unpacks; the first PDF
export in a one-file build also takes ~10 s while matplotlib builds its temporary font cache. Binaries are
unsigned: on macOS right-click → Open the first time; on Windows choose *More info → Run
anyway* at the SmartScreen prompt. CI workflows: `.github/workflows/test.yml` (lint + fast
tests on Linux/macOS/Windows) and `.github/workflows/build.yml` (builds all four artifacts
on `v*` tags or manual dispatch).

## Repository layout

```
src/flightlog/
  cli.py, server.py, jobs.py, history.py
  core/       parse.py series.py segments.py metrics.py downsample.py
              verdict.py narrative.py pipeline.py thresholds.py
  core/checks/   power gps rc vibration attitude propulsion flight integrity
  pdf/        __init__.py style.py charts.py
  web/assets/ index.html tokens.css styles.css charts.js app.js
tests/        fast synthetic tests + slow golden tests
packaging/    PyInstaller entry + spec
scripts/      build.sh / build.ps1
docs/superpowers/  design spec and implementation plan
```

## Privacy and security

- The server binds `127.0.0.1` only, requires the token cookie for every API route, sets
  CSP / `X-Frame-Options: DENY` / `nosniff` / `no-referrer`, and caps uploads at 2 GB.
- Logs never leave the machine; there is no outbound network call and no analytics.
- Uploaded files are stored in the app-data `tmp/` directory only while being analysed.

## Known limitations

- Uploads are limited to the verified ArduCopter log layout; unsupported vehicle profiles
  and missing sensors surface as `UNKNOWN` checks rather than failures.
- The history store is per-user and not encrypted; delete entries from the home screen to
  remove them.
