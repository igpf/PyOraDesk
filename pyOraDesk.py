"""
PyOraDesk - Tkinter GUI for browsing and querying Oracle.

    pip install oracledb keyring "tksheet>=7,<8"
    python pyOraDesk.py

Saved profiles: user/DSN/thick settings in %APPDATA%\\OracleQueryTool\\profiles.json;
passwords (optional) in Windows Credential Manager via `keyring`, never on disk
in plain text. Without `keyring`, profiles still work but passwords aren't saved.

Layout
    Left : object browser (schema picker, name filter, lazy-loading tree)
           Tables/Views -> Columns, Indexes, Constraints
           Packages     -> subprograms -> arguments
           Procedures / Functions -> arguments
           Double-click a table/view -> data grid tab
           Double-click code         -> source tab (subprogram jumps to its body)
           Right-click               -> Open data, View source, Show DDL, Refresh...
    Right: tabs - SQL Worksheet (fixed) + data grids + source viewers

Data grid
    Filtering and sorting run on the SERVER (WHERE / ORDER BY with bind
    variables), then rows are paged in PAGE_SIZE at a time ("Load more").
    Click a header to sort (asc -> desc -> off), Shift+click for secondary sort.
    Double-click a row for a vertical record view, Ctrl+C copies selected rows.

Shortcuts
    F5 / Ctrl+Enter  run worksheet (selection only, if any)
    Esc              cancel the running statement
    Ctrl+W / middle-click on a tab   close tab

Thin mode (default) needs no Oracle client but requires Oracle DB 12.1+.
For 11g, tick "Thick mode" and point at an Oracle Instant Client folder.
"""

import csv
import datetime
import decimal
import json
import os
import platform
import queue
import re
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

import oracledb

try:
    import tksheet          # pip install "tksheet>=7,<8"
except ImportError:
    tksheet = None

# ---------------------------------------------------------- appearance
EDITOR_BG = "#000000"
EDITOR_FG = "#6CB6FF"        # bright blue; dark blue (#00008B) is unreadable on black
EDITOR_CURSOR = "#FFFFFF"
EDITOR_SELECT_BG = "#264F78"
EDITOR_FONT = ("Consolas", 11)

GRID_FONT = ("Segoe UI", 9, "normal")
GRID_HEADER_FONT = ("Segoe UI", 9, "bold")
GRID_ROW_HEIGHT = 22           # pixels (a string would mean "lines of text")
GRID_ALT_ROW_BG = "#F3F6FB"
GRID_LINES = "#D0D7E2"
GRID_HEADER_LINES = "#C3CCD9"
GRID_HEADER_BG = "#E8EDF5"
GRID_HEADER_FG = "#1F2D3D"
GRID_INDEX_BG = "#F6F8FB"
GRID_INDEX_FG = "#7A8699"
GRID_SELECTED_BG = "#CFE2FF"
GRID_NULL_FG = "#9AA3AD"

HISTORY_MAX = 500

# Passwords go to the OS credential store (Windows Credential Manager,
# macOS Keychain, Secret Service on Linux) - never to the profiles file.
try:
    import keyring
    _backend = type(keyring.get_keyring()).__module__
    KEYRING_OK = not any(x in _backend for x in ("fail", "null"))
except Exception:                       # not installed or no usable backend
    keyring = None
    KEYRING_OK = False

APP_NAME = "OracleQueryTool"   # settings folder + keyring service: never change

APP_TITLE = "PyOraDesk"
APP_AUTHOR = "Ivan Perez"
APP_URL = "https://github.com/igpf/pyOraDesk"
APP_LICENSE = "MIT License"

# Version and build date are stamped in at build time: packaging/pyOraDesk.spec
# generates a _build_info module from the PYORADESK_VERSION environment variable
# (set by packaging/build.ps1 -Version and by the release workflow from the git
# tag). Running from source there is no stamp, so the app reports "dev".
try:
    from _build_info import VERSION as APP_VERSION, BUILD_DATE
except ImportError:
    APP_VERSION, BUILD_DATE = "dev", None

# App icon: next to the exe's runtime files when frozen (PyInstaller puts data
# in sys._MEIPASS), in packaging/ when running from source.
ICON_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent / "packaging"))

PAGE_SIZE = 500                 # rows per page in data grids
WORKSHEET_MAX_ROWS = 1000       # cap for ad-hoc worksheet queries
THICK_MODE_LIB_DIR = None       # e.g. r"C:\oracle\instantclient_21_13"

oracledb.defaults.fetch_lobs = False   # CLOB -> str, BLOB -> bytes

CATEGORIES = [
    ("Tables", "TABLE"), ("Views", "VIEW"), ("Packages", "PACKAGE"),
    ("Procedures", "PROCEDURE"), ("Functions", "FUNCTION"),
    ("Sequences", "SEQUENCE"), ("Triggers", "TRIGGER"),
]
ICONS = {"TABLE": "▦", "VIEW": "◧", "PACKAGE": "▣", "PROCEDURE": "⚙",
         "FUNCTION": "ƒ", "SEQUENCE": "#", "TRIGGER": "⚡"}
EXPANDABLE = {"TABLE", "VIEW", "PACKAGE", "PROCEDURE", "FUNCTION"}
CODE_TYPES = {"PACKAGE", "PROCEDURE", "FUNCTION", "TRIGGER"}
DDL_TYPES = {"TABLE", "VIEW", "SEQUENCE", "TRIGGER", "PACKAGE", "PROCEDURE", "FUNCTION"}
SORTABLE_PREFIXES = ("VARCHAR2", "NVARCHAR2", "CHAR", "NCHAR", "NUMBER", "FLOAT",
                     "BINARY_FLOAT", "BINARY_DOUBLE", "DATE", "TIMESTAMP",
                     "INTERVAL", "RAW", "ROWID", "UROWID")
UNSELECTABLE = {"LONG", "LONG RAW"}    # can't be used inside the paging subquery


# ============================================================== helpers
def qi(name):
    """Quote an Oracle identifier."""
    return '"' + name.replace('"', '""') + '"'


def ident(name):
    """Readable identifier: bare if it doesn't need quoting."""
    return name if re.fullmatch(r"[A-Z][A-Z0-9_$#]*", name) else qi(name)


def fmt(v, maxlen=300):
    if v is None:
        return "(null)"
    if isinstance(v, (bytes, bytearray)):
        return v.hex().upper() if len(v) <= 32 else f"<{len(v)} bytes>"
    s = str(v).replace("\r\n", " ⏎ ").replace("\n", " ⏎ ")
    return s if len(s) <= maxlen else s[:maxlen] + "…"


def q(conn, sql, **binds):
    with conn.cursor() as cur:
        cur.execute(sql, binds)
        return cur.fetchall()


def show_error(ex):
    messagebox.showerror("Oracle error", str(ex))


def fmt_type(dt, length, prec, scale, char_len):
    if dt in ("VARCHAR2", "NVARCHAR2", "CHAR", "NCHAR"):
        return f"{dt}({char_len or length})"
    if dt == "NUMBER":
        if prec is None:
            return "NUMBER"
        return f"NUMBER({prec},{scale})" if scale else f"NUMBER({prec})"
    if dt == "RAW":
        return f"RAW({length})"
    return dt


def arg_text(pos, name, in_out, dtype, tname):
    if name is None and dtype is None:      # marker row for a no-arg routine
        return None
    typ = dtype + (f" ({tname})" if tname else "") if dtype else (tname or "?")
    if pos == 0:
        return f"↩ RETURN {typ}"
    return f"{name} {in_out} {typ}"


# ===================================================== Saved profiles
def config_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(base) / APP_NAME


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


class HistoryStore:
    """Executed statements, newest first, in history.json next to profiles.json.
    Re-running an identical statement moves it to the top instead of duplicating."""

    def __init__(self):
        self.path = config_dir() / "history.json"
        try:
            self.items = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []

    def add(self, sql, conn, ok, info):
        self.items = [h for h in self.items if h.get("sql") != sql]
        self.items.insert(0, {"sql": sql, "ts": datetime.datetime.now().isoformat(timespec="seconds"),
                              "conn": conn, "ok": ok, "info": info})
        del self.items[HISTORY_MAX:]
        self._save()

    def delete(self, entry):
        self.items = [h for h in self.items if h is not entry]
        self._save()

    def clear(self):
        self.items = []
        self._save()

    def _save(self):
        try:
            write_json(self.path, self.items)
        except OSError as ex:
            print("history save failed:", ex)


class SettingsStore:
    """Window/layout settings in settings.json, saved when the app closes."""

    DEFAULTS = {
        "geometry": "1400x850", "zoomed": False,
        "browser_visible": True, "browser_width": 340,
        "history_visible": True, "history_frac": 0.30,   # history = 30% of the editor row
        "editor_frac": 0.42,                             # editor row vs. results grid
        "editor_text": "SELECT sysdate, user FROM dual",
    }

    def __init__(self):
        self.path = config_dir() / "settings.json"
        self.data = dict(self.DEFAULTS)
        try:
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        self.data.pop("worksheet_visible", None)     # the worksheet can no longer be hidden

    def get(self, key):
        return self.data.get(key, self.DEFAULTS.get(key))

    def set(self, key, value):
        self.data[key] = value

    def save(self):
        try:
            write_json(self.path, self.data)
        except OSError as ex:
            print("settings save failed:", ex)


class ProfileStore:
    """Connection profiles in %APPDATA%/OracleQueryTool/profiles.json
    (~/.config/... elsewhere). Passwords live only in the OS keyring,
    keyed by profile name."""

    def __init__(self):
        self.path = config_dir() / "profiles.json"
        self.data = {"last": None, "profiles": {}, "last_schema": {}}
        try:
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as ex:
            messagebox.showwarning("Profiles", f"Could not read {self.path}:\n{ex}")

    def names(self):
        return sorted(self.data["profiles"], key=str.lower)

    def get(self, name):
        return self.data["profiles"].get(name)

    @property
    def last(self):
        return self.data.get("last")

    def set_last(self, name):
        if name in self.data["profiles"] and self.data.get("last") != name:
            self.data["last"] = name
            self._write()

    # last schema browsed, keyed by "USER@dsn" so it works with or without a profile
    def last_schema(self, key):
        return self.data.setdefault("last_schema", {}).get(key)

    def set_last_schema(self, key, schema):
        m = self.data.setdefault("last_schema", {})
        if m.get(key) != schema:
            m[key] = schema
            try:
                self._write()
            except OSError:
                pass

    def save(self, name, profile, password=None):
        """Returns a short note about what happened to the password."""
        self.data["profiles"][name] = profile
        self.data["last"] = name
        self._write()
        if not KEYRING_OK:
            return "password not saved (no OS credential store - pip install keyring)"
        if profile.get("save_password") and password:
            keyring.set_password(APP_NAME, name, password)
            return "password saved to the OS credential store"
        self._delete_password(name)
        return "password not saved"

    def password(self, name):
        if not KEYRING_OK:
            return None
        try:
            return keyring.get_password(APP_NAME, name)
        except Exception:
            return None

    def delete(self, name):
        self.data["profiles"].pop(name, None)
        if self.data.get("last") == name:
            self.data["last"] = None
        self._write()
        self._delete_password(name)

    def _delete_password(self, name):
        if KEYRING_OK:
            try:
                keyring.delete_password(APP_NAME, name)
            except Exception:           # PasswordDeleteError when none stored
                pass

    def _write(self):
        write_json(self.path, self.data)


