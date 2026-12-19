#!/usr/bin/env bash
# Build a single-file FlightLog binary for the current platform (macOS / Linux).
# Usage: scripts/build.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY="${PYTHON:-python3}"
VENV="${BUILD_VENV:-.build-venv}"

if [ ! -x "$VENV/bin/python" ]; then
  "$PY" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install -q --upgrade pip
"$VENV/bin/python" -m pip install -q -e ".[pdf]" pyinstaller

"$VENV/bin/pyinstaller" --noconfirm --clean packaging/flightlog.spec

OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
ARCH="$(uname -m)"
case "$ARCH" in
  arm64|aarch64) ARCH="arm64" ;;
  x86_64|amd64) ARCH="x64" ;;
esac
case "$OS" in
  darwin) OS="macos" ;;
  linux) OS="linux" ;;
esac

mkdir -p dist
OUT="dist/flightlog-${OS}-${ARCH}"
mv -f dist/flightlog "$OUT"
chmod +x "$OUT"
echo "built $OUT ($(du -h "$OUT" | cut -f1))"
