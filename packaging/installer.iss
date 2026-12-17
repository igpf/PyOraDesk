; =============================================================================
;  PyOraDesk - Inno Setup script (works with Inno Setup 6 and 7)
;
;  Build (after PyInstaller has produced dist\PyOraDesk\):
;      packaging\build.ps1 -Version 1.2.3      (finds ISCC.exe for you), or
;      "<Inno Setup folder>\ISCC.exe" /DAppVersion=1.2.3 packaging\installer.iss
;  Output:
;      dist\installer\PyOraDesk-1.2.3-setup.exe
;
;  ---- Quick map for an NSIS user ------------------------------------------
;  NSIS is a scripting language: you write the install steps (SetOutPath,
;  File, CreateShortCut, WriteRegStr, and an Uninstall section that mirrors
;  them by hand).
;  Inno Setup is declarative: you list WHAT to install in [Sections], and Inno
;  works out the steps, the wizard pages AND the uninstaller itself. You
;  never write an uninstall section; everything listed in [Files], [Icons]
;  and [Registry] is logged during install and removed on uninstall.
;
;    NSIS                                 Inno Setup
;    !define NAME "x"                     #define Name "x"   (ISPP preprocessor)
;    makensis /DVER=1.0                   ISCC /DAppVersion=1.0
;    Name / OutFile / InstallDir          [Setup] AppName / OutputBaseFilename / DefaultDirName
;    RequestExecutionLevel user           PrivilegesRequired=lowest
;    Section + SetOutPath + File /r       [Files] line with recursesubdirs
;    CreateShortCut                       [Icons]
;    Optional Section / components page   [Tasks] (checkbox on the "additional tasks" page)
;    Exec after install (finish page)     [Run] with postinstall flag
;    Uninstall section, Delete/RMDir      automatic; [UninstallDelete] only for extras
;    WriteUninstaller + Add/Remove regs   automatic (from AppId, AppName, AppVersion...)
;    $INSTDIR, $DESKTOP, $SMPROGRAMS      {app}, {autodesktop}, {autoprograms}
;    Function .onInit (NSIS code)         [Code] section in Pascal Script (not needed here)
;
;  Constants in {curly braces} are expanded at install time. {{ is a literal {.
;  #define / {#Name} are expanded at COMPILE time by the preprocessor.
; =============================================================================

; ---- compile-time values -----------------------------------------------------
; AppVersion normally comes from the command line (/DAppVersion=...), which the
; GitHub workflow sets from the git tag. This default is only for local test builds.
#ifndef AppVersion
  #define AppVersion "0.1.1"
#endif

#define AppName      "PyOraDesk"
#define AppExeName   "PyOraDesk.exe"
#define AppPublisher "Ivan Perez"
#define AppURL       "https://github.com/igpf/pyOraDesk"
; Paths are relative to THIS .iss file (SourcePath), not the current directory.
#define BuildDir     "..\dist\PyOraDesk"

[Setup]
; AppId identifies the app in "Installed apps" and lets a newer setup.exe
; upgrade an older install in place. NEVER change it after the first release,
; or Windows will see two different apps. (The doubled {{ is Inno's escape for a
; literal "{" - the real GUID is {4D81...}.)
AppId={{4D8193B1-CB33-41EE-93EC-622A2C6B692F}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases

; Per-user install by default: no UAC prompt, installs to
; %LOCALAPPDATA%\Programs\PyOraDesk. The dialog lets someone who wants it choose
; "all users" (Program Files, needs admin). {autopf}/{autoprograms}/{autodesktop}
; follow whichever mode was picked.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
; Skip the "Start menu folder" page; we create one shortcut, no folder needed.
DisableProgramGroupPage=yes

; PyInstaller built a 64-bit exe on a 64-bit Python, so refuse 32-bit Windows.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

; If PyOraDesk is running during an upgrade/uninstall, offer to close it
; (Restart Manager) instead of failing on locked files.
CloseApplications=yes

OutputDir=..\dist\installer
OutputBaseFilename={#AppName}-{#AppVersion}-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Icon shown in Settings > Apps for the uninstall entry.
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
#if FileExists(AddBackslash(SourcePath) + "pyoradesk.ico")
SetupIconFile=pyoradesk.ico
#endif

; Code signing: NOT done here. The GitHub workflow signs PyOraDesk.exe before
; this script runs and signs the finished setup.exe afterwards. (Inno's
; SignTool= directive would also work, but only with a certificate on the
; build machine, which SignPath / Azure don't give you.)

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
; A [Tasks] entry is a checkbox on the "Select Additional Tasks" page.
; "unchecked" = off by default (like an unselected optional Section in NSIS).
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Runs BEFORE [Files] is copied. On an upgrade, wipe the old PyInstaller
; runtime folder so DLLs/modules that a newer build no longer uses don't
; linger. Only touches {app}\_internal, which this installer owns.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
; The whole PyInstaller output folder (exe + _internal\). Equivalent of NSIS
; "SetOutPath $INSTDIR / File /r dist\PyOraDesk\*.*". Every file copied here is
; recorded and removed again by the uninstaller.
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Ship the licence and readme next to the exe (skipped if the file doesn't exist).
#if FileExists(AddBackslash(SourcePath) + "..\LICENSE")
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
#endif
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Start menu shortcut (directly in Programs, no sub-folder).
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
; Desktop shortcut, only if the "desktopicon" task was ticked.
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
; "Launch PyOraDesk" checkbox on the last wizard page. skipifsilent = don't
; start it during a /SILENT or /VERYSILENT install.
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; -----------------------------------------------------------------------------
; Uninstall
;
; There is deliberately NO [UninstallDelete] section. The uninstaller removes
; exactly what [Files]/[Icons] installed and nothing else.
;
; User data is NOT touched and must stay that way:
;   %APPDATA%\OracleQueryTool\   saved connection profiles, history
;   Windows Credential Manager   saved passwords (keyring service "OracleQueryTool")
; Users who reinstall or upgrade keep their profiles. Do not add a line such as
;   Type: filesandordirs; Name: "{userappdata}\OracleQueryTool"
; here: with an all-users install it would run as admin and could only ever
; reach the admin's own profile anyway.
; -----------------------------------------------------------------------------
