# PyOraDesk

A single-file desktop app (`pyOraDesk.py`, Python + Tkinter) for running SQL against Oracle databases, browsing schema objects, and viewing table data in a filterable, sortable grid. Built and tuned for Windows; it also starts on macOS/Linux (settings go to `~/.config`, passwords to the OS keyring).

> **Status:** prototype. It has been tested with simulated database responses only. It has **not** yet been run against a real Oracle database or against the real Windows Credential Manager.

> **Naming:** the window title is *PyOraDesk*, but settings still live in `%APPDATA%\OracleQueryTool\` and saved passwords are still stored under `OracleQueryTool` (`APP_NAME` in the code). Changing `APP_NAME` would orphan existing profiles and saved passwords, so do it deliberately (and migrate the folder) if at all.

---

## Screenshots

**SQL Worksheet:** object browser on the left with a table drilled down to columns and constraints, a query with its results, and the history panel (the failed statement is shown in red).

![SQL Worksheet with object browser, results and history](docs/screenshots/worksheet.png)

**Data grid:** a table tab filtered to `COUNTRY = CA` and sorted server-side by `CREDIT_LIMIT` descending (▼ in the header), with `(null)` greyed out and numbers right-aligned.

![Table data grid with filter and sort](docs/screenshots/grid.png)

<sub>Rendered from the real code with simulated database responses on Linux (Tk "clam" theme), so fonts and widgets look a little different from Windows. All names and figures are made up.</sub>

---

## Requirements

- Python 3.10 or newer, 64-bit (current `oracledb` releases need 3.10+). Tkinter is part of Python itself, not a pip package.
- Packages:

  ```
  pip install oracledb keyring "tksheet>=7,<8"
  ```

  | Package    | Why                                           | Notes                                                                                                                    |
  | ---------- | --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
  | `oracledb` | Oracle driver                                 | Required. Thin mode by default, no Oracle client needed                                                                  |
  | `keyring`  | Saves passwords to Windows Credential Manager | Optional. Without it (or with no usable backend), profiles still save, passwords don't, and the checkbox is disabled    |
  | `tksheet`  | Results and data grids                        | Required. Pinned below 8 because its API changes between major versions. If missing, the app shows the install command and exits |

### Installing on Windows (quick version)

1. **Install Python** from [python.org/downloads](https://www.python.org/downloads/windows/) (3.12 or 3.13, *Windows installer 64-bit*). In the installer, keep **tcl/tk and IDLE** ticked (that is Tkinter; it's on by default) and tick **Add python.exe to PATH**.
   - Already have Python? Check Tkinter with `py -m tkinter`. A small test window means it's there. If you get `No module named tkinter`, re-run the installer, choose **Modify**, and tick **tcl/tk and IDLE**. You can't `pip install` Tkinter.
2. **Install the packages** in a Command Prompt in the project folder. A virtual environment is optional but keeps things tidy:

   ```
   cd C:\DEVELOP\PyOraDesk
   py -m venv .venv
   .venv\Scripts\activate
   py -m pip install --upgrade pip
   py -m pip install oracledb keyring "tksheet>=7,<8"
   ```

3. **Run it:** `py pyOraDesk.py` (with the venv activated).

Nothing else is needed for Oracle 12.1 or newer: `oracledb` thin mode talks to the database directly, with no Oracle Client, no `tnsnames.ora` and no environment variables. `keyring` uses Windows Credential Manager out of the box. The only extra is Oracle Instant Client for Oracle 11g and older (see below). To use **TNS aliases** instead of `host:port/service`, set `TNS_ADMIN` to the folder that holds your `tnsnames.ora`.

### Oracle versions older than 12.1

`oracledb` thin mode only connects to Oracle **12.1 or newer**. Against 11g and older you get a `DPY-3010` error. For those databases:

1. Install [Oracle Instant Client](https://www.oracle.com/database/technologies/instant-client.html).
2. In the connection bar, tick **Thick mode (Oracle < 12.1)** and enter the **Instant Client dir**.
3. Do this **before the first connect** after starting the app. Thick mode is initialised once per process and can't be switched back to thin without restarting.

To default to thick mode, set `THICK_MODE_LIB_DIR` near the top of `pyOraDesk.py` (e.g. `r"C:\oracle\instantclient_21_13"`).

## Running

```
python pyOraDesk.py
```

Enter a user, password and DSN (`host:port/service` or a TNS alias; the default is `localhost:1521/ORCLPDB1`), then **Connect** or press **Enter** in the password box. The status bar shows the Oracle version and whether you're in thin or thick mode. On startup the app loads the last profile you connected with or saved.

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
- **Not tested against a real Oracle database.** The dictionary queries (`ALL_OBJECTS`, `ALL_ARGUMENTS`, `ALL_CONSTRAINTS`, etc.), real Credential Manager, and the tab close icons under the Windows theme are all unverified.
