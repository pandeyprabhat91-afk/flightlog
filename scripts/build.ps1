# Build a single-file FlightLog binary on Windows.
# Usage: pwsh scripts/build.ps1
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$venv = if ($env:BUILD_VENV) { $env:BUILD_VENV } else { ".build-venv" }

if (-not (Test-Path "$venv\Scripts\python.exe")) {
    & $python -m venv $venv
}
& "$venv\Scripts\python.exe" -m pip install -q --upgrade pip
& "$venv\Scripts\python.exe" -m pip install -q -e ".[pdf]" pyinstaller

& "$venv\Scripts\pyinstaller.exe" --noconfirm --clean packaging/flightlog.spec

$arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "x64" }
New-Item -ItemType Directory -Force -Path dist | Out-Null
$out = "dist\flightlog-windows-$arch.exe"
Move-Item -Force dist\flightlog.exe $out
Write-Host "built $out"
