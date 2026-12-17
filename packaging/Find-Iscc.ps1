<#
  Prints the full path of Inno Setup's command-line compiler (ISCC.exe), or
  nothing if Inno Setup isn't installed. Works for Inno Setup 6 and 7, 32- or
  64-bit edition, all-users or per-user install. Newest version wins.

  Used by build.ps1 and by the GitHub release workflow:
      $iscc = & packaging\Find-Iscc.ps1
#>
$candidates = [System.Collections.Generic.List[string]]::new()

# 1. On PATH (e.g. installed by a package manager that adds it)
$onPath = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($onPath) { $candidates.Add($onPath.Source) }

# 2. Where the Inno Setup installer recorded itself (uninstall registry keys)
$uninstall = @(
    "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup *_is1",
    "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup *_is1",
    "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup *_is1"
)
foreach ($key in $uninstall) {
    Get-ItemProperty -Path $key -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.InstallLocation) { $candidates.Add((Join-Path $_.InstallLocation "ISCC.exe")) }
    }
}

# 3. Default folders: "Inno Setup 6", "Inno Setup 7", ...
foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, "$env:LOCALAPPDATA\Programs")) {
    if ($root) {
        Get-ChildItem -Path (Join-Path $root "Inno Setup *\ISCC.exe") -ErrorAction SilentlyContinue |
            ForEach-Object { $candidates.Add($_.FullName) }
    }
}

$candidates |
    Where-Object { Test-Path $_ } |
    Select-Object -Unique |
    Sort-Object -Descending -Property @(
        # newest by file version; folder name ("Inno Setup 7" > "6") breaks ties
        { try { [version](((Get-Item $_).VersionInfo.FileVersion) -replace '[^0-9.].*$', '') }
          catch { [version]"0.0" } },
        { $_ }
    ) |
    Select-Object -First 1
