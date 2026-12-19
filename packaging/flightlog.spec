# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-file build for FlightLog (run from the repo root)."""
import os

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [
    (os.path.join(ROOT, "src", "flightlog", "web", "assets"), "flightlog/web/assets"),
    (os.path.join(ROOT, "src", "flightlog", "pdf", "fonts"), "flightlog/pdf/fonts"),
]
hiddenimports = collect_submodules("pymavlink") + [
    "flightlog.pdf",
    "flightlog.server",
    "flightlog.jobs",
    "flightlog.history",
]

a = Analysis(
    [os.path.join(ROOT, "packaging", "entry.py")],
    pathex=[os.path.join(ROOT, "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "IPython", "pytest", "PyInstaller"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="flightlog",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)
