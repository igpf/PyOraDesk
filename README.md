# PyOraDesk

A free, open-source Windows desktop app for working with Oracle databases. You can run SQL, browse schema objects, and view table data in a grid that filters and sorts on the server. It is one Python file (`pyOraDesk.py`) built on Tkinter. The Windows download needs no Python and no Oracle Client.

**[Download the latest release](https://github.com/igpf/pyOraDesk/releases/latest)** · [Report an issue](https://github.com/igpf/pyOraDesk/issues) · MIT License

> **Status:** early release. Expect rough edges and please report them. Destructive SQL runs without confirmation, so read [Known limitations](#known-limitations-and-security-notes) before you point it at a production database.

---

## Screenshots

**SQL Worksheet:** the object browser on the left, with a table drilled down to its columns and constraints, plus a query with its results and the history panel (the failed statement is in red).

![SQL Worksheet with object browser, results and history](docs/screenshots/worksheet.png)

**Data grid:** a table tab filtered to `COUNTRY = CA` and sorted on the server by `CREDIT_LIMIT` descending (▼ in the header). `(null)` is greyed out and numbers are right-aligned.

![Table data grid with filter and sort](docs/screenshots/grid.png)

<sub>Rendered from the real code with simulated database responses on Linux (Tk "clam" theme), so fonts and widgets look a little different on Windows. All names and figures are made up.</sub>

---

## Download and install (Windows)

Requires Windows 10 or 11, 64-bit. Go to the [Releases page](https://github.com/igpf/pyOraDesk/releases/latest) and pick one of these:

| File | Use it when |
|---|---|
| `PyOraDesk-<version>-setup.exe` | You want a normal install with a Start menu entry and an uninstaller. |
| `PyOraDesk-<version>-portable.zip` | You can't or don't want to install anything. |
| `SHA256SUMS.txt` | You want to check that the download is intact (optional). |

Neither option needs Python or an Oracle Client for Oracle 12.1 and newer. Oracle 11g and older still need [Instant Client](#oracle-versions-older-than-121).

### Installer (setup.exe)

- By default it installs **for the current user only**, with no admin prompt, into `%LOCALAPPDATA%\Programs\PyOraDesk`. The first page lets you pick **all users** instead (Program Files, needs admin).
- It adds a Start menu shortcut, and a desktop icon if you tick that option.
- **Upgrading:** run the newer setup.exe. It replaces the old version in place, and it offers to close PyOraDesk if it is running.
- **Uninstalling:** *Settings > Apps > Installed apps > PyOraDesk > Uninstall*. Your profiles, history, settings and saved passwords are kept (see [Where data is stored](#where-data-is-stored)).

### Portable zip

Unzip it anywhere, open the `PyOraDesk` folder, and run `PyOraDesk.exe`. Keep the `_internal` folder next to the exe because the app can't run without it. To remove the app, delete the folder. The portable copy shares profiles and saved passwords with an installed copy.

### "Windows protected your PC" (SmartScreen)

Release builds are **not code-signed yet**, so Windows SmartScreen shows a blue "Windows protected your PC" screen the first time you run the setup or the exe. Your browser may also say the file "isn't commonly downloaded". To go ahead:

1. Click **More info**.
2. Check that the file name is the one you downloaded from the Releases page, then click **Run anyway**.

If you want to check the file first, compare its hash with `SHA256SUMS.txt` from the same release:

```powershell
Get-FileHash .\PyOraDesk-1.0.0-setup.exe -Algorithm SHA256
```

Some antivirus products flag unsigned PyInstaller apps by mistake. The build already uses one-folder mode without UPX to reduce this. If yours quarantines the file, please [open an issue](https://github.com/igpf/pyOraDesk/issues) and name the antivirus product.

### Oracle versions older than 12.1

`oracledb` thin mode only connects to Oracle **12.1 or newer**. On 11g and older you get a `DPY-3010` error. For those databases:

1. Install [Oracle Instant Client](https://www.oracle.com/database/technologies/instant-client.html) (64-bit).
2. In the connection bar, tick **Thick mode (Oracle < 12.1)** and enter the **Instant Client dir**.
3. Do this **before the first connect** after starting the app. Thick mode starts once per process and can't be switched back to thin without restarting.

When running from source, you can make thick mode the default by setting `THICK_MODE_LIB_DIR` near the top of `pyOraDesk.py` (e.g. `r"C:\oracle\instantclient_21_13"`).

## Getting started

Enter a user, a password and a DSN (`host:port/service` or a TNS alias; the default is `localhost:1521/ORCLPDB1`). Then click **Connect** or press **Enter** in the password box. The status bar shows the Oracle version and whether you are in thin or thick mode. **Save profile** remembers the connection, and the app loads the last profile you used when it starts.

To use **TNS aliases** instead of `host:port/service`, set the `TNS_ADMIN` environment variable to the folder that holds your `tnsnames.ora`.

---

## Running from source

Use this route if you want to change the code or run on macOS/Linux, where settings go to `~/.config` and passwords to the OS keyring.

- Python 3.10 or newer, 64-bit (current `oracledb` releases need 3.10+). Tkinter is part of Python itself, not a pip package.
- Packages (listed in `requirements.txt`):

  | Package    | Why                                           | Notes                                                                                                                             |
  | ---------- | --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
  | `oracledb` | Oracle driver                                 | Required. Thin mode by default, no Oracle Client needed                                                                           |
  | `keyring`  | Saves passwords to Windows Credential Manager | Optional. Without it (or with no usable backend), profiles still save but passwords don't, and the checkbox is disabled          |
  | `tksheet`  | Results and data grids                        | Required. Pinned below 8 because its API changes between major versions. If it's missing, the app shows the install command and exits |

On Windows:

1. **Install Python** from [python.org/downloads](https://www.python.org/downloads/windows/) (3.12 or 3.13, *Windows installer 64-bit*). In the installer, keep **tcl/tk and IDLE** ticked (that is Tkinter, and it's on by default) and tick **Add python.exe to PATH**.
   - Already have Python? Check Tkinter with `py -m tkinter`. A small test window means it's there. If you get `No module named tkinter`, re-run the installer, choose **Modify**, and tick **tcl/tk and IDLE**. You can't `pip install` Tkinter.
2. **Get the code and install the packages** in a Command Prompt:

   ```
   git clone https://github.com/igpf/pyOraDesk.git
   cd pyOraDesk
   py -m venv .venv
   .venv\Scripts\activate
   py -m pip install --upgrade pip
   py -m pip install -r requirements.txt
   ```

3. **Run it:** `py pyOraDesk.py` (with the venv activated). The title bar and *Help > About* show version `dev` when running from source.

## Building the installer

`packaging\build.ps1` builds the PyInstaller app folder, the portable zip and (if Inno Setup 6 or 7 is installed) the setup.exe:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Version 1.0.0
```

The output goes to `dist\`. Local builds are unsigned. **[BUILDING.md](BUILDING.md)** covers the prerequisites, how the version and build date are stamped in, the GitHub Actions release workflow, code signing (SignPath Foundation or Azure), and the gotchas.

---

## Features

### SQL Worksheet

- **F5**, **Ctrl+Enter** or **▶ Execute** runs the editor contents, or only the selected text if there is a selection.
- **One statement per run.** Trailing `;` and `/` are stripped from plain SQL (avoids ORA-00911 when pasting from SQL Developer); `BEGIN`/`DECLARE` blocks keep their `;` and only lose a trailing `/`. A script with several statements fails; select and run them one at a time.
- Queries run on a background thread so the window stays responsive. **■ Cancel** or **Esc** stops a running statement.
- The result grid shows up to 1,000 rows (`WORKSHEET_MAX_ROWS`); the status bar says when results were cut off. CLOBs come back as text and BLOBs as bytes (shown as hex, or `<n bytes>` when long). The worksheet grid does not sort.
- DML reports rows affected and, when a transaction is open, "transaction pending (Commit or Rollback)".
- **Autocommit is off.** Use **Commit** and **Rollback**. Disconnecting or closing with pending changes asks whether to commit (Yes / No = roll back / Cancel).
- **Export CSV** saves the current results (UTF-8 with BOM so Excel opens it correctly).
- Editor colours: black background, bright blue text (`#6CB6FF`). Change `EDITOR_FG` and the other constants at the top of the file to adjust.
- The SQL Worksheet tab cannot be closed (it has no X, and Ctrl+W and middle-click are ignored on it).

### History panel

To the right of the editor.

- Every statement run is recorded with its time, connection (`USER@dsn`) and result (row count or the first line of the Oracle error). Failures are shown in red with ✗.
- Re-running an identical statement moves it to the top instead of duplicating it. The 500 most recent entries are kept (`HISTORY_MAX`).
- The search box filters as you type (**Esc** clears). Selecting an entry shows the full SQL and its details in a preview pane.
- **Double-click** or **Enter** loads into the editor (replacing its contents). **Delete** removes the entry. Right-click: Load (replace editor), Insert at cursor, Run, Copy, Delete.
- **Clear all** deletes the whole history after confirmation.

### Object browser

Left-hand tree, using its own second connection so it keeps working while a worksheet query runs.

- Categories: Tables, Views, Packages, Procedures, Functions, Sequences, Triggers, each with a count once loaded. Invalid objects are marked `(INVALID)`; recycle-bin (`BIN$`) objects are hidden.
- **Schema box:** type part of a name to narrow the list. **Enter** picks the exact or only match (or opens the dropdown if several match); **↓** opens the dropdown; **Esc** reverts.
- **Search box:** **Enter** searches every category in the selected schema at once (name contains the text). Matching categories expand, empty ones stay closed, and a match count is shown. **Esc** clears. Search covers the selected schema only.
- **⟳** reloads the tree.
- **Last schema remembered** per login and database (e.g. `IVAN@dbhost:1521/PROD`). If it's no longer visible, the browser opens your own schema and says why in the status bar.
- **Lazy loading:** each branch is queried only when expanded.
- **Drill-down:**
  - Tables → Columns (type, NOT NULL), Indexes (with UNIQUE and column list), Constraints (PK/UQ/FK/CHECK; FKs show the referenced table; system-generated NOT NULL checks are hidden). Views → Columns.
  - Packages → procedures and functions (including overloads) → arguments and return type.
  - Standalone procedures and functions → arguments. Sequences and triggers are listed but don't expand.
- **Double-click** or **Enter:** a table or view opens a data grid tab; a package, procedure, function or trigger opens its source; a packaged routine opens the package and scrolls to its implementation in the body.
- **Right-click:** Open data, SELECT * into worksheet (tables/views), View source (code), Show DDL, Copy name (`OWNER.NAME`), Refresh.

### Data grid (table/view tabs)

- **Server-side filtering:** pick a column and operator (contains, starts with, ends with, `=`, `<>`, `>`, `>=`, `<`, `<=`, in (a,b,c), like, is null, is not null), type a value, and/or type a raw `WHERE` clause. **Enter** in either box applies; **Clear** resets.
- **Ignore case** (on by default) applies to the text operators and to `=` on text columns.
- Filter values are sent as bind variables and converted to the column type. Dates use ISO format (`2026-12-15` or `2026-12-15 13:45`); a date-only value with `=` matches the whole day. The raw `WHERE` box is inserted as typed, not bound.
- **Server-side sorting:** click a header to cycle ascending → descending → off. **Shift+click** adds a secondary sort; headers show ▲/▼ and the sort order. Only scalar types (text, numbers, dates, timestamps, intervals, RAW, ROWID) sort; CLOB, BLOB and similar columns don't.
- **Paging:** 500 rows at a time (`PAGE_SIZE`) with **Load more**. Uses `ROWNUM` paging, so it works on every Oracle version; tables get `ROWID` as a tie-breaker so pages are stable. **Count** runs `COUNT(*)` with the current filter on demand. **⟳ Refresh** reloads.
- Grid lines, alternating row colours, row numbers, right-aligned numbers, greyed `(null)`.
- Select cells or ranges and copy with **Ctrl+C**. Right-click: Copy rows with headers (tab-separated), Show record. Double-clicking a row opens a vertical record view.
- **Export CSV** saves the rows loaded so far.
- `LONG` and `LONG RAW` columns are left out (named in the status line), because Oracle rejects them in the paging subquery.

### Source and DDL tabs

- Package source shows the spec and body, each as `CREATE OR REPLACE …` followed by `/`.
- **Find** box with **Next** (or **Enter**) searches case-insensitively and wraps around; **Ctrl+F** in the text jumps to the Find box.
- **Show DDL** uses `DBMS_METADATA.GET_DDL`.

### Layout

- Data, source and DDL tabs have a close **X** (turns red on hover). **Ctrl+W** and middle-click also close them. Opening an object that already has a tab switches to it.
- **Ctrl+Shift+B** toggles the object browser (also the ◀ button or **View → Object Browser**).
- **Ctrl+Shift+H** toggles history (also the ▶ button or **View → History**).
- History defaults to 30% of the editor row width, stored as a percentage so it survives window resizing.
- **View → Reset layout** restores the default panel sizes and visibility.
- **Help → Project page on GitHub** opens the repository. **Help → About PyOraDesk** shows the version, build date, author, licence and GitHub link, plus the Python, `oracledb` and `tksheet` versions. Please include that line when you report a bug.
- The title bar shows the version, for example `PyOraDesk 1.0.0` (or `PyOraDesk dev` from source).
- Window size and position are restored on startup and pulled back on-screen if a monitor was disconnected.

### Keyboard shortcuts

| Keys | Action |
|---|---|
| F5, Ctrl+Enter | Run worksheet (selection only, if any) |
| Esc | Cancel the running statement (in the schema/search/history boxes: revert or clear) |
| Ctrl+W, middle-click on a tab | Close tab |
| Ctrl+Shift+B | Toggle object browser |
| Ctrl+Shift+H | Toggle history |
| Ctrl+C | Copy selected grid cells |
| Ctrl+F | Find (source/DDL tabs) |
| Enter | Connect (password box), apply filter (data grid), open object (tree), load entry (history) |
| Delete | Delete history entry |

---

## Where data is stored

All files are in `%APPDATA%\OracleQueryTool\` (on macOS/Linux, `~/.config/OracleQueryTool/`):

| File            | Contents                                                                                                                         |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `profiles.json` | Connection profiles (user, DSN, thick-mode flag, Instant Client folder, save-password flag), the last-used profile, and last-used schema per login/database. **No passwords.** |
| `settings.json` | Window size/position/maximized state, panel visibility, divider positions, worksheet editor text                                 |
| `history.json`  | Query history, as plain text                                                                                                     |

**Passwords** are stored only if you tick **Save password (OS credential store)**, and only in Windows Credential Manager (or the macOS/Linux keyring) under the service name `OracleQueryTool`, keyed by profile name (Control Panel → Credential Manager → Windows Credentials). If `keyring` is unavailable, passwords are not saved at all; there is no plain-text fallback. Saving a profile with the box unticked removes its stored password. **Delete** removes a profile and its password after confirmation. If you leave the profile name empty, **Save profile** names it `user@dsn`.

Table, source and DDL tabs are not reopened on startup, since they need a live connection.

**Uninstalling never deletes this data.** To remove everything, delete `%APPDATA%\OracleQueryTool\` and the `OracleQueryTool` entries in Credential Manager yourself.

The folder and credential name are still `OracleQueryTool`, which was the app's original name. They are kept on purpose: renaming them would orphan everyone's saved profiles and passwords.

---

## Known limitations and security notes

- **No confirmation on destructive statements.** `DROP`, `TRUNCATE`, `DELETE` and so on run without a prompt. DDL commits implicitly, so **Rollback** won't undo it. **Use a read-only database account** unless you need to write.
- **One statement per run.** Multi-statement scripts aren't split.
- **Grid tabs share the worksheet's connection and transaction.** They see uncommitted changes and wait while a worksheet query runs. Only the object browser and source/DDL tabs use the second connection.
- **History stores literal values.** Anything in a `WHERE` clause (names, folio numbers, other PII) is written to `history.json` in plain text. Use **Clear all** regularly if you query sensitive data.
- **Credential Manager protects against other Windows users, not other programs running as you.** Don't save passwords for accounts with write access to production. Check your organisation's policy on storing database credentials on workstations.
- **Settings are saved only on a clean close.** A crash or Task Manager kill loses that session's layout changes and unsaved editor text.
- **Thick mode is one-way per session.** Tick it before the first connect; switching back to thin needs a restart.
- **Object search matches upper-case names.** The search text is upper-cased, so mixed-case (quoted) object names won't match.
- **Sorting on unindexed columns** of very large tables makes Oracle sort the whole table to return one page. Press **Esc** to cancel if it's slow.
- **Other schemas' source and DDL** often show "not visible": `ALL_SOURCE` only returns code you have privileges on, and Show DDL usually needs `SELECT_CATALOG_ROLE`.
- **Renaming a profile** by saving under a new name leaves the old profile and its password behind until you delete it.
- **Unsigned builds.** Until code signing is set up, SmartScreen warns on first run and some antivirus products may flag the exe (see [above](#windows-protected-your-pc-smartscreen)).
- **Windows-first.** The release builds are Windows x64 only. Running from source on macOS/Linux works but gets little testing.

---

## License

PyOraDesk is released under the [MIT License](LICENSE). Copyright (c) 2026 Ivan Perez. You can use, copy, modify and redistribute it, including commercially, as long as the copyright and licence notice are kept. It comes with no warranty.

The Windows builds bundle Python and third-party packages (`oracledb`, `keyring`, `tksheet`, `cryptography` and their dependencies). Each of these keeps its own licence.
