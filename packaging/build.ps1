<#
  Local build of PyOraDesk: portable folder, portable zip and (if Inno Setup 6 or 7
  is installed) setup.exe. Produces UNSIGNED binaries - signing happens in the
  GitHub workflow.

    powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Version 1.0.0

  Output in dist\:
    PyOraDesk\                         the app folder (run PyOraDesk.exe to test)
    PyOraDesk-<ver>-portable.zip
    installer\PyOraDesk-<ver>-setup.exe
#>
param(
    [string]$Version = "0.0.0-dev",
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# 1. Isolated build venv, so the exe only contains what requirements.txt asks for
#    (not whatever happens to be in your global Python).
if (-not (Test-Path ".venv-build")) {
    py -3 -m venv .venv-build
}
$py = ".venv-build\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements.txt -r packaging\requirements-build.txt
if ($LASTEXITCODE) { throw "pip install failed" }

# 2. PyInstaller one-folder build -> dist\PyOraDesk\
#    The spec reads the version from this env var and stamps it (plus today's
#    date) into the exe; Help > About and the title bar show it.
$env:PYORADESK_VERSION = $Version
& $py -m PyInstaller --noconfirm --clean packaging\pyOraDesk.spec
if ($LASTEXITCODE) { throw "PyInstaller failed" }

# 3. Portable zip (the folder itself, so it unzips into PyOraDesk\)
$zip = "dist\PyOraDesk-$Version-portable.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "dist\PyOraDesk" -DestinationPath $zip
Write-Host "Portable zip: $zip"

# 4. Installer
if ($SkipInstaller) { return }
$iscc = & "$PSScriptRoot\Find-Iscc.ps1"
if (-not $iscc) {
    Write-Warning "Inno Setup (6 or 7) not found - skipping setup.exe. Install it with: winget install JRSoftware.InnoSetup"
    return
}
Write-Host "Using $iscc"
& $iscc "/DAppVersion=$Version" packaging\installer.iss
if ($LASTEXITCODE) { throw "ISCC failed" }
Write-Host "Installer: dist\installer\PyOraDesk-$Version-setup.exe"
