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
            if not float(amount).is_integer():
                # Money is whole minor units; a fractional share is the sheet's rounding to decide, not ours.
                unresolved.append("amount_not_integer")
                continue
            lines.append({"name": name, "amount": int(amount)})
    finally:
        conn.close()

    if unresolved:
        _restore(guild, db_path, actor, before, applied)
        return {"ok": False, "reason": "unresolved", "unresolved": sorted(set(unresolved)), "lines": []}
    # The restore token: the values the record replaced, so a rejected draft can put them back.
    restore = [{"tab": tab, "cell": cell, "kind": before[(tab, cell)][0], "num": before[(tab, cell)][1], "txt": before[(tab, cell)][2]}
               for tab, cell in applied]
    return {"ok": True, "reason": "", "unresolved": [], "lines": lines, "restore": restore}


def _restore(guild: str, db_path: Path, actor: str, before: dict, applied: list[tuple[str, str]]) -> None:
    """Put the old values back, newest write first (the log keeps each step)."""
    items = [{"tab": tab, "cell": cell, "encoded": before[(tab, cell)]} for tab, cell in reversed(applied)]
    if items:
        cr.cmd_set_many(guild, db_path, actor, items)  # one recompute for all of them (the same end state)


# ---- CLI (B1b wiring): the face calls `apply` with a folder, a layout, a record and the roster. ----
# The layout is the guild's confirmed record layout (agent review decides it; here it is synthetic).

def _cli_apply(args) -> int:
    import json as _json
    from pathlib import Path as _Path

    pipeline = _Path(args.pipeline)
    db = pipeline / args.folder / "calc.sqlite"
    if not db.exists():
        print(_json.dumps({"ok": False, "reason": "unresolved", "unresolved": ["no_calc_store"], "lines": []}))
        return 0
    layout = _json.loads(_Path(args.layout).read_text(encoding="utf-8"))
    record = _json.loads(args.record)
    roster = _json.loads(args.roster)
    result = apply_record(args.folder, db, args.actor, layout, record, roster)
    print(_json.dumps(result, ensure_ascii=False))
    return 0


def _cli_restore(args) -> int:
    import json as _json
    from pathlib import Path as _Path

    db = _Path(args.pipeline) / args.folder / "calc.sqlite"
    if not db.exists():
        print(_json.dumps({"ok": False, "reason": "unresolved", "unresolved": ["no_calc_store"]}))
        return 0
    items = _json.loads(args.restore)
    before = {(item["tab"], item["cell"]): (item["kind"], item["num"], item["txt"]) for item in items}
    applied = [(item["tab"], item["cell"]) for item in items]
    _restore(args.folder, db, args.actor, before, applied)
    print(_json.dumps({"ok": True, "restored": len(applied)}))
    return 0


def make_demo(pipeline: Path, folder: str, names: list[str]) -> Path:
    """A synthetic calc folder for demos and tests: one sheet, one row per member name, a budget cell,
    a count and a share per row. Real folders stay under var/; this writes only under the given pipeline."""
    import json as _json
    from product.service import calc_runtime as _cr
    from product.service.test_sheet_inventory import write_xlsx as _write

    base = pipeline / folder
    base.mkdir(parents=True, exist_ok=True)
    count = min(len(names), 3)
    cells = [{"r": "A1", "f": f"SUM(B2:B{len(names) + 1})", "v": str(count)}, {"r": "C1", "v": "120"}]
    for index, name in enumerate(names):
        row = index + 2
        mark = 1 if index < count else 0
        share = 40 if mark else 0
        cells.append({"r": f"A{row}", "v": name})
        cells.append({"r": f"B{row}", "v": str(mark)})
        cells.append({"r": f"D{row}", "f": f"B{row}*$C$1/$A$1", "v": str(share)})
    xlsx = base / "synthetic.xlsx"
    _write(xlsx, [{"name": "Synth", "cells": cells}])
    _cr.cmd_load("zeus", folder, base / "calc.sqlite", xlsx)
    layout = {
        "writes": [{"field": "budget", "tab": "Synth", "cell": "C1"}]
        + [{"field": f"mark:{name}", "tab": "Synth", "cell": f"B{index + 2}"} for index, name in enumerate(names)],
        "amounts": [
            {"tab": "Synth", "name_cell": f"A{index + 2}", "amount_cell": f"D{index + 2}"} for index, _ in enumerate(names)
        ],
    }
    (base / "record_layout.json").write_text(_json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
    return base


if __name__ == "__main__":
    import argparse as _argparse
    import sys as _sys

    parser = _argparse.ArgumentParser(description="Record one reward into the guild's sheet calc (B1b).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    apply_p = sub.add_parser("apply")
    apply_p.add_argument("--pipeline", required=True)
    apply_p.add_argument("--folder", required=True)
    apply_p.add_argument("--layout", required=True)
    apply_p.add_argument("--record", required=True)
    apply_p.add_argument("--roster", required=True)
    apply_p.add_argument("--actor", required=True)
    restore_p = sub.add_parser("restore")
    restore_p.add_argument("--pipeline", required=True)
    restore_p.add_argument("--folder", required=True)
    restore_p.add_argument("--actor", required=True)
    restore_p.add_argument("--restore", required=True, help="JSON list from apply: the values to put back")
    demo_p = sub.add_parser("make-demo")
    demo_p.add_argument("--pipeline", required=True)
    demo_p.add_argument("--folder", required=True)
    demo_p.add_argument("--names", required=True, help="JSON list of synthetic member names")
    args = parser.parse_args()
    if args.cmd == "apply":
        _sys.exit(_cli_apply(args))
    if args.cmd == "restore":
        _sys.exit(_cli_restore(args))
    make_demo(Path(args.pipeline), args.folder, __import__("json").loads(args.names))
    print("demo ok")
