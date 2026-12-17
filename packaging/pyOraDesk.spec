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

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent            # repo root (spec lives in packaging\)
ICON = ROOT / "packaging" / "pyoradesk.ico"   # optional; used only if present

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
datas = copy_metadata("keyring")

a = Analysis(
    [str(ROOT / "pyOraDesk.py")],
    pathex=[str(ROOT)],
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
