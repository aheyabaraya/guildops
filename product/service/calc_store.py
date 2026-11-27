"""SQLite store for calc definitions, formulas, inputs, results, and input logs."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "var" / "calc.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS calc_definitions (
  id INTEGER PRIMARY KEY,
  guild TEXT NOT NULL,
  definition_hash TEXT UNIQUE NOT NULL,
  definition_json TEXT NOT NULL,
  confirmed_by TEXT,
  confirmed_at TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS calc_formulas (
  definition_id INTEGER NOT NULL,
  tab TEXT NOT NULL,
  addr TEXT NOT NULL,
  family_id TEXT NOT NULL,
  formula_text TEXT NOT NULL,
  array_ref TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'normal' CHECK (kind IN ('normal', 'array', 'dummy', 'spill')),
  PRIMARY KEY (definition_id, tab, addr),
  FOREIGN KEY (definition_id) REFERENCES calc_definitions(id)
);
CREATE TABLE IF NOT EXISTS calc_inputs (
  definition_id INTEGER NOT NULL,
  tab TEXT NOT NULL,
  row INTEGER NOT NULL,
  col INTEGER NOT NULL,
  kind TEXT NOT NULL,
  num REAL,
  txt TEXT,
  PRIMARY KEY (definition_id, tab, row, col),
  FOREIGN KEY (definition_id) REFERENCES calc_definitions(id)
);
CREATE TABLE IF NOT EXISTS calc_results (
  definition_id INTEGER NOT NULL,
  tab TEXT NOT NULL,
  row INTEGER NOT NULL,
  col INTEGER NOT NULL,
  kind TEXT NOT NULL,
  num REAL,
  txt TEXT,
  status TEXT NOT NULL,
  PRIMARY KEY (definition_id, tab, row, col),
  FOREIGN KEY (definition_id) REFERENCES calc_definitions(id)
);
CREATE TABLE IF NOT EXISTS calc_input_log (
  id INTEGER PRIMARY KEY,
  definition_id INTEGER NOT NULL,
  tab TEXT NOT NULL,
  row INTEGER NOT NULL,
  col INTEGER NOT NULL,
  old_kind TEXT,
  old_num REAL,
  old_txt TEXT,
  new_kind TEXT,
  new_num REAL,
  new_txt TEXT,
  actor TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (definition_id) REFERENCES calc_definitions(id)
);
CREATE TABLE IF NOT EXISTS calc_rules (
  definition_id INTEGER NOT NULL,
  tab TEXT NOT NULL,
  family_id TEXT NOT NULL,
  anchor TEXT NOT NULL,
  formula_text TEXT NOT NULL,
  cells TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'normal' CHECK (kind IN ('normal', 'array1')),
  PRIMARY KEY (definition_id, tab, family_id, kind),
  FOREIGN KEY (definition_id) REFERENCES calc_definitions(id)
);
CREATE INDEX IF NOT EXISTS calc_formulas_def_idx ON calc_formulas (definition_id);
CREATE INDEX IF NOT EXISTS calc_rules_def_idx ON calc_rules (definition_id);
CREATE INDEX IF NOT EXISTS calc_inputs_def_idx ON calc_inputs (definition_id);
CREATE INDEX IF NOT EXISTS calc_results_def_idx ON calc_results (definition_id);
CREATE INDEX IF NOT EXISTS calc_input_log_def_idx ON calc_input_log (definition_id);
"""

def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_formula_columns(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(calc_formulas)")}
    if "array_ref" not in cols:
        conn.execute("ALTER TABLE calc_formulas ADD COLUMN array_ref TEXT NOT NULL DEFAULT ''")
    if "kind" not in cols:
        conn.execute("ALTER TABLE calc_formulas ADD COLUMN kind TEXT NOT NULL DEFAULT 'normal'")


def connect(path: Path | str) -> sqlite3.Connection:
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = OFF")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA cache_size = -65536")
    conn.executescript(SCHEMA)
    _ensure_formula_columns(conn)
    return conn


def current_definition(conn: sqlite3.Connection, guild: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM calc_definitions WHERE guild = ? ORDER BY id DESC LIMIT 1",
        (guild,),
    ).fetchone()


def definition_by_hash(conn: sqlite3.Connection, guild: str, digest: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM calc_definitions WHERE guild = ? AND definition_hash = ?",
        (guild, digest),
    ).fetchone()


def replace_definition(
    conn: sqlite3.Connection,
    guild: str,
    digest: str,
    definition_json: str,
) -> int:
    existing = conn.execute(
        "SELECT id FROM calc_definitions WHERE definition_hash = ?",
        (digest,),
    ).fetchone()
    if existing:
        def_id = int(existing["id"])
        conn.execute(
            "UPDATE calc_definitions SET guild = ?, definition_json = ?, confirmed_by = NULL, "
            "confirmed_at = NULL WHERE id = ?",
            (guild, definition_json, def_id),
        )
        conn.execute("DELETE FROM calc_formulas WHERE definition_id = ?", (def_id,))
        conn.execute("DELETE FROM calc_rules WHERE definition_id = ?", (def_id,))
        conn.execute("DELETE FROM calc_inputs WHERE definition_id = ?", (def_id,))
        conn.execute("DELETE FROM calc_results WHERE definition_id = ?", (def_id,))
        return def_id
    cur = conn.execute(
        "INSERT INTO calc_definitions (guild, definition_hash, definition_json, created_at) "
        "VALUES (?, ?, ?, ?)",
        (guild, digest, definition_json, now_iso()),
    )
    return int(cur.lastrowid)