# ============================================================ DB access
class Db:
    """Two connections: `conn` for worksheet + grids (owns the transaction),
    `meta` for the object browser so it stays responsive during long queries.
    All DB work runs on worker threads; callbacks are marshalled back to Tk
    through a queue polled by the main loop."""

    def __init__(self, root):
        self.root = root
        self.conn = None
        self.meta = None
        self._lock = threading.Lock()
        self._meta_lock = threading.Lock()
        self._q = queue.Queue()
        self._poll()

    @property
    def connected(self):
        return self.conn is not None

    @property
    def busy(self):
        return self._lock.locked() or self._meta_lock.locked()

    def connect(self, user, pwd, dsn):
        conn = oracledb.connect(user=user, password=pwd, dsn=dsn)
        try:
            meta = oracledb.connect(user=user, password=pwd, dsn=dsn)
        except oracledb.Error:
            conn.close()
            raise
        conn.autocommit = False
        self.conn, self.meta = conn, meta

    def close(self):
        for c in (self.conn, self.meta):
            if c:
                try:
                    c.close()
                except oracledb.Error:
                    pass
        self.conn = self.meta = None

    def cancel(self):
        if self.conn and self._lock.locked():
            try:
                self.conn.cancel()
            except oracledb.Error:
                pass

    def run(self, fn, on_ok=None, on_err=None, meta=False):
        conn = self.meta if meta else self.conn
        lock = self._meta_lock if meta else self._lock
        if conn is None:
            return

        def worker():
            try:
                with lock:
                    result = fn(conn)
            except Exception as ex:          # noqa: BLE001 - surface everything
                self._q.put((on_err or show_error, (ex,)))
            else:
                if on_ok:
                    self._q.put((on_ok, (result,)))

        threading.Thread(target=worker, daemon=True).start()

    def _poll(self):
        try:
            while True:
                cb, args = self._q.get_nowait()
                try:
                    cb(*args)
                except Exception as ex:      # keep the poller alive
                    print("callback error:", ex)
        except queue.Empty:
            pass
        self._poll_id = self.root.after(40, self._poll)

    def stop(self):
        if getattr(self, "_poll_id", None):
            self.root.after_cancel(self._poll_id)
            self._poll_id = None


# ================================================== metadata loaders
OBJ_SQL = """
SELECT object_name, status FROM all_objects
 WHERE owner = :o AND object_type = :t
   AND object_name LIKE :f AND object_name NOT LIKE 'BIN$%'
 ORDER BY object_name"""

COLS_SQL = """
SELECT column_name, data_type, data_length, data_precision, data_scale,
       nullable, char_length
  FROM all_tab_columns WHERE owner = :o AND table_name = :n
 ORDER BY column_id"""

IDX_SQL = """
SELECT i.index_name, i.uniqueness, c.column_name
  FROM all_indexes i
  JOIN all_ind_columns c ON c.index_owner = i.owner AND c.index_name = i.index_name
 WHERE i.table_owner = :o AND i.table_name = :n
 ORDER BY i.index_name, c.column_position"""

CONS_SQL = """
SELECT c.constraint_name, c.constraint_type, r.owner, r.table_name, cc.column_name
  FROM all_constraints c
  LEFT JOIN all_cons_columns cc ON cc.owner = c.owner AND cc.constraint_name = c.constraint_name
  LEFT JOIN all_constraints r ON r.owner = c.r_owner AND r.constraint_name = c.r_constraint_name
 WHERE c.owner = :o AND c.table_name = :n
   AND c.constraint_type IN ('P','U','R','C')
   AND NOT (c.constraint_type = 'C' AND c.generated = 'GENERATED NAME')
 ORDER BY DECODE(c.constraint_type,'P',1,'U',2,'R',3,4), c.constraint_name, cc.position"""

PKG_PROCS_SQL = """
SELECT procedure_name, overload FROM all_procedures
 WHERE owner = :o AND object_name = :n AND procedure_name IS NOT NULL
 ORDER BY subprogram_id"""

PKG_ARGS_SQL = """
SELECT object_name, overload, position, argument_name, in_out, data_type, type_name
  FROM all_arguments
 WHERE owner = :o AND package_name = :n AND data_level = 0
 ORDER BY object_name, overload, sequence"""

STANDALONE_ARGS_SQL = """
SELECT position, argument_name, in_out, data_type, type_name
  FROM all_arguments
 WHERE owner = :o AND package_name IS NULL AND object_name = :n AND data_level = 0
 ORDER BY overload, sequence"""


def load_columns(conn, o, n):
    out = []
    for c, dt, ln, pr, sc, nl, cl in q(conn, COLS_SQL, o=o, n=n):
        out.append((f"• {c}   {fmt_type(dt, ln, pr, sc, cl)}" + ("" if nl == "Y" else "  NOT NULL"), None))
    return out


def load_indexes(conn, o, n):
    groups = {}
    for name, uniq, col in q(conn, IDX_SQL, o=o, n=n):
        groups.setdefault((name, uniq), []).append(col)
    return [(f"⌗ {name}{' UNIQUE' if uniq == 'UNIQUE' else ''}  ({', '.join(cols)})", None)
            for (name, uniq), cols in groups.items()]


def load_constraints(conn, o, n):
    groups = {}
    for name, ctype, rown, rtab, col in q(conn, CONS_SQL, o=o, n=n):
        cols = groups.setdefault((name, ctype, rown, rtab), [])
        if col:
            cols.append(col)
    icons = {"P": "◆ PK", "U": "◇ UQ", "R": "→ FK", "C": "✓ CHECK"}
    out = []
    for (name, ctype, rown, rtab), cols in groups.items():
        text = f"{icons[ctype]} {name}" + (f"  ({', '.join(cols)})" if cols else "")
        if ctype == "R" and rtab:
            text += f"  → {rown}.{rtab}"
        out.append((text, None))
    return out


def load_package(conn, o, n):
    procs = q(conn, PKG_PROCS_SQL, o=o, n=n)
    args = {}
    for obj, ovl, pos, an, io, dt, tn in q(conn, PKG_ARGS_SQL, o=o, n=n):
        args.setdefault((obj, ovl), []).append((pos, an, io, dt, tn))
    items = []
    for pname, ovl in procs:
        a = args.get((pname, ovl), [])
        is_func = any(x[0] == 0 for x in a)
        children = [(t, None) for t in (arg_text(*x) for x in a) if t]
        label = f"{'ƒ' if is_func else '⚙'} {pname}" + (f"  [overload {ovl}]" if ovl else "")
        items.append((label, {"kind": "subprogram", "owner": o, "package": n, "name": pname},
                      False, children))
    return items


def load_standalone_args(conn, o, n):
    return [(t, None) for t in (arg_text(*r) for r in q(conn, STANDALONE_ARGS_SQL, o=o, n=n)) if t]


def load_source(conn, o, n, t):
    types = ["PACKAGE", "PACKAGE BODY"] if t == "PACKAGE" else [t]
    parts = []
    for typ in types:
        rows = q(conn, "SELECT text FROM all_source WHERE owner = :o AND name = :n "
                       "AND type = :t ORDER BY line", o=o, n=n, t=typ)
        if not rows:
            parts.append(f"-- {typ} not found or not visible to this user\n")
            continue
        parts.append("CREATE OR REPLACE " + "".join(r[0] for r in rows).rstrip() + "\n/\n")
    return "\n".join(parts)


def load_ddl(conn, o, n, t):
    with conn.cursor() as cur:
        cur.execute("SELECT DBMS_METADATA.GET_DDL(:t, :n, :o) FROM dual",
                    t=t.replace(" ", "_"), n=n, o=o)
        return cur.fetchone()[0]


