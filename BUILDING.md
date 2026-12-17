# Building PyOraDesk

You only need this to produce the Windows installer yourself. To *run* PyOraDesk from source, see the README.

## What gets built

| File | What it is |
|------|------------|
| `PyOraDesk-<ver>-setup.exe` | Installer (Inno Setup). Per-user by default, no admin prompt. Start menu shortcut, optional desktop icon, normal uninstall from *Settings > Apps*. |
| `PyOraDesk-<ver>-portable.zip` | Same app folder, no installer. Unzip anywhere and run `PyOraDesk.exe`. |
| `SHA256SUMS.txt` | Checksums of the two files above. |

Both contain a PyInstaller *one-folder* build (`PyOraDesk.exe` plus an `_internal\` folder). Nobody needs Python or Oracle Instant Client installed: python-oracledb's thin mode is pure network code. Thick mode (Oracle 11g) still needs Instant Client, same as when running from source.

Uninstalling never removes `%APPDATA%\OracleQueryTool\` (profiles, history, settings) or the passwords saved in Windows Credential Manager.

## Files

| Path | Purpose |
|------|---------|
| `requirements.txt` | Runtime dependencies |
| `packaging/requirements-build.txt` | PyInstaller (build only) |
| `packaging/pyOraDesk.spec` | PyInstaller recipe |
| `packaging/installer.iss` | Inno Setup recipe (commented for NSIS users) |
| `packaging/build.ps1` | Local build: venv, PyInstaller, zip, installer |
| `packaging/Find-Iscc.ps1` | Locates ISCC.exe (Inno Setup 6 or 7) for the build and CI |
| `.github/workflows/release.yml` | CI build and GitHub Release on a version tag |
| `packaging/pyoradesk.ico`, `.png` | App icon: exe, setup.exe, window and taskbar |
| `packaging/make_icon.py` | Regenerates the icon files (needs Pillow; dev only) |

## Version number and build date

There is one source for the version: the `PYORADESK_VERSION` environment variable at build time. `build.ps1 -Version 1.2.0` sets it, and the release workflow sets it from the tag (`v1.2.0` becomes `1.2.0`). The spec turns it into a small generated `_build_info` module with that version and the UTC build date, which the app shows in the title bar and in *Help > About*. The module lives in a temp folder, never in the repo, so running `pyOraDesk.py` from source shows version `dev`. Don't hard-code a version anywhere else.

## Build locally (Windows)

Prerequisites: Python 3.12+ (64-bit) and, for the installer, [Inno Setup](https://jrsoftware.org/isdl.php) 6 or 7 (`winget install JRSoftware.InnoSetup`).

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Version 1.0.0
```

Output lands in `dist\`. Local builds are **unsigned**; Windows SmartScreen will warn when you run the setup on another PC. That is expected.

Without the script:

```powershell
py -m pip install -r requirements.txt -r packaging\requirements-build.txt
py -m PyInstaller --noconfirm --clean packaging\pyOraDesk.spec
& (packaging\Find-Iscc.ps1) /DAppVersion=1.0.0 packaging\installer.iss
```

## Release via GitHub Actions

```bash
git tag v1.0.0
git push origin v1.0.0
```

The `Release` workflow builds on `windows-latest`, then creates a **draft** release with the installer, the portable zip and the checksums attached. Review it on GitHub and press *Publish*. You can also run the workflow by hand from the Actions tab; that builds the files as a run artifact without creating a release.

## Code signing

Unsigned installers from an unknown publisher get a full-screen SmartScreen warning ("Windows protected your PC"). Signing is wired into the workflow and switched on with one repository variable, `SIGNING_PROVIDER` (*Settings > Secrets and variables > Actions > Variables*). Leave it unset for unsigned builds.

The workflow signs twice: `PyOraDesk.exe` before it is zipped and packaged, then the finished `setup.exe`.

### Option A: SignPath Foundation (free for open source)

1. The repository must be public, under an OSI-approved licence, and built by GitHub Actions (this workflow). Apply at <https://signpath.org>.
2. Install the SignPath GitHub App on the repo, as their onboarding asks.
3. In the SignPath project create two **artifact configurations**:

   `app-folder`:
   ```xml
   <?xml version="1.0" encoding="utf-8"?>
   <artifact-configuration xmlns="http://signpath.io/artifact-configuration/v1">
     <zip-file>
       <pe-file path="PyOraDesk.exe">
         <authenticode-sign/>
       </pe-file>
     </zip-file>
   </artifact-configuration>
   ```

   `installer`:
   ```xml
   <?xml version="1.0" encoding="utf-8"?>
   <artifact-configuration xmlns="http://signpath.io/artifact-configuration/v1">
     <zip-file>
       <pe-file path="PyOraDesk-*-setup.exe">
         <authenticode-sign/>
       </pe-file>
     </zip-file>
   </artifact-configuration>
   ```
4. Add secret `SIGNPATH_API_TOKEN` and variables `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`, `SIGNPATH_POLICY_SLUG` (usually `release-signing`), then set `SIGNING_PROVIDER` = `signpath`.

SignPath Foundation release signing usually needs a manual approval in their web UI per release; the workflow waits up to 10 minutes for it.

### Option B: Azure Artifact Signing (paid)

About $10/month (Basic tier). Needs identity validation of you as an individual or organisation.

1. Create an Artifact Signing account and a *Public Trust* certificate profile in Azure.
2. Create an app registration with a federated credential for this GitHub repo (OIDC), and give it the *Artifact Signing Certificate Profile Signer* role.
3. Add secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` and variables `AZURE_SIGNING_ENDPOINT` (e.g. `https://eus.codesigning.azure.net/`), `AZURE_SIGNING_ACCOUNT`, `AZURE_CERT_PROFILE`, then set `SIGNING_PROVIDER` = `azure`.

## Known gotchas

- **Do not change `APP_NAME` ("OracleQueryTool") in `pyOraDesk.py`.** It names the settings folder and the Credential Manager entries; changing it orphans every user's saved profiles and passwords.
- **Do not change `AppId` in `installer.iss`** after the first release, or upgrades install side by side instead of replacing the old version.
- The spec forces in all of `cryptography`. python-oracledb's thin mode imports it from compiled code PyInstaller can't analyse; without it every connection fails with `DPY-3016`.
- Antivirus false positives on PyInstaller apps are common for unsigned builds. One-folder mode and no UPX (both already set) reduce them; signing reduces them most.
