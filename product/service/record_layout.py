"""Choose the group of a guild's record layout for one new record, and apply it (B1b, engine path).

The layout comes from ax-agent (`record_layout.json`: groups, one per tab and amount column; see
`ax-agent/pipeline/record_layout.py`). A record may name its `group` (which week's tab) and/or its `content`
(boss, siege, ...). The group is the named one; else the only group of that content; else the layout's
`default_group`; else the record is unresolved (`group_ambiguous`): nothing is written and no equal split takes its
place. Money is computed by the sheet's own formulas in the engine, never here.

This is a separate path next to `record_calc.apply_record` (which stays as it is). Differences:
* The names come from the layout (`amounts[].name`), because the calc store keeps only the inputs a formula reads and a
  name column is not one of them. Names are never written into the sheet, so there is nothing of them to undo.
* A row with an amount but no name is not dropped quietly: the record is unresolved (`name_missing`).
* `budget_marks`: the shares must not add up to more than the budget (`sum_mismatch`); what is left is returned as
  `remainder` (the guild's, never split among members).
* The whole record (write, read, undo) runs under one lock per guild, so two requests cannot interleave on the same
  sqlite store. One server process is enough for that lock.
* `rate_rows` returns only the rows the record writes. When the group has a SUM cell, `sum_check` says whether the
  group's rows add up to it (information, not a gate: a sheet's SUM may cover more rows than the layout holds).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from product.service import calc_runtime as cr
from product.service import record_calc
from product.service.formula.values import parse_a1

META = ("group", "content")
LAYOUT_FILE = "record_layout.json"
TOLERANCE = 1e-6

_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


class LayoutError(ValueError):
    pass


def _lock_for(pipeline: Path, guild: str) -> threading.Lock:
    key = f"{Path(pipeline).resolve()}::{guild}"
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def load(pipeline: Path, guild: str) -> dict:
    path = Path(pipeline) / guild / LAYOUT_FILE
    if not path.is_file():
        raise LayoutError("no_layout")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LayoutError("bad_layout") from exc


def resolve(layout: dict, record: dict) -> tuple[dict, dict, dict]:
    """(flat layout, record without the selector keys, the chosen group's meta). Raises LayoutError(reason)."""
    clean = {key: value for key, value in record.items() if key not in META}
    groups = layout.get("groups")
    if groups is None:  # an older flat layout
        return layout, clean, {}
    wanted = record.get("group")
    content = record.get("content")
    if wanted:
        chosen = next((g for g in groups if g["id"] == wanted), None)
        if chosen is None:
            raise LayoutError("group_unknown")
    else:
        matches = [g for g in groups if g.get("content") == content] if content else []
        if len(matches) == 1:
            chosen = matches[0]
        elif matches:
            raise LayoutError("group_ambiguous")
        elif layout.get("default_group"):
            chosen = next(g for g in groups if g["id"] == layout["default_group"])
        else:
            raise LayoutError("group_ambiguous")
    amounts = chosen["amounts"]
    if chosen["shape"] == "rate_rows":
        amounts = [item for item in amounts if f"value:{item['name']}" in clean]
    flat = {"writes": chosen["writes"], "amounts": amounts, "all_amounts": chosen["amounts"]}
    return flat, clean, {"group": chosen["id"], "shape": chosen["shape"], "content": chosen.get("content", ""), "totals": chosen.get("totals") or []}


def _number(value):
    return int(value) if float(value).is_integer() else round(float(value), 4)


def _fail(reasons: list[str]) -> dict:
    return {"ok": False, "reason": "unresolved", "unresolved": sorted(set(reasons)), "lines": []}


def apply(pipeline: Path, guild: str, actor: str, record: dict, roster: list[str]) -> dict:
    """One record into the guild's calc store. Unresolved (no store, no layout, group not chosen, unknown field, name off the
    roster or missing, an amount the sheet could not give, shares above the budget) writes nothing."""
    pipeline = Path(pipeline)
    db = pipeline / guild / "calc.sqlite"
    if not db.is_file():
        return _fail(["no_calc_store"])
    try:
        layout = load(pipeline, guild)
        flat, clean, meta = resolve(layout, record)
    except LayoutError as exc:
        return _fail([str(exc)])
    with _lock_for(pipeline, guild):
        return _apply_locked(guild, db, actor, flat, clean, meta, roster)


def _apply_locked(guild: str, db: Path, actor: str, flat: dict, clean: dict, meta: dict, roster: list[str]) -> dict:
    writes = flat.get("writes") or []
    fields = {item.get("field") for item in writes}
    if set(clean) - fields or any(not isinstance(item, dict) or not item.get("tab") or not item.get("cell") for item in writes):
        return _fail(["layout_field"])
    conn = sqlite3.connect(str(db))
    try:
        def_id = record_calc._definition_id(conn, guild)
        before = {(item["tab"], item["cell"]): record_calc._cell(conn, def_id, item["tab"], item["cell"]) for item in writes if item["field"] in clean}
    finally:
        conn.close()
    applied: list[tuple[str, str]] = []

    def undo() -> None:
        record_calc._restore(guild, db, actor, before, applied)

    try:
        for item in writes:
            if item["field"] in clean:
                cr.cmd_set(guild, db, actor, item["tab"], item["cell"], record_calc._raw(clean[item["field"]]))
                applied.append((item["tab"], item["cell"]))
    except cr.CalcRuntimeError as exc:
        undo()
        return _fail([str(exc)])

    conn = sqlite3.connect(str(db))
    try:
        def_id = record_calc._definition_id(conn, guild)
        names_ok = set(roster)
        lines, problems = [], []
        for item in flat.get("amounts") or []:
            kind, amount, _ = record_calc._cell(conn, def_id, item["tab"], item["amount_cell"])
            name = str(item.get("name") or "")
            if not name and item.get("name_cell"):
                n_kind, _n, n_txt = record_calc._cell(conn, def_id, item["tab"], item["name_cell"])
                name = n_txt if n_kind == "text" and n_txt else ""
            if kind != "number" or amount is None:
                if name:
                    problems.append("amount_missing")
                continue
            if not name:
                problems.append("name_missing")  # an amount with nobody to give it to is never dropped quietly
                continue
            if name not in names_ok:
                problems.append("name_not_on_roster")
                continue
            lines.append({"name": name, "amount": _number(amount)})
        total_amount = sum(float(line["amount"]) for line in lines)
        remainder = None
        if "budget" in clean:
            budget = float(clean["budget"])
            if total_amount > budget + TOLERANCE:
                problems.append("sum_mismatch")
            else:
                remainder = _number(budget - total_amount)
        totals, sum_check = [], None
        for item in meta.get("totals") or []:
            kind, num, _txt = record_calc._cell(conn, def_id, item["tab"], item["cell"])
            if kind == "number" and num is not None:
                totals.append({"label": item["label"], "amount": _number(num)})
        if totals and flat.get("all_amounts") and "budget" not in clean:
            rows = 0.0
            for item in flat["all_amounts"]:
                kind, amount, _ = record_calc._cell(conn, def_id, item["tab"], item["amount_cell"])
                if kind == "number" and amount is not None:
                    rows += float(amount)
            sum_check = {"rows_sum": _number(rows), "total": totals[0]["amount"], "equal": abs(rows - float(totals[0]["amount"])) <= max(TOLERANCE, 1e-9 * abs(rows))}
    finally:
        conn.close()
    if problems:
        undo()
        return _fail(problems)
    restore = [{"tab": tab, "cell": cell, "kind": before[(tab, cell)][0], "num": before[(tab, cell)][1], "txt": before[(tab, cell)][2]} for tab, cell in applied]
    out = {"ok": True, "reason": "", "unresolved": [], "lines": lines, "totals": totals, "restore": restore}
    if meta:
        out["group"], out["shape"] = meta["group"], meta["shape"]
    if remainder is not None:
        out["remainder"] = remainder
    if sum_check is not None:
        out["sum_check"] = sum_check
    return out


def restore(pipeline: Path, guild: str, actor: str, items: list[dict]) -> int:
    """Put back what a record replaced (a rejected draft): the `restore` list `apply` returned. Under the same lock."""
    pipeline = Path(pipeline)
    db = pipeline / guild / "calc.sqlite"
    if not db.is_file():
        raise cr.CalcRuntimeError("no_calc_store")
    before = {(item["tab"], item["cell"]): (item["kind"], item["num"], item["txt"]) for item in items}
    applied = [(item["tab"], item["cell"]) for item in items]
    with _lock_for(pipeline, guild):
        record_calc._restore(guild, db, actor, before, applied)
    return len(applied)