# ========================================================= Result grid
class ResultGrid(ttk.Frame):
    """tksheet-based grid: grid lines, alternating rows, row numbers,
    cell/range selection with Ctrl+C. Keeps raw values in self.rows
    (display uses formatted strings) so export/record view stay exact."""

    def __init__(self, master, on_heading_click=None):
        super().__init__(master)
        self.on_heading_click = on_heading_click
        self.columns, self.rows = [], []
        self._press = None
        self.sheet = tksheet.Sheet(
            self, data=[], headers=[], show_row_index=True,
            default_row_height=GRID_ROW_HEIGHT,
            alternate_color=GRID_ALT_ROW_BG,
            show_vertical_grid=True, show_horizontal_grid=True,
            table_grid_fg=GRID_LINES, header_grid_fg=GRID_HEADER_LINES,
            header_bg=GRID_HEADER_BG, header_fg=GRID_HEADER_FG,
            index_bg=GRID_INDEX_BG, index_fg=GRID_INDEX_FG,
            table_selected_cells_bg=GRID_SELECTED_BG,
            table_selected_rows_bg=GRID_SELECTED_BG,
            font=GRID_FONT, header_font=GRID_HEADER_FONT, index_font=GRID_FONT,
        )
        self.sheet.enable_bindings(
            "single_select", "drag_select", "ctrl_select", "row_select", "column_select",
            "column_width_resize", "double_click_column_resize", "row_height_resize",
            "arrowkeys", "copy", "select_all", "right_click_popup_menu", "rc_select")
        self.sheet.popup_menu_add_command("Copy rows with headers", self.copy_rows)
        self.sheet.popup_menu_add_command("Show record", self._record_from_selection)
        self.sheet.pack(fill="both", expand=True)

        # header click -> sort (ignored if the press was a column-resize drag)
        self.sheet.CH.bind("<ButtonPress-1>", self._hdr_press, add="+")
        self.sheet.CH.bind("<ButtonRelease-1>", self._hdr_release, add="+")
        self.sheet.MT.bind("<Double-Button-1>", self._on_double, add="+")

    # ---- data
    def set_columns(self, names):
        self.columns, self.rows = list(names), []
        self.sheet.dehighlight_all(redraw=False)
        self.sheet.set_sheet_data([], reset_col_positions=True, redraw=False)
        self.sheet.headers(self.columns, reset_col_positions=True, redraw=True)

    def set_heading_labels(self, labels):
        self.sheet.headers(list(labels), redraw=True)

    def clear_rows(self):
        self.rows = []
        self.sheet.dehighlight_all(redraw=False)
        self.sheet.set_sheet_data([], reset_col_positions=False, redraw=True)

    def append_rows(self, rows):
        if not rows:
            return
        start = len(self.rows)
        self.rows.extend(rows)
        display = [[fmt(v) for v in r] for r in rows]
        if start == 0:
            self.sheet.set_sheet_data(display, reset_col_positions=True, redraw=False)
            self.sheet.headers(self.sheet.headers() or self.columns, redraw=False)
            self._size_and_align(rows)
        else:
            self.sheet.insert_rows(display, idx=None, undo=False, create_selections=False,
                                   add_column_widths=False, redraw=False)
        nulls = [(start + i, j) for i, r in enumerate(rows) for j, v in enumerate(r) if v is None]
        if nulls:
            self.sheet.highlight_cells(cells=nulls, fg=GRID_NULL_FG, redraw=False)
        self.sheet.redraw()

    def _size_and_align(self, rows):
        sample = rows[:50]
        widths, numeric = [], []
        for j, name in enumerate(self.columns):
            vals = [r[j] for r in sample]
            longest = max([len(fmt(v)) for v in vals] + [len(name) + 2])
            widths.append(max(70, min(400, longest * 8 + 16)))
            present = [v for v in vals if v is not None]
            if present and all(isinstance(v, (int, float, decimal.Decimal)) and not isinstance(v, bool)
                               for v in present):
                numeric.append(j)
        self.sheet.set_column_widths(widths)
        if numeric:
            self.sheet.align_columns(numeric, align="e", redraw=False)

    # ---- header sort
    def _hdr_press(self, e):
        cursor = str(self.sheet.CH.cget("cursor"))
        self._press = None if "double_arrow" in cursor or "sb_" in cursor else e.x

    def _hdr_release(self, e):
        if self._press is None or abs(e.x - self._press) > 3 or not self.on_heading_click:
            return
        col = self.sheet.identify_column(e, allow_end=False)
        if col is not None and 0 <= col < len(self.columns):
            self.on_heading_click(col, bool(e.state & 0x0001))

    # ---- copy / record
    def _selected_row_indexes(self):
        cells = self.sheet.get_selected_cells(get_rows=True, get_columns=True)
        return sorted({r for r, _ in cells if r < len(self.rows)})

    def copy_rows(self):
        idx = self._selected_row_indexes()
        if not idx:
            return
        lines = ["\t".join(self.columns)]
        lines += ["\t".join("" if v is None else str(v) for v in self.rows[i]) for i in idx]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))

    def _on_double(self, e):
        r = self.sheet.identify_row(e, allow_end=False)
        if r is not None and r < len(self.rows):
            self._show_record(r)

    def _record_from_selection(self):
        idx = self._selected_row_indexes()
        if idx:
            self._show_record(idx[0])

    def _show_record(self, r):
        row = self.rows[r]
        top = tk.Toplevel(self)
        top.title(f"Record {r + 1}")
        top.geometry("650x500")
        sh = tksheet.Sheet(top, data=[[c, fmt(v, 4000)] for c, v in zip(self.columns, row)],
                           headers=["Column", "Value"], show_row_index=False,
                           default_row_height=GRID_ROW_HEIGHT, alternate_color=GRID_ALT_ROW_BG,
                           table_grid_fg=GRID_LINES, header_bg=GRID_HEADER_BG,
                           header_fg=GRID_HEADER_FG, font=GRID_FONT, header_font=GRID_HEADER_FONT)
        sh.enable_bindings("single_select", "drag_select", "column_width_resize", "copy",
                           "arrowkeys", "select_all")
        sh.set_column_widths([200, 420])
        nulls = [(i, 1) for i, v in enumerate(row) if v is None]
        if nulls:
            sh.highlight_cells(cells=nulls, fg=GRID_NULL_FG)
        sh.pack(fill="both", expand=True)

    def export_csv(self):
        if not self.rows:
            return None
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return None
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(self.columns)
            for r in self.rows:
                w.writerow([v.hex() if isinstance(v, (bytes, bytearray)) else v for v in r])
        return path


# ========================================================= Table grid
class TableGrid(ttk.Frame):
    OPS = ["contains", "starts with", "ends with", "=", "<>", ">", ">=", "<", "<=",
           "in (a,b,c)", "like", "is null", "is not null"]

    def __init__(self, master, app, owner, name, kind):
        super().__init__(master, padding=4)
        self.app, self.owner, self.name, self.kind = app, owner, name, kind
        self.cols, self.types, self.skipped = [], {}, []
        self.sort = []            # [(col, desc_bool), ...]
        self.busy = False

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="Filter").pack(side="left")
        self.f_col = ttk.Combobox(bar, state="readonly", width=26)
        self.f_col.pack(side="left", padx=(4, 2))
        self.f_op = ttk.Combobox(bar, state="readonly", values=self.OPS, width=11)
        self.f_op.set("contains")
        self.f_op.pack(side="left", padx=2)
        self.f_val = ttk.Entry(bar, width=26)
        self.f_val.pack(side="left", padx=2)
        self.f_ci = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Ignore case", variable=self.f_ci).pack(side="left", padx=4)
        ttk.Button(bar, text="Apply", command=self.reload).pack(side="left", padx=2)
        ttk.Button(bar, text="Clear", command=self.clear_filter).pack(side="left")

        bar2 = ttk.Frame(self)
        bar2.pack(fill="x", pady=4)
        ttk.Label(bar2, text="WHERE").pack(side="left")
        self.adv = ttk.Entry(bar2, font=("Consolas", 10))
        self.adv.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(bar2, text="⟳ Refresh", command=self.reload).pack(side="left", padx=2)
        ttk.Button(bar2, text="Count", command=self.count).pack(side="left", padx=2)
        self.more_btn = ttk.Button(bar2, text="Load more", command=self.load_more, state="disabled")
        self.more_btn.pack(side="left", padx=2)
        ttk.Button(bar2, text="Export CSV", command=self.export).pack(side="left", padx=2)

        for w in (self.f_val, self.adv):
            w.bind("<Return>", lambda e: self.reload())

        self.grid_view = ResultGrid(self, on_heading_click=self._sort_click)
        self.grid_view.pack(fill="both", expand=True)
        self.info = tk.StringVar(value="Loading columns…")
        ttk.Label(self, textvariable=self.info, anchor="w").pack(fill="x", pady=(4, 0))

        app.db.run(lambda c: q(c, "SELECT column_name, data_type FROM all_tab_columns "
                                  "WHERE owner = :o AND table_name = :n ORDER BY column_id",
                               o=owner, n=name),
                   self._got_columns, self._fail, meta=True)

    # ---- metadata
    def _got_columns(self, rows):
        if not self.winfo_exists():
            return
        self.types = dict(rows)
        self.cols = [c for c, t in rows if t not in UNSELECTABLE]
        self.skipped = [c for c, t in rows if t in UNSELECTABLE]
        self.f_col["values"] = self.cols
        if self.cols:
            self.f_col.set(self.cols[0])
        self.grid_view.set_columns(self.cols)
        self.reload()

    # ---- SQL building
    def _conv(self, col, val):
        t = self.types.get(col, "")
        if t.startswith(("DATE", "TIMESTAMP")):
            try:
                return datetime.datetime.fromisoformat(val)
            except ValueError:
                raise ValueError(f"{col} is {t}: enter e.g. 2026-12-15 or 2026-12-15 13:45") from None
        if t.startswith(("NUMBER", "FLOAT", "BINARY_")):
            try:
                return decimal.Decimal(val)
            except decimal.InvalidOperation:
                raise ValueError(f"{col} is {t}: '{val}' is not a number") from None
        return val

    def _where(self):
        parts, binds = [], {}
        col, op, val = self.f_col.get(), self.f_op.get(), self.f_val.get()
        if col and op:
            c = qi(col)
            t = self.types.get(col, "")
            if op in ("is null", "is not null"):
                parts.append(f"{c} {op.upper()}")
            elif val != "":
                if op in ("contains", "starts with", "ends with", "like"):
                    binds["f0"] = {"contains": f"%{val}%", "starts with": f"{val}%",
                                   "ends with": f"%{val}", "like": val}[op]
                    parts.append(f"UPPER({c}) LIKE UPPER(:f0)" if self.f_ci.get() else f"{c} LIKE :f0")
                elif op.startswith("in"):
                    items = [v.strip() for v in val.split(",") if v.strip()]
                    names = []
                    for i, v in enumerate(items):
                        binds[f"f{i}"] = self._conv(col, v)
                        names.append(f":f{i}")
                    parts.append(f"{c} IN ({', '.join(names)})")
                elif op == "=" and t.startswith(("DATE", "TIMESTAMP")) and len(val.strip()) == 10:
                    # whole-day match so time-of-day doesn't hide rows
                    binds["f0"] = self._conv(col, val.strip())
                    parts.append(f"{c} >= :f0 AND {c} < :f0 + 1")
                elif op == "=" and self.f_ci.get() and not t.startswith(
                        ("NUMBER", "FLOAT", "BINARY_", "DATE", "TIMESTAMP")):
                    binds["f0"] = val
                    parts.append(f"UPPER({c}) = UPPER(:f0)")
                else:
                    binds["f0"] = self._conv(col, val)
                    parts.append(f"{c} {op} :f0")
        adv = self.adv.get().strip()
        if adv:
            parts.append(f"({adv})")
        return " AND ".join(parts), binds

    def _source(self):
        return f"{qi(self.owner)}.{qi(self.name)}"

    def _build(self, lo):
        cols = ", ".join(qi(c) for c in self.cols)
        where, binds = self._where()
        sql = f"SELECT {cols} FROM {self._source()}" + (f" WHERE {where}" if where else "")
        if self.sort:
            order = [f"{qi(c)} {'DESC' if d else 'ASC'}" for c, d in self.sort]
            if self.kind == "TABLE":
                order.append("ROWID")      # tie-breaker so paging is stable
            sql += " ORDER BY " + ", ".join(order)
        # ROWNUM paging works on every Oracle version (no 12c OFFSET needed)
        paged = (f"SELECT {cols} FROM (SELECT q__.*, ROWNUM rn__ FROM ({sql}) q__ "
                 f"WHERE ROWNUM <= :hi__) WHERE rn__ > :lo__")
        binds.update(hi__=lo + PAGE_SIZE + 1, lo__=lo)
        return paged, binds

    # ---- actions
    def reload(self):
        self._fetch(0)

    def load_more(self):
        self._fetch(len(self.grid_view.rows))

    def clear_filter(self):
        self.f_val.delete(0, "end")
        self.adv.delete(0, "end")
        self.f_op.set("contains")
        self.reload()

    def _fetch(self, lo):
        if self.busy or not self.cols:
            return
        try:
            sql, binds = self._build(lo)
        except ValueError as ex:
            messagebox.showwarning("Filter", str(ex))
            return
        self.busy = True
        self.info.set("Loading…")
        self.more_btn.configure(state="disabled")
        start = time.perf_counter()

        def fn(conn):
            with conn.cursor() as cur:
                cur.arraysize = PAGE_SIZE + 1
                cur.execute(sql, binds)
                return cur.fetchall()

        def ok(rows):
            self.busy = False
            if not self.winfo_exists():
                return
            more = len(rows) > PAGE_SIZE
            rows = rows[:PAGE_SIZE]
            if lo == 0:
                self.grid_view.clear_rows()
            self.grid_view.append_rows(rows)
            self.more_btn.configure(state="normal" if more else "disabled")
            n = len(self.grid_view.rows)
            msg = f"{n} row(s) loaded{' — more available' if more else ''}  ({time.perf_counter() - start:.2f}s)"
            if self.sort:
                msg += "   sorted by " + ", ".join(f"{c} {'DESC' if d else 'ASC'}" for c, d in self.sort)
            if self.skipped:
                msg += f"   [LONG columns hidden: {', '.join(self.skipped)}]"
            self.info.set(msg)

        self.app.db.run(fn, ok, self._fail)

    def _fail(self, ex):
        self.busy = False
        if self.winfo_exists():
            self.info.set("Error")
            show_error(ex)

    def count(self):
        try:
            where, binds = self._where()
        except ValueError as ex:
            messagebox.showwarning("Filter", str(ex))
            return
        sql = f"SELECT COUNT(*) FROM {self._source()}" + (f" WHERE {where}" if where else "")
        self.info.set("Counting…")
        self.app.db.run(lambda c: q(c, sql, **binds)[0][0],
                        lambda n: self.winfo_exists() and self.info.set(
                            f"{n:,} row(s) match  ({len(self.grid_view.rows)} loaded)"),
                        self._fail)

    def export(self):
        path = self.grid_view.export_csv()
        if path:
            self.info.set(f"Exported {len(self.grid_view.rows)} loaded row(s) to {path}")

    # ---- sorting (server-side)
    def _sort_click(self, idx, shift):
        col = self.cols[idx]
        if not self.types.get(col, "").startswith(SORTABLE_PREFIXES):
            self.info.set(f"Can't sort on {col} ({self.types.get(col)})")
            return
        pos = next((i for i, (c, _) in enumerate(self.sort) if c == col), None)
        if shift:
            if pos is None:
                self.sort.append((col, False))
            elif not self.sort[pos][1]:
                self.sort[pos] = (col, True)
            else:
                self.sort.pop(pos)
        else:
            if self.sort == [(col, False)]:
                self.sort = [(col, True)]
            elif self.sort == [(col, True)]:
                self.sort = []
            else:
                self.sort = [(col, False)]
        labels = []
        for c in self.cols:
            p = next((i for i, (s, _) in enumerate(self.sort) if s == c), None)
            if p is None:
                labels.append(c)
            else:
                arrow = "▼" if self.sort[p][1] else "▲"
                labels.append(f"{c} {arrow}{p + 1 if len(self.sort) > 1 else ''}")
        self.grid_view.set_heading_labels(labels)
        self.reload()


