"""B1b core: one new reward record goes into the guild's sheet calc definition, the engine recalculates
the dependent cells, and the draft amounts are read back. Deterministic code only (no model here).

A record is written to input cells named by a layout (where each field lives in the sheet). If any
field is unknown, any read name is not an exact roster name, or a write fails, nothing is kept: the
inputs are put back (calc_input_log holds the old values) and the result is unresolved, with no
equal-split fallback. Synthetic workbooks in tests; the real layouts are confirmed later by agent review.

Layout (JSON):
  {"writes": [{"field": "mark", "tab": "Synth", "cell": "B5"}, {"field": "name", "tab": "Synth", "cell": "E5"}],
   "amounts": [{"tab": "Synth", "name_cell": "E2", "amount_cell": "D2"}, ...]}
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from product.service import calc_runtime as cr
from product.service.formula.values import parse_a1


class RecordError(ValueError):
    pass


def _cell(conn: sqlite3.Connection, def_id: int, tab: str, cell: str) -> tuple:
    col, row = parse_a1(cell)
    for table in ("calc_results", "calc_inputs"):
        found = conn.execute(
            f"select kind, num, txt from {table} where definition_id = ? and tab = ? and row = ? and col = ?",
            (def_id, tab, row, col),
        ).fetchone()
        if found is not None:
            return tuple(found)
    return ("blank", None, None)


def _definition_id(conn: sqlite3.Connection, guild: str) -> int:
    row = conn.execute("select id from calc_definitions where guild = ? order by id desc limit 1", (guild,)).fetchone()
    if row is None:
        raise RecordError("missing_definition")
    return int(row[0])


def _raw(value) -> str:
    return "" if value is None else str(value)


def apply_record(guild: str, db_path: Path, actor: str, layout: dict, record: dict, roster_names: list[str]) -> dict:
    """Write one record and read the draft back. Returns ok, lines (name, amount) or unresolved reasons.
    On any unresolved case the writes are undone before returning."""
    writes = layout.get("writes") or []
    fields = {item.get("field") for item in writes}
    unknown_fields = sorted(set(record) - fields)
    if unknown_fields or any(not isinstance(item, dict) or not item.get("tab") or not item.get("cell") for item in writes):
        return {"ok": False, "reason": "unresolved", "unresolved": ["layout_field"], "lines": []}
    conn = sqlite3.connect(str(db_path))
    try:
        def_id = _definition_id(conn, guild)
        before = {}
        for item in writes:
            if item["field"] in record:
                before[(item["tab"], item["cell"])] = _cell(conn, def_id, item["tab"], item["cell"])
        amounts = [item for item in layout.get("amounts") or [] if isinstance(item, dict)]
        for item in amounts:
            before.setdefault((item["tab"], item["name_cell"]), _cell(conn, def_id, item["tab"], item["name_cell"]))
    finally:
        conn.close()

    applied: list[tuple[str, str]] = []
    try:
        for item in writes:
            if item["field"] not in record:
                continue
            cr.cmd_set(guild, db_path, actor, item["tab"], item["cell"], _raw(record[item["field"]]))
            applied.append((item["tab"], item["cell"]))
    except cr.CalcRuntimeError as exc:
        _restore(guild, db_path, actor, before, applied)
        return {"ok": False, "reason": "unresolved", "unresolved": [str(exc)], "lines": []}

    conn = sqlite3.connect(str(db_path))
    try:
        def_id = _definition_id(conn, guild)
        roster = set(roster_names)
        lines, unresolved = [], []
        for item in amounts:
            kind, num, txt = _cell(conn, def_id, item["tab"], item["name_cell"])
            name = txt if kind == "text" and txt else ""
            if not name:
                continue
            amount_kind, amount, _ = _cell(conn, def_id, item["tab"], item["amount_cell"])
            if amount_kind != "number" or amount is None:
                unresolved.append("amount_missing")
                continue
            if name not in roster:
                unresolved.append("name_not_on_roster")
                continue
            lines.append({"name": name, "amount": int(amount) if float(amount).is_integer() else round(float(amount), 4)})
    finally:
        conn.close()

    if unresolved:
        _restore(guild, db_path, actor, before, applied)
        return {"ok": False, "reason": "unresolved", "unresolved": sorted(set(unresolved)), "lines": []}
    return {"ok": True, "reason": "", "unresolved": [], "lines": lines}


def _restore(guild: str, db_path: Path, actor: str, before: dict, applied: list[tuple[str, str]]) -> None:
    """Put the old values back, newest write first (the log keeps each step)."""
    for tab, cell in reversed(applied):
        kind, num, txt = before[(tab, cell)]
        cr.cmd_set(guild, db_path, actor, tab, cell, None, encoded=(kind, num, txt))