def insert_formulas(conn: sqlite3.Connection, definition_id: int, rows: list[tuple]) -> None:
    conn.executemany(
        "INSERT INTO calc_formulas (definition_id, tab, addr, family_id, formula_text, array_ref, kind) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


def insert_inputs(conn: sqlite3.Connection, definition_id: int, rows: list[tuple]) -> None:
    conn.executemany(
        "INSERT INTO calc_inputs (definition_id, tab, row, col, kind, num, txt) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


def insert_results(conn: sqlite3.Connection, definition_id: int, rows: list[tuple]) -> None:
    conn.executemany(
        "INSERT INTO calc_results (definition_id, tab, row, col, kind, num, txt, status) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


def insert_rules(conn: sqlite3.Connection, definition_id: int, rows: list[tuple]) -> None:
    """One row per formula family (D91): the anchor formula and the cells it fills.
    kind array1 = a single-cell array formula in every cell (Sheets exports XLOOKUP this way)."""
    conn.executemany(
        "INSERT INTO calc_rules (definition_id, tab, family_id, anchor, formula_text, cells, kind) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


def list_rules(conn: sqlite3.Connection, definition_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT tab, family_id, anchor, formula_text, cells, kind FROM calc_rules WHERE definition_id = ?",
        (definition_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def count_rows(conn: sqlite3.Connection, definition_id: int) -> dict[str, int]:
    out = {}
    for table in ("calc_rules", "calc_formulas", "calc_inputs", "calc_results"):
        out[table] = int(
            conn.execute(f"SELECT COUNT(*) FROM {table} WHERE definition_id = ?", (definition_id,)).fetchone()[0]
        )
    return out


def list_formulas(conn: sqlite3.Connection, definition_id: int) -> list[dict]:
    """Per-cell formulas: exception rows plus every cell a rule fills (expanded from its anchor)."""
    from product.service.formula.workbook import expand_rule

    rows = conn.execute(
        "SELECT tab, addr, family_id, formula_text, array_ref, kind "
        "FROM calc_formulas WHERE definition_id = ?",
        (definition_id,),
    ).fetchall()
    out = [dict(row) for row in rows]
    for rule in list_rules(conn, definition_id):
        out.extend(expand_rule(rule))
    return out


def list_inputs(conn: sqlite3.Connection, definition_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT tab, row, col, kind, num, txt FROM calc_inputs WHERE definition_id = ?",
        (definition_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def list_results(conn: sqlite3.Connection, definition_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT tab, row, col, kind, num, txt, status FROM calc_results WHERE definition_id = ?",
        (definition_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def get_input(conn: sqlite3.Connection, definition_id: int, tab: str, row: int, col: int):
    return conn.execute(
        "SELECT kind, num, txt FROM calc_inputs WHERE definition_id = ? AND tab = ? AND row = ? AND col = ?",
        (definition_id, tab, row, col),
    ).fetchone()


def formula_at(conn: sqlite3.Connection, definition_id: int, tab: str, addr: str):
    return conn.execute(
        "SELECT kind, array_ref FROM calc_formulas WHERE definition_id = ? AND tab = ? AND addr = ?",
        (definition_id, tab, addr),
    ).fetchone()


def update_input(
    conn: sqlite3.Connection,
    definition_id: int,
    tab: str,
    row: int,
    col: int,
    kind: str,
    num,
    txt,
) -> None:
    conn.execute(
        "UPDATE calc_inputs SET kind = ?, num = ?, txt = ? "
        "WHERE definition_id = ? AND tab = ? AND row = ? AND col = ?",
        (kind, num, txt, definition_id, tab, row, col),
    )


def upsert_input(
    conn: sqlite3.Connection,
    definition_id: int,
    tab: str,
    row: int,
    col: int,
    kind: str,
    num,
    txt,
) -> None:
    if kind == "blank":
        conn.execute(
            "DELETE FROM calc_inputs WHERE definition_id = ? AND tab = ? AND row = ? AND col = ?",
            (definition_id, tab, row, col),
        )
        return
    conn.execute(
        "INSERT INTO calc_inputs (definition_id, tab, row, col, kind, num, txt) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(definition_id, tab, row, col) DO UPDATE SET "
        "kind = excluded.kind, num = excluded.num, txt = excluded.txt",
        (definition_id, tab, row, col, kind, num, txt),
    )


def update_result_value(
    conn: sqlite3.Connection,
    definition_id: int,
    tab: str,
    row: int,
    col: int,
    kind: str,
    num,
    txt,
) -> None:
    conn.execute(
        "UPDATE calc_results SET kind = ?, num = ?, txt = ? "
        "WHERE definition_id = ? AND tab = ? AND row = ? AND col = ?",
        (kind, num, txt, definition_id, tab, row, col),
    )


def log_input_change(
    conn: sqlite3.Connection,
    definition_id: int,
    tab: str,
    row: int,
    col: int,
    old_kind,
    old_num,
    old_txt,
    new_kind,
    new_num,
    new_txt,
    actor: str,
) -> None:
    conn.execute(
        "INSERT INTO calc_input_log ("
        "definition_id, tab, row, col, old_kind, old_num, old_txt, "
        "new_kind, new_num, new_txt, actor, created_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            definition_id,
            tab,
            row,
            col,
            old_kind,
            old_num,
            old_txt,
            new_kind,
            new_num,
            new_txt,
            actor,
            now_iso(),
        ),
    )


def list_input_log(conn: sqlite3.Connection, definition_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM calc_input_log WHERE definition_id = ? ORDER BY id",
        (definition_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def confirm_definition(conn: sqlite3.Connection, guild: str, digest: str, actor: str) -> bool:
    row = definition_by_hash(conn, guild, digest)
    if row is None:
        return False
    conn.execute(
        "UPDATE calc_definitions SET confirmed_by = ?, confirmed_at = ? WHERE id = ?",
        (actor, now_iso(), int(row["id"])),
    )
    return True