# ======================================================= Source viewer
class SourceViewer(ttk.Frame):
    def __init__(self, master, app, loader, jump_to=None):
        super().__init__(master, padding=4)
        self.app = app
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 4))
        ttk.Label(bar, text="Find").pack(side="left")
        self.find_var = tk.StringVar()
        fe = ttk.Entry(bar, textvariable=self.find_var, width=30)
        fe.pack(side="left", padx=4)
        fe.bind("<Return>", lambda e: self.find_next())
        ttk.Button(bar, text="Next", command=self.find_next).pack(side="left")

        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True)
        self.text = tk.Text(frame, wrap="none", font=("Consolas", 10))
        ysb = ttk.Scrollbar(frame, command=self.text.yview)
        xsb = ttk.Scrollbar(frame, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.text.tag_configure("hit", background="#fff2a8")
        self.text.insert("1.0", "Loading…")
        self.text.configure(state="disabled")
        self.text.bind("<Control-f>", lambda e: (fe.focus_set(), "break")[1])
        self._pending_jump = jump_to
        app.db.run(loader, self._show, self._fail, meta=True)

    def _set(self, s):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", s)
        self.text.configure(state="disabled")

    def _show(self, src):
        if not self.winfo_exists():
            return
        self._set(src or "-- (empty)")
        if self._pending_jump:
            self.jump(self._pending_jump)

    def _fail(self, ex):
        if self.winfo_exists():
            self._set(f"-- Error\n-- {ex}")

    def _highlight(self, idx):
        self.text.tag_remove("hit", "1.0", "end")
        self.text.tag_add("hit", f"{idx} linestart", f"{idx} lineend")
        self.text.see(idx)
        self.text.mark_set("insert", idx)

    def jump(self, name):
        """Scroll to a subprogram, preferring its implementation in the body."""
        if not re.fullmatch(r"\w+", name or ""):
            return
        start = self.text.search("PACKAGE BODY", "1.0", nocase=True) or "1.0"
        idx = self.text.search(rf"\m(PROCEDURE|FUNCTION)\s+{name}\M", start,
                               regexp=True, nocase=True)
        if idx:
            self._highlight(idx)

    def find_next(self):
        term = self.find_var.get()
        if not term:
            return
        idx = self.text.search(term, "insert + 1c", nocase=True) or \
            self.text.search(term, "1.0", nocase=True)
        if idx:
            self._highlight(idx)


# ===================================================== Object browser
class ObjectBrowser(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(0, 0, 4, 0))
        self.app = app
        self.nodes = {}
        self.loading = set()
        self.all_schemas = []
        self.current_schema = ""

        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 4))
        ttk.Label(top, text="Schema").grid(row=0, column=0, sticky="w")
        self.schema_var = tk.StringVar()
        # editable: type to narrow the list, Enter/Down to pick
        self.schema_cb = ttk.Combobox(top, textvariable=self.schema_var)
        self.schema_cb.grid(row=0, column=1, sticky="we", padx=4)
        self.schema_cb.bind("<<ComboboxSelected>>", lambda e: self._commit_schema())
        self.schema_cb.bind("<KeyRelease>", self._filter_schemas)
        self.schema_cb.bind("<Return>", lambda e: self._commit_schema())
        self.schema_cb.bind("<Escape>", lambda e: self._revert_schema())
        self.schema_cb.bind("<FocusOut>", lambda e: self._revert_schema(only_if_invalid=True))
        ttk.Label(top, text="Search").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.filter_var = tk.StringVar()
        fe = ttk.Entry(top, textvariable=self.filter_var)
        fe.grid(row=1, column=1, sticky="we", padx=4, pady=(4, 0))
        fe.bind("<Return>", lambda e: self.populate())
        fe.bind("<Escape>", lambda e: (self.filter_var.set(""), self.populate()))
        ttk.Button(top, text="⟳", width=3, command=self.populate).grid(row=0, column=2, rowspan=2)
        ttk.Button(top, text="◀", width=3, command=lambda: self.app.toggle_browser(False))\
            .grid(row=0, column=3, rowspan=2, padx=(2, 0))
        self.hint_var = tk.StringVar()
        ttk.Label(top, textvariable=self.hint_var, foreground="gray")\
            .grid(row=2, column=0, columnspan=3, sticky="w")
        top.columnconfigure(1, weight=1)

        tf = ttk.Frame(self)
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, show="tree", selectmode="browse")
        ysb = ttk.Scrollbar(tf, command=self.tree.yview)
        xsb = ttk.Scrollbar(tf, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.tree.column("#0", width=320, minwidth=200, stretch=True)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")
        tf.rowconfigure(0, weight=1)
        tf.columnconfigure(0, weight=1)

        self.tree.bind("<<TreeviewOpen>>", self._on_open)
        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<Return>", lambda e: self.tree.focus() and self._activate(self.tree.focus()))
        self.tree.bind("<Button-3>", self._on_right_click)
        self.menu = tk.Menu(self, tearoff=0)

    # ---- population
    def clear(self):
        self.tree.delete(*self.tree.get_children())
        self.nodes.clear()
        self.loading.clear()

    def load_schemas(self, preferred=None):
        me = self.app.db.conn.username.upper()

        def ok(users):
            users = [u[0] for u in users]
            if me not in users:
                users.insert(0, me)
            self.all_schemas = users
            self.schema_cb["values"] = users
            pick = preferred if preferred in users else me
            self._set_schema(pick)
            if preferred and preferred not in users:
                self.app.set_status(f"Last schema {preferred} not visible — opened {me}")

        self.app.db.run(lambda c: q(c, "SELECT username FROM all_users ORDER BY username"),
                        ok, meta=True)

    def reset(self):
        self.clear()
        self.all_schemas, self.current_schema = [], ""
        self.schema_cb["values"] = []
        self.schema_var.set("")
        self.hint_var.set("")

    # ---- schema search
    def _filter_schemas(self, e):
        if e.keysym in ("Return", "Escape", "Up", "Down", "Tab", "Left", "Right",
                        "Shift_L", "Shift_R", "Control_L", "Control_R"):
            return
        text = self.schema_var.get().strip().upper()
        matches = [s for s in self.all_schemas if text in s] if text else self.all_schemas
        self.schema_cb["values"] = matches
        if text:
            self.hint_var.set(f"{len(matches)} schema(s) match — Enter or ↓ to pick")
        else:
            self.hint_var.set("")

    def _commit_schema(self):
        text = self.schema_var.get().strip().upper()
        if text in self.all_schemas:
            self._set_schema(text)
            return "break"
        matches = [s for s in self.all_schemas if text in s]
        if len(matches) == 1:
            self._set_schema(matches[0])
        elif matches:
            self.schema_cb["values"] = matches
            self.schema_cb.event_generate("<Down>")     # open the dropdown
        else:
            self.hint_var.set(f"No schema matches '{text}'")
        return "break"

    def _revert_schema(self, only_if_invalid=False):
        if only_if_invalid and self.schema_var.get().strip().upper() in self.all_schemas:
            return
        self.schema_var.set(self.current_schema)
        self.schema_cb["values"] = self.all_schemas
        self.hint_var.set("")

    def _set_schema(self, name):
        self.schema_var.set(name)
        self.schema_cb["values"] = self.all_schemas
        self.schema_cb.selection_clear()
        self.hint_var.set("")
        changed = name != self.current_schema
        self.current_schema = name
        self.app.remember_schema(name)
        if changed or not self.tree.get_children():
            self.populate()

    def populate(self):
        self.clear()
        owner = self.current_schema
        if not self.app.db.connected or not owner:
            return
        search = self.filter_var.get().strip()
        self._search_done = self._search_hits = 0
        self.hint_var.set(f"Searching {owner} for '{search}'…" if search else "")
        for label, t in CATEGORIES:
            iid = self._insert("", label, {"kind": "category", "owner": owner, "type": t,
                                           "label": label}, True)
            if search:                      # search mode: load every category now
                self.tree.item(iid, open=True)
                self._load_children(iid)

    def _insert(self, parent, text, info, lazy=False, children=()):
        iid = self.tree.insert(parent, "end", text=text, open=False)
        if info is not None:
            self.nodes[iid] = info
        if lazy:
            self.tree.insert(iid, "end", text="Loading…", tags=("dummy",))
        for ch in children:
            self._insert(iid, *ch)
        return iid

    def _fill(self, iid, items, empty=None):
        if not self.tree.exists(iid):
            return
        for ch in self.tree.get_children(iid):
            self._forget(ch)
        if not items and empty:
            self._insert(iid, empty, None)
        for it in items:
            self._insert(iid, *it)

    def _forget(self, iid):
        for ch in self.tree.get_children(iid):
            self._forget(ch)
        self.nodes.pop(iid, None)
        self.tree.delete(iid)

    def _is_unloaded(self, iid):
        kids = self.tree.get_children(iid)
        return len(kids) == 1 and "dummy" in self.tree.item(kids[0], "tags")

    def _on_open(self, _e):
        iid = self.tree.focus()
        if iid and self._is_unloaded(iid):
            self._load_children(iid)

    def _load(self, iid, fn, ok, empty="(none)"):
        if iid in self.loading:
            return
        self.loading.add(iid)

        def done(items):
            self.loading.discard(iid)
            if self.tree.exists(iid):
                ok(items) if ok else self._fill(iid, items, empty)

        def fail(ex):
            self.loading.discard(iid)
            self._fill(iid, [(f"⚠ {str(ex).splitlines()[0]}", None)])

        self.app.db.run(fn, done, fail, meta=True)

    def _load_children(self, iid):
        info = self.nodes.get(iid)
        if not info:
            return
        kind, o = info["kind"], info["owner"]
        if kind == "category":
            t = info["type"]
            pat = f"%{self.filter_var.get().strip().upper()}%"

            def ok(rows):
                items = [(f"{ICONS[t]} {name}" + ("  (INVALID)" if status != "VALID" else ""),
                          {"kind": "object", "owner": o, "type": t, "name": name},
                          t in EXPANDABLE) for name, status in rows]
                self._fill(iid, items, "(none)")
                self.tree.item(iid, text=f"{info['label']} ({len(rows)})")
                if self.filter_var.get().strip():
                    if not rows:
                        self.tree.item(iid, open=False)
                    self._search_done += 1
                    self._search_hits += len(rows)
                    if self._search_done == len(CATEGORIES):
                        self.hint_var.set(f"{self._search_hits} match(es) for "
                                          f"'{self.filter_var.get().strip()}' in {o}  (Esc clears)")

            self._load(iid, lambda c: q(c, OBJ_SQL, o=o, t=t, f=pat), ok)

        elif kind == "object":
            t, n = info["type"], info["name"]
            if t in ("TABLE", "VIEW"):
                folders = [("Columns", "columns")]
                if t == "TABLE":
                    folders += [("Indexes", "indexes"), ("Constraints", "constraints")]
                self._fill(iid, [(label, {"kind": "folder", "what": w, "owner": o, "name": n}, True)
                                 for label, w in folders])
            elif t == "PACKAGE":
                self._load(iid, lambda c: load_package(c, o, n), None, "(no visible subprograms)")
            elif t in ("PROCEDURE", "FUNCTION"):
                self._load(iid, lambda c: load_standalone_args(c, o, n), None, "(no arguments)")

        elif kind == "folder":
            n = info["name"]
            loader = {"columns": load_columns, "indexes": load_indexes,
                      "constraints": load_constraints}[info["what"]]
            self._load(iid, lambda c: loader(c, o, n), None)

    def refresh_node(self, iid):
        info = self.nodes.get(iid)
        if not info:
            return
        if info["kind"] == "category":
            self.tree.item(iid, text=info["label"])
        for ch in self.tree.get_children(iid):
            self._forget(ch)
        self.tree.insert(iid, "end", text="Loading…", tags=("dummy",))
        if self.tree.item(iid, "open"):
            self._load_children(iid)

    # ---- activation
    def _on_double(self, e):
        iid = self.tree.identify_row(e.y)
        if iid and self._activate(iid):
            return "break"      # don't also toggle expand
        return None

    def _activate(self, iid):
        info = self.nodes.get(iid)
        if not info:
            return False
        if info["kind"] == "object":
            o, n, t = info["owner"], info["name"], info["type"]
            if t in ("TABLE", "VIEW"):
                self.app.open_table(o, n, t)
                return True
            if t in CODE_TYPES:
                self.app.open_source(o, n, t)
                return True
        if info["kind"] == "subprogram":
            self.app.open_source(info["owner"], info["package"], "PACKAGE", jump_to=info["name"])
            return True
        return False

    def _on_right_click(self, e):
        iid = self.tree.identify_row(e.y)
        info = self.nodes.get(iid)
        if not info:
            return
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        m = self.menu
        m.delete(0, "end")
        if info["kind"] == "object":
            o, n, t = info["owner"], info["name"], info["type"]
            if t in ("TABLE", "VIEW"):
                m.add_command(label="Open data", command=lambda: self.app.open_table(o, n, t))
                m.add_command(label="SELECT * into worksheet",
                              command=lambda: self.app.worksheet.insert_text(
                                  f"SELECT * FROM {ident(o)}.{ident(n)}"))
            if t in CODE_TYPES:
                m.add_command(label="View source", command=lambda: self.app.open_source(o, n, t))
            if t in DDL_TYPES:
                m.add_command(label="Show DDL", command=lambda: self.app.open_ddl(o, n, t))
            m.add_command(label="Copy name", command=lambda: self._copy(f"{ident(o)}.{ident(n)}"))
            m.add_separator()
        if info["kind"] in ("category", "object", "folder"):
            m.add_command(label="Refresh", command=lambda: self.refresh_node(iid))
        if m.index("end") is not None:
            m.tk_popup(e.x_root, e.y_root)

    def _copy(self, s):
        self.clipboard_clear()
        self.clipboard_append(s)


# ======================================================= SQL worksheet
class HistoryPanel(ttk.LabelFrame):
    """Searchable list of executed statements with a full-text preview."""

    def __init__(self, master, worksheet):
        super().__init__(master, text="History", padding=4)
        self.ws = worksheet
        self.store = HistoryStore()
        self.shown = []                 # entries currently in the list, in order

        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 4))
        self.search_var = tk.StringVar()
        se = ttk.Entry(top, textvariable=self.search_var)
        se.pack(side="left", fill="x", expand=True)
        se.bind("<KeyRelease>", lambda e: self.refresh())
        se.bind("<Escape>", lambda e: (self.search_var.set(""), self.refresh()))
        ttk.Button(top, text="Clear all", command=self.clear_all).pack(side="left", padx=(4, 0))
        ttk.Button(top, text="▶", width=3, command=lambda: self.ws.toggle_history(False))\
            .pack(side="left", padx=(2, 0))

        # preview + info are packed from the bottom first so a short panel squeezes the list, not them
        self.info_var = tk.StringVar()
        ttk.Label(self, textvariable=self.info_var, foreground="gray").pack(side="bottom", anchor="w")
        self.preview = tk.Text(self, height=4, wrap="word", font=("Consolas", 9),
                               bg=EDITOR_BG, fg=EDITOR_FG, relief="flat", state="disabled")
        self.preview.pack(side="bottom", fill="x", pady=(4, 0))

        lf = ttk.Frame(self)
        lf.pack(fill="both", expand=True)
        self.list = ttk.Treeview(lf, columns=("when", "sql"), show="headings", selectmode="browse")
        self.list.heading("when", text="When", anchor="w")
        self.list.heading("sql", text="Statement", anchor="w")
        self.list.column("when", width=90, stretch=False)
        self.list.column("sql", width=260)
        self.list.tag_configure("alt", background=GRID_ALT_ROW_BG)
        self.list.tag_configure("failed", foreground="#B42318")
        sb = ttk.Scrollbar(lf, command=self.list.yview)
        self.list.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.list.pack(fill="both", expand=True)


        self.list.bind("<<TreeviewSelect>>", lambda e: self._show_preview())
        self.list.bind("<Double-1>", lambda e: self.load(replace=True))
        self.list.bind("<Return>", lambda e: self.load(replace=True))
        self.list.bind("<Delete>", lambda e: self.delete_selected())
        self.list.bind("<Button-3>", self._menu)
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Load (replace editor)", command=lambda: self.load(replace=True))
        self.menu.add_command(label="Insert at cursor", command=lambda: self.load(replace=False))
        self.menu.add_command(label="Run", command=self.run_selected)
        self.menu.add_command(label="Copy", command=self.copy_selected)
        self.menu.add_separator()
        self.menu.add_command(label="Delete", command=self.delete_selected)
        self.refresh()

    @staticmethod
    def _when(ts):
        try:
            d = datetime.datetime.fromisoformat(ts)
        except (TypeError, ValueError):
            return ""
        return d.strftime("%H:%M:%S") if d.date() == datetime.date.today() else d.strftime("%m/%d %H:%M")

    def refresh(self):
        term = self.search_var.get().strip().lower()
        self.list.delete(*self.list.get_children())
        self.shown = [h for h in self.store.items if term in h.get("sql", "").lower()]
        for i, h in enumerate(self.shown):
            one_line = " ".join(h["sql"].split())
            tags = (["alt"] if i % 2 else []) + ([] if h.get("ok", True) else ["failed"])
            self.list.insert("", "end", iid=str(i), tags=tags,
                             values=(self._when(h.get("ts")), ("" if h.get("ok", True) else "✗ ") + one_line))
        self._show_preview()

    def record(self, sql, ok, info):
        self.store.add(sql, getattr(self.ws.app, "conn_key", ""), ok, info)
        self.refresh()

    def _selected(self):
        sel = self.list.selection()
        return self.shown[int(sel[0])] if sel else None

    def _show_preview(self):
        h = self._selected()
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        if h:
            self.preview.insert("1.0", h["sql"])
            self.info_var.set(f"{h.get('ts', '').replace('T', ' ')}  ·  {h.get('conn', '')}  ·  {h.get('info', '')}")
        else:
            self.info_var.set(f"{len(self.shown)} of {len(self.store.items)} statement(s)")
        self.preview.configure(state="disabled")

    def _menu(self, e):
        iid = self.list.identify_row(e.y)
        if iid:
            self.list.selection_set(iid)
            self.list.focus(iid)
            self.menu.tk_popup(e.x_root, e.y_root)

    def load(self, replace=True):
        h = self._selected()
        if not h:
            return "break"
        t = self.ws.text
        if replace:
            t.delete("1.0", "end")
            t.insert("1.0", h["sql"])
        else:
            t.insert("insert", h["sql"])
        t.focus_set()
        return "break"

    def run_selected(self):
        if self.load(replace=True) and self._selected():
            self.ws.execute()

    def copy_selected(self):
        h = self._selected()
        if h:
            self.clipboard_clear()
            self.clipboard_append(h["sql"])

    def delete_selected(self):
        h = self._selected()
        if h:
            self.store.delete(h)
            self.refresh()

    def clear_all(self):
        if self.store.items and messagebox.askyesno("History", "Delete all saved history?"):
            self.store.clear()
            self.refresh()


