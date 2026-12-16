# Oracle Query Tool

A single-file desktop app (`oracle_query_tool.py`, Python + Tkinter) for running SQL against Oracle databases, browsing schema objects, and viewing table data in a filterable, sortable grid. Built for Windows.

> **Status:** prototype. It has been tested with simulated database responses only. It has **not** yet been run against a real Oracle database or against the real Windows Credential Manager.

---

## Requirements

- Python 3 on Windows (Tkinter is included with the standard python.org installer)
- Packages:

  ```
  pip install oracledb keyring "tksheet>=7,<8"
  ```

  | Package    | Why                                           | Notes                                                                                                                  |
  | ---------- | --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
  | `oracledb` | Oracle driver                                 | Thin mode by default, no Oracle client needed                                                                          |
  | `keyring`  | Saves passwords to Windows Credential Manager | Optional. Without it, profiles still save, passwords don't                                                             |
  | `tksheet`  | Results and data grids                        | Pinned below 8 because its API changes between major versions. If missing, the app shows the install command and exits |

### Oracle versions older than 12.1

`oracledb` thin mode only connects to Oracle **12.1 or newer**. Against 11g and older you will get a `DPY-3010` error. For those databases:

1. Install [Oracle Instant Client](https://www.oracle.com/database/technologies/instant-client.html).
2. In the connection bar, tick **Thick mode** and enter the Instant Client folder.

## Running

```
python oracle_query_tool.py
```

Enter a user, password, and DSN (either `host:port/service` or a TNS alias), then connect. On startup the app loads the last profile you connected with.

---

## Features

### SQL Worksheet

- **F5** or **Ctrl+Enter** runs the editor contents, or only the selected text if there is a selection.
- Trailing `;` and `/` are stripped from plain SQL (avoids ORA-00911 when pasting from SQL Developer) but kept for `BEGIN`/`DECLARE` blocks.
- Queries run on a background thread so the window stays responsive. **Cancel** or **Esc** stops a running query.
- Result grid shows up to 1,000 rows (`MAX_ROWS`). CLOBs are returned as strings.
- **Autocommit is off.** Use **Commit** and **Rollback**. Closing or disconnecting with pending changes asks whether to commit.
- **Export CSV** saves the current results.
- Editor colours: black background, bright blue text (`#6CB6FF`). Change `EDITOR_FG` / related constants at the top of the file to adjust.
- The SQL Worksheet tab cannot be closed by any route (no X, Ctrl+W and middle-click are ignored).

### History panel

To the right of the editor.

- Every statement run is recorded with its time, connection, and result (row count or Oracle error). Failures are shown in red with ✗.
- Re-running an identical statement moves it to the top instead of duplicating it. The 500 most recent entries are kept.
- Search box filters as you type; selecting an entry shows the full SQL in a preview pane.
- **Double-click** or **Enter** loads into the editor. **Delete** removes the entry. Right-click: Load, Insert at cursor, Run, Copy, Delete.

### Object browser

Left-hand tree, using its own second connection so it keeps working while a worksheet query runs.

- **Schema box:** type part of a name to narrow the list. **Enter** picks the exact or only match; **↓** opens the dropdown; **Esc** reverts.
- **Search box:** **Enter** searches every object category in the selected schema at once. Matching categories expand, empty ones stay closed, and a match count is shown. **Esc** clears. Search covers the selected schema only, not all schemas.
- **Last schema remembered** per login and database (e.g. `IVAN@dbhost:1521/PROD`). If it's no longer accessible, the browser falls back to your own schema and says why.
- **Lazy loading:** each branch is queried only when expanded.
- **Drill-down:**
  - Tables → Columns (type, NOT NULL), Indexes, Constraints (PK/UQ/FK/CHECK, FKs show the referenced table). Views → Columns.
  - Packages → procedures and functions (including overloads) → arguments and return type.
  - Standalone procedures/functions → arguments. Sequences and triggers are listed but don't expand.
- **Double-click:** a table or view opens a data grid tab; code opens its source (a packaged routine scrolls to it in the body).
- **Right-click:** Open data, `SELECT *` into worksheet, View source, Show DDL, Copy name, Refresh.

### Data grid (table/view tabs)

- **Server-side filtering:** choose column, operator, value, and/or type a raw `WHERE` clause. Values are bound as bind variables and converted to the column type. A date with `=` matches the whole day.
- **Server-side sorting:** click a header to cycle ascending → descending → off. **Shift+click** adds a secondary sort. CLOB/BLOB columns can't be sorted.
- **Paging:** 500 rows at a time with **Load more**. **Count** runs `COUNT(*)` with the current filter on demand.
- Grid lines, alternating row colours, row numbers, right-aligned numbers, greyed `(null)`.
- Select cells or ranges and copy with **Ctrl+C**. Right-click: Copy rows with headers, Show record. Double-clicking a row opens a vertical record view.
- **Export CSV** saves the rows loaded so far.
- `LONG` columns are omitted (named in the status bar), because Oracle rejects them in the paging subquery.

### Layout

- Data and source tabs have a close **X** (turns red on hover). **Ctrl+W** and middle-click also close them.
- **Ctrl+Shift+B** toggles the object browser (also the ◀ button or **View → Object Browser**).
- **Ctrl+Shift+H** toggles history (also the ▶ button or **View → History**).
- History defaults to 30% of the editor row width, stored as a percentage so it survives window resizing.
- **View → Reset layout** restores defaults.

---

## Where data is stored

All files are in `%APPDATA%\OracleQueryTool\`:

| File            | Contents                                                                                                                           |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `profiles.json` | Connection profiles (user, DSN, thick-mode flag, Instant Client folder) and last-used schema per login/database. **No passwords.** |
| `settings.json` | Window size/position/maximized state, panel visibility, divider positions, worksheet editor text                                   |
| `history.json`  | Query history, as plain text                                                                                                       |

**Passwords** are stored only if you tick **Save password**, and only in Windows Credential Manager under the name `OracleQueryTool` (Control Panel → Credential Manager → Windows Credentials). If `keyring` is unavailable, passwords are not saved at all; there is no plain-text fallback. Unticking **Save password** and saving removes the stored password. **Delete** removes a profile and its password.

Table and source tabs are not reopened on startup, since they need a live connection.

---

## Known limitations and security notes

- **No confirmation on destructive statements.** `DROP`, `TRUNCATE`, `DELETE` and so on run without a prompt. DDL commits implicitly, so **Rollback** won't undo it. **Use a read-only database account** unless you need to write.
- **Grid tabs share the worksheet's connection and transaction.** They show uncommitted changes and wait while a worksheet query runs.
- **History stores literal values.** Anything in a `WHERE` clause (names, folio numbers, other PII) is written to `history.json` in plain text. Clear it regularly if you query sensitive data.
- **Credential Manager protects against other Windows users, not other programs running as you.** Don't save passwords for accounts with write access to production. Check your organisation's policy on storing database credentials on workstations.
- **Settings are saved only on a clean close.** A crash or Task Manager kill loses that session's layout changes and unsaved editor text.
- **Sorting on unindexed columns** of very large tables makes Oracle sort the whole table to return one page. Press **Esc** to cancel if it's slow.
- **Other schemas' source and DDL** often show "not visible": `ALL_SOURCE` only returns code you have privileges on, and Show DDL usually needs `SELECT_CATALOG_ROLE`.
- **Renaming a profile** by saving under a new name leaves the old profile and its password behind until you delete it.
- **Not tested against a real Oracle database.** The dictionary queries (`ALL_OBJECTS`, `ALL_ARGUMENTS`, `ALL_CONSTRAINTS`, etc.), real Credential Manager, and the tab close icons under the Windows theme are all unverified.
