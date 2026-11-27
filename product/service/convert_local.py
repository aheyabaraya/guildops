"""Move one local workbook into the gitignored convert database.

Prints counts only. Labels, paths, and amounts stay out of stdout.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path

from product.service.ingest import connect_source
from product.service.sheet_records import FILE_GUILDS, SOURCE_SHEETS, sheet_disposition
from product.service.workbook_index import sheet_names

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "examples" / "db" / "draft" / "schema.sql"
SCENARIO = ROOT / "examples" / "db" / "draft" / "scenario_month.sql"
ACTOR = {"g-zeus": "u-zeus-op", "g-lords": "u-lords-op", "g-hit": "u-hit-op"}

EMPTY = {
    "ok": False,
    "reason": "missing",
    "loaded": 0,
    "skipped": 0,
    "records": 0,
    "specs": 0,
    "ledger_delta": 0,
    "characters_delta": 0,
}


def convert_db_path(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return explicit
    override = os.environ.get("GUILDOPS_CONVERT_DB", "").strip()
    if override:
        return Path(override)
    return ROOT / "var" / "local-convert.sqlite"


def open_convert_db(db: Path) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'guilds'"
    ).fetchone()
    if exists is None:
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        conn.executescript(SCENARIO.read_text(encoding="utf-8"))
    return conn


def _sheet_counts(path: Path, game_key: str) -> tuple[int, int]:
    names = sheet_names(path)
    wanted = SOURCE_SHEETS.get(game_key, {})
    loaded = sum(1 for name in names if sheet_disposition(game_key, name, wanted) != "skipped")
    return loaded, len(names) - loaded


def convert_workbook(path_text: str, db_path: Path | None = None) -> dict:
    path = Path((path_text or "").strip()).expanduser()
    lowered = path.name.lower()
    if path.suffix.lower() not in {".xlsx", ".xlsm"} or not path.is_file():
        return dict(EMPTY)
    if any(token in lowered for token in ("token", "credential", ".env")):
        return dict(EMPTY)
    bound = {name: (guild_id, game_key) for name, guild_id, game_key in FILE_GUILDS}.get(path.name)
    if bound is None:
        return {**EMPTY, "reason": "unknown"}
    guild_id, game_key = bound
    conn = open_convert_db(convert_db_path(db_path))
    try:
        ledger_before = conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
        characters_before = conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
        with conn:
            conn.execute("DELETE FROM sheet_records WHERE guild_id = ?", (guild_id,))
            conn.execute("DELETE FROM character_specs WHERE guild_id = ?", (guild_id,))
        connect_source(conn, guild_id, ACTOR[guild_id], str(path))
        loaded, skipped = _sheet_counts(path, game_key)
        records = conn.execute(
            "SELECT COUNT(*) FROM sheet_records WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()[0]
        specs = conn.execute(
            "SELECT COUNT(*) FROM character_specs WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()[0]
        ledger_delta = conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0] - ledger_before
        characters_delta = conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0] - characters_before
        return {
            "ok": True,
            "reason": "loaded",
            "loaded": loaded,
            "skipped": skipped,
            "records": records,
            "specs": specs,
            "ledger_delta": ledger_delta,
            "characters_delta": characters_delta,
        }
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    target = args[0] if args else ""
    try:
        result = convert_workbook(target)
    except Exception:
        result = {**EMPTY, "reason": "failed"}
    sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