class SqlWorksheet(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=4)
        self.app = app
        self.running = False
        self._running_sql = None

        self.history_shown = True
        self.history_frac = 0.30

        paned = ttk.PanedWindow(self, orient="vertical")
        paned.pack(fill="both", expand=True)
        self.vpaned = paned

        # top: editor | history
        top = ttk.PanedWindow(paned, orient="horizontal")
        self.hpaned = top
        ed = ttk.Frame(top)
        tb = ttk.Frame(ed)
        tb.pack(fill="x", pady=(0, 4))
        self.exec_btn = ttk.Button(tb, text="▶ Execute (F5)", command=self.execute)
        self.exec_btn.pack(side="left")
        self.cancel_btn = ttk.Button(tb, text="■ Cancel", command=app.db.cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=4)
        ttk.Separator(tb, orient="vertical").pack(side="left", fill="y", padx=6)
        self.commit_btn = ttk.Button(tb, text="Commit", command=app.commit)
        self.commit_btn.pack(side="left")
        self.rollback_btn = ttk.Button(tb, text="Rollback", command=app.rollback)
        self.rollback_btn.pack(side="left", padx=4)
        ttk.Separator(tb, orient="vertical").pack(side="left", fill="y", padx=6)
        self.export_btn = ttk.Button(tb, text="Export CSV", command=self.export, state="disabled")
        self.export_btn.pack(side="left")

        self.text = tk.Text(ed, height=10, wrap="none", undo=True, font=EDITOR_FONT,
                            bg=EDITOR_BG, fg=EDITOR_FG, insertbackground=EDITOR_CURSOR,
                            insertwidth=2, selectbackground=EDITOR_SELECT_BG,
                            selectforeground="#FFFFFF", inactiveselectbackground=EDITOR_SELECT_BG,
                            relief="flat", padx=6, pady=4)
        sb = ttk.Scrollbar(ed, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        self.text.insert("1.0", "SELECT sysdate, user FROM dual")
        self.text.bind("<Control-Return>", lambda e: (self.execute(), "break")[1])
        top.add(ed, weight=3)

        self.history = HistoryPanel(top, self)
        top.add(self.history, weight=1)
        paned.add(top, weight=1)
        # keep history at history_frac of the row; a sash drag updates the fraction
        top.bind("<Configure>", lambda e: self._apply_history_frac())
        top.bind("<ButtonRelease-1>", lambda e: self._capture_history_frac())

        self.grid_view = ResultGrid(paned)
        paned.add(self.grid_view, weight=3)
        self.set_enabled(False)

    # ---- layout
    def _apply_history_frac(self):
        w = self.hpaned.winfo_width()
        if self.history_shown and w > 100:
            self.hpaned.sashpos(0, int(w * (1 - self.history_frac)))

    def _capture_history_frac(self):
        w = self.hpaned.winfo_width()
        if self.history_shown and w > 100:
            self.history_frac = min(0.8, max(0.1, 1 - self.hpaned.sashpos(0) / w))

    def toggle_history(self, show=None):
        show = (not self.history_shown) if show is None else show
        if show != self.history_shown:
            if show:
                self.hpaned.add(self.history, weight=1)
                self.history_shown = True
                self.after_idle(self._apply_history_frac)
            else:
                self._capture_history_frac()
                self.hpaned.forget(self.history)
                self.history_shown = False
        self.app.view_history_var.set(self.history_shown)

    def editor_frac(self):
        h = self.vpaned.winfo_height()
        return self.vpaned.sashpos(0) / h if h > 100 else None

    def set_editor_frac(self, frac):
        h = self.vpaned.winfo_height()
        if h > 100 and frac:
            self.vpaned.sashpos(0, int(h * min(0.85, max(0.1, frac))))

    def set_enabled(self, on):
        st = "normal" if on else "disabled"
        for b in (self.exec_btn, self.commit_btn, self.rollback_btn):
            b.configure(state=st)

    def insert_text(self, s):
        self.app.nb.select(self)
        end = self.text.index("end-1c")
        prefix = "\n\n" if self.text.get("1.0", "end").strip() else ""
        self.text.insert("end", prefix + s)
        self.text.tag_remove("sel", "1.0", "end")
        self.text.tag_add("sel", f"{end} + {len(prefix)}c", "end-1c")
        self.text.see("end")
        self.text.focus_set()

    def _get_sql(self):
        try:
            sql = self.text.get("sel.first", "sel.last")
        except tk.TclError:
            sql = self.text.get("1.0", "end")
        sql = sql.strip()
        first = sql.split(None, 1)[0].upper() if sql else ""
        if first not in ("BEGIN", "DECLARE") and sql.endswith(";"):
            sql = sql[:-1].rstrip()      # plain SQL must not end in ';'
        if sql.endswith("/"):
            sql = sql[:-1].rstrip()
        return sql

    def execute(self):
        if not self.app.db.connected or self.running:
            return
        sql = self._get_sql()
        if not sql:
            return
        self.running = True
        self._running_sql = sql
        self.exec_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.app.set_status("Executing…")
        start = time.perf_counter()

        def fn(conn):
            with conn.cursor() as cur:
                cur.arraysize = 500
                cur.execute(sql)
                if cur.description:
                    cols = [d[0] for d in cur.description]
                    rows = cur.fetchmany(WORKSHEET_MAX_ROWS + 1)
                    return ("rows", cols, rows, time.perf_counter() - start)
                return ("dml", cur.rowcount, time.perf_counter() - start,
                        getattr(conn, "transaction_in_progress", False))

        self.app.db.run(fn, self._done, self._fail)

    def _finish(self):
        self.running = False
        self.exec_btn.configure(state="normal" if self.app.db.connected else "disabled")
        self.cancel_btn.configure(state="disabled")

    def _done(self, res):
        self._finish()
        if res[0] == "rows":
            _, cols, rows, el = res
            truncated = len(rows) > WORKSHEET_MAX_ROWS
            rows = rows[:WORKSHEET_MAX_ROWS]
            self.grid_view.set_columns(cols)
            self.grid_view.append_rows(rows)
            self.export_btn.configure(state="normal" if rows else "disabled")
            more = f" (limited to first {WORKSHEET_MAX_ROWS})" if truncated else ""
            summary = f"{len(rows)} row(s){more} in {el:.2f}s"
        else:
            _, rc, el, pending = res
            self.grid_view.set_columns([])
            self.export_btn.configure(state="disabled")
            rc_txt = f"{rc} row(s) affected" if rc and rc >= 0 else "Statement executed"
            summary = f"{rc_txt} in {el:.2f}s"
            if pending:
                summary += " — transaction pending (Commit or Rollback)"
        self.app.set_status(summary)
        self.history.record(self._running_sql, True, summary)

    def _fail(self, ex):
        self._finish()
        self.app.set_status("Error")
        self.history.record(self._running_sql, False, str(ex).splitlines()[0] if str(ex) else "error")
        show_error(ex)

    def export(self):
        path = self.grid_view.export_csv()
        if path:
            self.app.set_status(f"Exported {len(self.grid_view.rows)} row(s) to {path}")


# ================================================================ App
class OracleQueryApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} {APP_VERSION}")
        self._set_icon()
        self.settings = SettingsStore()
        self._restore_geometry()
        self.minsize(900, 550)
        self.db = Db(self)
        self.tabs = {}
        self.store = ProfileStore()
        self.browser_shown = True
        self.browser_width = self.settings.get("browser_width")

        self.view_browser_var = tk.BooleanVar(value=True)
        self.view_history_var = tk.BooleanVar(value=True)
        self._build_menu()
        self._build_connection_bar()

        # status bar first so it keeps its place at the bottom
        self.status_var = tk.StringVar(value="Not connected")
        ttk.Label(self, textvariable=self.status_var, relief="sunken", anchor="w",
                  padding=(6, 2)).pack(fill="x", side="bottom")

        self.main_paned = ttk.PanedWindow(self, orient="horizontal")
        self.main_paned.pack(fill="both", expand=True, padx=8, pady=4)
        self.browser = ObjectBrowser(self.main_paned, self)
        self.main_paned.add(self.browser, weight=1)
        self._make_close_icons()
        self.nb = ttk.Notebook(self.main_paned)
        self.main_paned.add(self.nb, weight=4)
        self.worksheet = SqlWorksheet(self.nb, self)
        self.nb.add(self.worksheet, text="SQL Worksheet")

        self.bind("<F5>", lambda e: self.worksheet.execute())
        self.bind("<Escape>", lambda e: self.db.cancel())
        self.bind("<Control-w>", lambda e: self.close_current_tab())
        self.bind_all("<Control-B>", lambda e: self.toggle_browser())     # Ctrl+Shift+B
        self.bind_all("<Control-H>", lambda e: self.worksheet.toggle_history())  # Ctrl+Shift+H
        self.nb.bind("<ButtonPress-1>", self._tab_press, add="+")
        self.nb.bind("<ButtonRelease-1>", self._tab_release, add="+")
        self.nb.bind("<Motion>", self._tab_hover, add="+")
        self.nb.bind("<Leave>", lambda e: self._set_hover(None), add="+")
        self.nb.bind("<Button-2>", self._middle_close)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._restore_layout()

        if self.store.last and self.store.get(self.store.last):
            self.profile_var.set(self.store.last)
            self._load_profile()
        if not KEYRING_OK:
            self.set_status("Not connected — passwords can't be saved: pip install keyring")

    def _set_icon(self):
        try:
            if sys.platform == "win32":
                # .ico holds 16..256 px; default= applies it to every Toplevel too
                self.iconbitmap(default=str(ICON_DIR / "pyoradesk.ico"))
            else:
                self._icon_img = tk.PhotoImage(file=str(ICON_DIR / "pyoradesk.png"))
                self.iconphoto(True, self._icon_img)
        except (tk.TclError, OSError):
            pass                        # missing icon file is cosmetic, never fatal

    # ---- menu / panels
    def _build_menu(self):
        mb = tk.Menu(self, tearoff=0)
        view = tk.Menu(mb, tearoff=0)
        view.add_checkbutton(label="Object Browser", accelerator="Ctrl+Shift+B",
                             variable=self.view_browser_var,
                             command=lambda: self.toggle_browser(self.view_browser_var.get()))
        view.add_checkbutton(label="History", accelerator="Ctrl+Shift+H",
                             variable=self.view_history_var,
                             command=lambda: self.worksheet.toggle_history(self.view_history_var.get()))
        view.add_separator()
        view.add_command(label="Reset layout", command=self.reset_layout)
        mb.add_cascade(label="View", menu=view)
        helpm = tk.Menu(mb, tearoff=0)
        helpm.add_command(label="Project page on GitHub", command=lambda: webbrowser.open(APP_URL))
        helpm.add_separator()
        helpm.add_command(label=f"About {APP_TITLE}", command=self.show_about)
        mb.add_cascade(label="Help", menu=helpm)
        self.config(menu=mb)

    def show_about(self):
        if getattr(self, "_about", None) and self._about.winfo_exists():
            self._about.lift()
            return
        top = self._about = tk.Toplevel(self)
        top.title(f"About {APP_TITLE}")
        top.resizable(False, False)
        top.transient(self)
        frm = ttk.Frame(top, padding=(24, 18))
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text=APP_TITLE, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(frm, text="Oracle browser and SQL worksheet").pack(anchor="w", pady=(0, 10))

        built = BUILD_DATE or "running from source"
        info = ttk.Frame(frm)
        info.pack(anchor="w", fill="x")
        rows = [("Version", APP_VERSION), ("Build date", built),
                ("Author", APP_AUTHOR), ("License", APP_LICENSE)]
        for r, (k, v) in enumerate(rows):
            ttk.Label(info, text=k + ":").grid(row=r, column=0, sticky="w", padx=(0, 12))
            ttk.Label(info, text=v).grid(row=r, column=1, sticky="w")
        r = len(rows)
        ttk.Label(info, text="GitHub:").grid(row=r, column=0, sticky="w", padx=(0, 12))
        link = tk.Label(info, text=APP_URL, fg="#0066CC", cursor="hand2",
                        font=("Segoe UI", 9, "underline"))
        link.grid(row=r, column=1, sticky="w")
        link.bind("<Button-1>", lambda e: webbrowser.open(APP_URL))

        # Library versions: what people need to paste into a bug report.
        libs = (f"Python {platform.python_version()} · oracledb {oracledb.__version__}"
                f" · tksheet {getattr(tksheet, '__version__', '?')}")
        ttk.Label(frm, text=libs, foreground="#666666").pack(anchor="w", pady=(12, 0))

        ttk.Button(frm, text="Close", command=top.destroy).pack(anchor="e", pady=(14, 0))
        top.bind("<Escape>", lambda e: top.destroy())
        top.bind("<Return>", lambda e: top.destroy())

        top.update_idletasks()      # centre over the main window
        x = self.winfo_rootx() + (self.winfo_width() - top.winfo_width()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - top.winfo_height()) // 3
        top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        top.grab_set()
        top.focus_set()

    def toggle_browser(self, show=None):
        show = (not self.browser_shown) if show is None else show
        if show != self.browser_shown:
            if show:
                self.main_paned.insert(0, self.browser, weight=1)
                self.browser_shown = True
                self.after_idle(lambda: self.main_paned.sashpos(0, self.browser_width))
            else:
                self.browser_width = self.main_paned.sashpos(0)
                self.main_paned.forget(self.browser)
                self.browser_shown = False
        self.view_browser_var.set(self.browser_shown)

    def reset_layout(self):
        d = SettingsStore.DEFAULTS
        self.browser_width = d["browser_width"]
        self.toggle_browser(True)
        self.main_paned.sashpos(0, self.browser_width)
        self.nb.select(self.worksheet)
        self.worksheet.history_frac = d["history_frac"]
        self.worksheet.toggle_history(True)
        self.update_idletasks()
        self.worksheet._apply_history_frac()
        self.worksheet.set_editor_frac(d["editor_frac"])

    # ---- closable tabs
    # The X is a per-tab image, so the SQL Worksheet tab simply has none.
    def _make_close_icons(self):
        def make_x(color, bg=None):
            # 20x16: 6px transparent gap after the label, then a 2px-thick X
            img = tk.PhotoImage(master=self, width=20, height=16)
            if bg:
                img.put(bg, to=(6, 1, 20, 15))
            for i in range(0, 8):
                for dx in (0, 1):
                    img.put(color, (9 + i + dx, 4 + i))
                    img.put(color, (9 + i + dx, 11 - i))
            return img

        self._x_img = make_x("#5F6368")
        self._x_img_hover = make_x("#FFFFFF", "#C42B1C")
        self._hover_tab = None
        self._pressed_tab = None

    def _close_hit(self, x, y):
        """Index of the closable tab whose X is under (x, y), else None."""
        elem = self.nb.identify(x, y)
        if not elem or "client" in elem:
            return None
        try:
            idx = self.nb.index(f"@{x},{y}")
        except tk.TclError:
            return None
        if self.nametowidget(self.nb.tabs()[idx]) is self.worksheet:
            return None
        right = x                                   # find this tab's right edge
        width = self.nb.winfo_width()
        while right < width:
            try:
                if self.nb.index(f"@{right + 1},{y}") != idx:
                    break
            except tk.TclError:
                break
            right += 1
        return idx if right - x <= 18 else None      # X sits at the tab's right end

    def _set_hover(self, idx):
        if idx == self._hover_tab:
            return
        for i, tab in enumerate(self.nb.tabs()):
            if self.nametowidget(tab) is not self.worksheet:
                self.nb.tab(tab, image=self._x_img_hover if i == idx else self._x_img)
        self._hover_tab = idx

    def _tab_hover(self, e):
        self._set_hover(self._close_hit(e.x, e.y))

    def _tab_press(self, e):
        idx = self._close_hit(e.x, e.y)
        if idx is None:
            return None
        self._pressed_tab = idx
        return "break"                              # don't select the tab being closed

    def _tab_release(self, e):
        if self._pressed_tab is None:
            return None
        idx, self._pressed_tab = self._pressed_tab, None
        if self._close_hit(e.x, e.y) == idx:
            self._hover_tab = None
            self.close_tab(self.nametowidget(self.nb.tabs()[idx]))
        return "break"

    # ---- settings
    def _restore_geometry(self):
        geo = self.settings.get("geometry")
        m = re.fullmatch(r"(\d+)x(\d+)(?:([+-]-?\d+)([+-]-?\d+))?", geo or "")
        if m:
            w, h = min(int(m[1]), self.winfo_screenwidth()), min(int(m[2]), self.winfo_screenheight())
            geo = f"{w}x{h}"
            if m[3]:
                # keep the window on-screen if a monitor was disconnected
                x = max(0, min(int(m[3]), self.winfo_screenwidth() - 200))
                y = max(0, min(int(m[4]), self.winfo_screenheight() - 200))
                geo += f"+{x}+{y}"
            self.geometry(geo)
        else:
            self.geometry(SettingsStore.DEFAULTS["geometry"])
        if self.settings.get("zoomed"):
            try:
                self.state("zoomed")                 # Windows
            except tk.TclError:
                try:
                    self.attributes("-zoomed", True)  # X11
                except tk.TclError:
                    pass

    def _is_zoomed(self):
        try:
            return self.state() == "zoomed" or bool(self.attributes("-zoomed"))
        except tk.TclError:
            return self.state() == "zoomed"

    def _restore_layout(self):
        s = self.settings
        ws = self.worksheet
        ws.history_frac = s.get("history_frac")
        ws.text.delete("1.0", "end")
        ws.text.insert("1.0", s.get("editor_text") or "")
        ws.text.edit_reset()

        def apply():
            self.update_idletasks()
            if s.get("browser_visible"):
                self.main_paned.sashpos(0, self.browser_width)
            else:
                self.toggle_browser(False)
            ws.toggle_history(bool(s.get("history_visible")))
            ws._apply_history_frac()
            ws.set_editor_frac(s.get("editor_frac"))

        self.after(150, apply)

    def save_settings(self):
        s, ws = self.settings, self.worksheet
        zoomed = self._is_zoomed()
        s.set("zoomed", zoomed)
        if not zoomed:
            s.set("geometry", self.geometry())
        if self.browser_shown:
            self.browser_width = self.main_paned.sashpos(0)
        s.set("browser_visible", self.browser_shown)
        s.set("browser_width", self.browser_width)
        ws._capture_history_frac()
        s.set("history_visible", ws.history_shown)
        s.set("history_frac", round(ws.history_frac, 3))
        ef = ws.editor_frac()
        if ef:
            s.set("editor_frac", round(ef, 3))
        s.set("editor_text", ws.text.get("1.0", "end-1c"))
        s.save()

    def _build_connection_bar(self):
        bar = ttk.LabelFrame(self, text="Connection", padding=6)
        bar.pack(fill="x", padx=8, pady=(8, 4))
        self.profile_var = tk.StringVar()
        self.user_var = tk.StringVar()
        self.pwd_var = tk.StringVar()
        self.dsn_var = tk.StringVar(value="localhost:1521/ORCLPDB1")
        self.thick_var = tk.BooleanVar(value=THICK_MODE_LIB_DIR is not None)
        self.libdir_var = tk.StringVar(value=THICK_MODE_LIB_DIR or "")
        self.savepw_var = tk.BooleanVar(value=False)

        # row 0: saved profiles
        ttk.Label(bar, text="Profile").grid(row=0, column=0, sticky="w")
        self.profile_cb = ttk.Combobox(bar, textvariable=self.profile_var,
                                       values=self.store.names(), width=30)
        self.profile_cb.grid(row=0, column=1, columnspan=3, sticky="we", padx=4)
        self.profile_cb.bind("<<ComboboxSelected>>", lambda e: self._load_profile())
        pbtns = ttk.Frame(bar)
        pbtns.grid(row=0, column=4, columnspan=3, sticky="w")
        ttk.Button(pbtns, text="Save profile", command=self._save_profile).pack(side="left")
        ttk.Button(pbtns, text="Delete", command=self._delete_profile).pack(side="left", padx=4)
        cb = ttk.Checkbutton(pbtns, variable=self.savepw_var,
                             text="Save password (OS credential store)" if KEYRING_OK
                             else "Save password (unavailable: pip install keyring)")
        cb.pack(side="left", padx=8)
        if not KEYRING_OK:
            cb.state(["disabled"])

        # row 1: credentials
        ttk.Label(bar, text="User").grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(bar, textvariable=self.user_var, width=16).grid(row=1, column=1, padx=4, pady=(4, 0))
        ttk.Label(bar, text="Password").grid(row=1, column=2, sticky="w", pady=(4, 0))
        pw = ttk.Entry(bar, textvariable=self.pwd_var, show="•", width=16)
        pw.grid(row=1, column=3, padx=4, pady=(4, 0))
        pw.bind("<Return>", lambda e: self.toggle_connection())
        ttk.Label(bar, text="DSN (host:port/service or TNS alias)").grid(row=1, column=4, sticky="w", pady=(4, 0))
        ttk.Entry(bar, textvariable=self.dsn_var, width=34).grid(row=1, column=5, padx=4, pady=(4, 0))
        self.connect_btn = ttk.Button(bar, text="Connect", command=self.toggle_connection)
        self.connect_btn.grid(row=1, column=6, padx=(8, 0), pady=(4, 0))

        # row 2: thick mode
        ttk.Checkbutton(bar, text="Thick mode (Oracle < 12.1)", variable=self.thick_var)\
            .grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(bar, text="Instant Client dir").grid(row=2, column=2, sticky="w", pady=(4, 0))
        ttk.Entry(bar, textvariable=self.libdir_var, width=50)\
            .grid(row=2, column=3, columnspan=3, sticky="we", padx=4, pady=(4, 0))

    # ---- profiles
    def _load_profile(self):
        name = self.profile_var.get().strip()
        p = self.store.get(name)
        if not p:
            return
        self.user_var.set(p.get("user", ""))
        self.dsn_var.set(p.get("dsn", ""))
        self.thick_var.set(p.get("thick", False))
        self.libdir_var.set(p.get("libdir", ""))
        pw = self.store.password(name) if p.get("save_password") else None
        self.pwd_var.set(pw or "")
        self.savepw_var.set(bool(pw))
        if not self.db.connected:
            self.set_status(f"Loaded profile '{name}'" + ("" if pw else " — enter password"))

    def _save_profile(self):
        user, dsn = self.user_var.get().strip(), self.dsn_var.get().strip()
        if not user or not dsn:
            messagebox.showwarning("Save profile", "Enter at least a user and a DSN.")
            return
        name = self.profile_var.get().strip() or f"{user}@{dsn}"
        profile = {"user": user, "dsn": dsn, "thick": self.thick_var.get(),
                   "libdir": self.libdir_var.get().strip(),
                   "save_password": self.savepw_var.get() and KEYRING_OK}
        try:
            note = self.store.save(name, profile, self.pwd_var.get())
        except Exception as ex:
            messagebox.showerror("Save profile", f"Could not save profile:\n{ex}")
            return
        self.profile_cb["values"] = self.store.names()
        self.profile_var.set(name)
        self.set_status(f"Profile '{name}' saved — {note}")

    def _delete_profile(self):
        name = self.profile_var.get().strip()
        if not self.store.get(name):
            return
        if not messagebox.askyesno("Delete profile",
                                   f"Delete profile '{name}' and its saved password?"):
            return
        self.store.delete(name)
        self.profile_cb["values"] = self.store.names()
        self.profile_var.set("")
        self.set_status(f"Profile '{name}' deleted")

    def set_status(self, s):
        self.status_var.set(s)

    # ---- connection
    def toggle_connection(self):
        if self.db.connected:
            self._disconnect()
        else:
            self._connect()

    def _connect(self):
        try:
            if self.thick_var.get() and oracledb.is_thin_mode():
                oracledb.init_oracle_client(lib_dir=self.libdir_var.get().strip() or None)
            self.set_status("Connecting…")
            self.update_idletasks()
            self.db.connect(self.user_var.get().strip(), self.pwd_var.get(), self.dsn_var.get().strip())
        except oracledb.Error as ex:
            self.set_status("Connection failed")
            messagebox.showerror("Connection failed", str(ex))
            return
        self.store.set_last(self.profile_var.get().strip())
        c = self.db.conn
        self.set_status(f"Connected to {self.dsn_var.get()} as {c.username} "
                        f"(Oracle {c.version}, {'thin' if c.thin else 'thick'} mode)")
        self.connect_btn.configure(text="Disconnect")
        self.worksheet.set_enabled(True)
        # key fixed at connect time, so editing the fields later can't mis-file it
        self.conn_key = f"{c.username.upper()}@{self.dsn_var.get().strip()}"
        self.browser.load_schemas(self.store.last_schema(self.conn_key))

    def remember_schema(self, schema):
        if self.db.connected and schema and getattr(self, "conn_key", None):
            self.store.set_last_schema(self.conn_key, schema)

    def _confirm_pending_tx(self):
        """Returns False if the user cancelled."""
        try:
            if self.db.conn and self.db.conn.transaction_in_progress:
                ans = messagebox.askyesnocancel("Uncommitted changes",
                                                "Commit pending changes before disconnecting?")
                if ans is None:
                    return False
                (self.db.conn.commit if ans else self.db.conn.rollback)()
        except (oracledb.Error, AttributeError):
            pass
        return True

    def _disconnect(self):
        if self.db.busy:
            messagebox.showinfo("Busy", "A statement is still running. Cancel it (Esc) first.")
            return
        if not self._confirm_pending_tx():
            return
        for frame in list(self.tabs.values()):
            self.close_tab(frame)
        self.db.close()
        self.browser.reset()
        self.connect_btn.configure(text="Connect")
        self.worksheet.set_enabled(False)
        self.set_status("Disconnected")

    def commit(self):
        if self.db.connected:
            self.db.run(lambda c: c.commit(), lambda _: self.set_status("Committed"))

    def rollback(self):
        if self.db.connected:
            self.db.run(lambda c: c.rollback(), lambda _: self.set_status("Rolled back"))

    # ---- tabs
    def _open_tab(self, key, title, factory):
        frame = self.tabs.get(key)
        if frame is None or not frame.winfo_exists():
            frame = factory()
            self.nb.add(frame, text=title, image=self._x_img, compound="right")
            self.tabs[key] = frame
        self.nb.select(frame)
        return frame

    def open_table(self, owner, name, kind):
        self._open_tab(("data", owner, name), f"{ICONS[kind]} {name}",
                       lambda: TableGrid(self.nb, self, owner, name, kind))

    def open_source(self, owner, name, typ, jump_to=None):
        key = ("src", owner, name, typ)
        existed = key in self.tabs
        frame = self._open_tab(key, f"{ICONS.get(typ, '')} {name}",
                               lambda: SourceViewer(self.nb, self,
                                                    lambda c: load_source(c, owner, name, typ),
                                                    jump_to))
        if existed and jump_to:
            frame.jump(jump_to)

    def open_ddl(self, owner, name, typ):
        self._open_tab(("ddl", owner, name, typ), f"DDL {name}",
                       lambda: SourceViewer(self.nb, self, lambda c: load_ddl(c, owner, name, typ)))

    def close_tab(self, frame):
        if frame is self.worksheet:          # always open; Ctrl+W / middle-click do nothing
            return
        for k, v in list(self.tabs.items()):
            if v is frame:
                del self.tabs[k]
        self.nb.forget(frame)
        frame.destroy()

    def close_current_tab(self):
        cur = self.nb.select()
        if cur:
            self.close_tab(self.nametowidget(cur))

    def _middle_close(self, e):
        try:
            idx = self.nb.index(f"@{e.x},{e.y}")
        except tk.TclError:
            return
        self.close_tab(self.nametowidget(self.nb.tabs()[idx]))

    def _on_close(self):
        if self.db.busy and not messagebox.askyesno("Busy", "A statement is running. Quit anyway?"):
            return
        self.db.cancel()
        if not self._confirm_pending_tx():
            return
        try:
            self.save_settings()
        except Exception as ex:              # never block closing over settings
            print("settings save failed:", ex)
        self.db.close()
        self.destroy()

    def destroy(self):
        self.db.stop()
        super().destroy()


if __name__ == "__main__":
    if sys.platform == "win32":
        # Own taskbar identity, so Windows shows our icon instead of python.exe's
        # when running from source (harmless for the frozen exe).
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PyOraDesk")
        except Exception:
            pass
    if tksheet is None:
        r = tk.Tk(); r.withdraw()
        messagebox.showerror("Missing package", 'tksheet is required:\n\npip install "tksheet>=7,<8"')
        raise SystemExit(1)
    OracleQueryApp().mainloop()