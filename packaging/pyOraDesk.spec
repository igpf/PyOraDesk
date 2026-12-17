# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for PyOraDesk  ->  dist\PyOraDesk\PyOraDesk.exe  (one-folder build)
#
#   pyinstaller --noconfirm --clean packaging\pyOraDesk.spec
#
# Why --onedir and not --onefile:
#   * onefile unpacks itself to %TEMP% on every start: slower launch, and it is the
#     pattern antivirus heuristics flag most often for PyInstaller apps.
#   * the installer wraps the folder anyway, so users never see the difference.
#
# Paths below are relative to this spec file (SPECPATH), so the build works from
# any current directory.

import datetime
import os
import tempfile
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent            # repo root (spec lives in packaging\)
ICON = ROOT / "packaging" / "pyoradesk.ico"   # exe icon (Explorer, shortcuts)

# ---- version stamp ----------------------------------------------------------
# The ONE place the version comes from: env var PYORADESK_VERSION (build.ps1
# -Version, or the git tag in the release workflow). We generate a tiny
# _build_info module in a temp folder and put it on the import path for this
# build only, so the source tree never holds a stale version and running
# pyOraDesk.py from source still reports "dev".
APP_VERSION = os.environ.get("PYORADESK_VERSION", "0.0.0-local")
BUILD_DATE = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
_stamp_dir = Path(tempfile.mkdtemp(prefix="pyoradesk-stamp-"))
(_stamp_dir / "_build_info.py").write_text(
    f"VERSION = {APP_VERSION!r}\nBUILD_DATE = {BUILD_DATE!r}\n", encoding="utf-8"
)
print(f"PyOraDesk version {APP_VERSION}, build date {BUILD_DATE}")

# python-oracledb is a compiled (Cython) package; thin mode imports some of its
# own modules dynamically. Collect them all, except the optional cloud-config
# plugins (Azure / OCI), which would drag in SDKs we don't ship.
hiddenimports = collect_submodules(
    "oracledb", filter=lambda name: not name.startswith("oracledb.plugins")
)
# Thin mode does its login crypto (password verifier, PBKDF2, TLS wallets) with
# the `cryptography` package, imported from inside the compiled thin_impl
# module where PyInstaller can't see the imports. Without this the frozen app
# fails every thin connect with "DPY-3016: ... cryptography package cannot be
# imported" (verified: PyInstaller 6.22 / oracledb 26.2 miss
# cryptography.hazmat.primitives.kdf, .padding, .serialization and .x509).
hiddenimports += collect_submodules("cryptography")

# keyring discovers its backends (Windows Credential Manager etc.) through
# package entry points, which live in the package *metadata*. Without the
# metadata the frozen app silently falls back to the "fail" backend and
# passwords stop being saved.
hiddenimports += collect_submodules("keyring.backends")
hiddenimports += ["_build_info"]
datas = copy_metadata("keyring")
# App icon files, loaded at runtime by the Tk window (title bar, taskbar, dialogs).
datas += [(str(ROOT / "packaging" / "pyoradesk.ico"), "."),
          (str(ROOT / "packaging" / "pyoradesk.png"), ".")]

a = Analysis(
    [str(ROOT / "pyOraDesk.py")],
    pathex=[str(ROOT), str(_stamp_dir)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "numpy", "pandas", "matplotlib", "IPython"],
    noarchive=False,
    optimize=0,     # keep docstrings/asserts; the app is small, nothing to gain
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,      # one-folder: DLLs go next to the exe, not inside it
    name="PyOraDesk",
    debug=False,
    strip=False,
    upx=False,                  # UPX-packed exes trip antivirus far more often
    console=False,              # windowed app (no black console window)
    icon=str(ICON) if ICON.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PyOraDesk",           # -> dist\PyOraDesk\
)
