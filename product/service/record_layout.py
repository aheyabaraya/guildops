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

Derived rate (a proposal, only where the sheet proves it): a `rate_rows` group whose number written inside the formula
was shown to be `trunc(total x (1 - cut) / sum of the values)` carries `derived` in the layout. A record with a `total`
(the sale total) for such a group does not write the formula number by hand: this module computes it, writes it to the
input cell the approved lift made for it (the same path `/policy/lift` gives), and the engine gives the shares. `cut`
is the policy's own ratio (`distribution_policy.json`, group `cut`, changed only through `/policy/apply`). The record is
the whole event: value cells of the group the record does not name are put to 0 (undone with the rest on a refusal).
A group the sheet does not explain refuses a `total` (`rate_unexplained`); nothing is split equally in its place.
"""

from __future__ import annotations

import json
import math
import sqlite3
import threading
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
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
    has_total = "total" in clean
    total = clean.pop("total", None) if layout.get("groups") is not None else None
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
    meta = {"group": chosen["id"], "shape": chosen["shape"], "content": chosen.get("content", ""), "totals": chosen.get("totals") or []}
    if has_total:
        meta.update(has_total=True, total=total, derived=chosen.get("derived"))
    return flat, clean, meta


def rate_from_total(total, cut, value_sum, digits: int, rounding: str = "trunc") -> Decimal:
    """The number a sheet writes inside its formula when it is worked out from a sale total:
    `total x (1 - cut) / value_sum`, cut to `digits` decimals the way the sheet cuts it (`trunc` or `round`).
    Decimal arithmetic, so the same inputs give the same digits everywhere (ax-agent proves it on the sheet, this module uses it)."""
    t, r, v = Decimal(str(total)), Decimal(str(cut)), Decimal(str(value_sum))
    if v <= 0:
        raise ValueError("value_sum")
    quantum = Decimal(1).scaleb(-int(digits))
    return (t * (Decimal(1) - r) / v).quantize(quantum, rounding=ROUND_DOWN if rounding == "trunc" else ROUND_HALF_UP)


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
    if "total" in clean:  # an older flat layout has no group to hold a rate
        return _fail(["layout_field"])
    with _lock_for(pipeline, guild):
        if meta.get("has_total"):
            return _apply_derived(pipeline, guild, db, actor, flat, clean, meta, roster)
        return _apply_locked(guild, db, actor, flat, clean, meta, roster)


def _read_lines(conn: sqlite3.Connection, def_id: int, amounts: list[dict], names_ok: set) -> tuple[list[dict], list[str]]:
    """What the engine gave for the rows a record names: (lines, problems). Nobody is dropped quietly."""
    lines, problems = [], []
    for item in amounts:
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
    return lines, problems


def _read_totals(conn: sqlite3.Connection, def_id: int, meta: dict) -> list[dict]:
    totals = []
    for item in meta.get("totals") or []:
        kind, num, _txt = record_calc._cell(conn, def_id, item["tab"], item["cell"])
        if kind == "number" and num is not None:
            totals.append({"label": item["label"], "amount": _number(num)})
    return totals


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

    todo = [item for item in writes if item["field"] in clean]
    try:
        if todo:
            cr.cmd_set_many(guild, db, actor, [{"tab": i["tab"], "cell": i["cell"], "raw_value": record_calc._raw(clean[i["field"]])} for i in todo])
        applied.extend((i["tab"], i["cell"]) for i in todo)
    except cr.CalcRuntimeError as exc:  # all or nothing: a refused set wrote no cell
        return _fail([str(exc)])

    conn = sqlite3.connect(str(db))
    try:
        def_id = record_calc._definition_id(conn, guild)
        lines, problems = _read_lines(conn, def_id, flat.get("amounts") or [], set(roster))
        total_amount = sum(float(line["amount"]) for line in lines)
        remainder = None
        if "budget" in clean:
            budget = float(clean["budget"])
            if total_amount > budget + TOLERANCE:
                problems.append("sum_mismatch")
            else:
                remainder = _number(budget - total_amount)
        totals, sum_check = _read_totals(conn, def_id, meta), None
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


def _bad_number(value, *, positive: bool) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return True
    return value <= 0 if positive else value < 0


def _policy_ratios(pipeline: Path, guild: str) -> list[dict]:
    path = Path(pipeline) / guild / "distribution_policy.json"
    if not path.is_file():
        raise LayoutError("no_policy")
    try:
        return list(json.loads(path.read_text(encoding="utf-8")).get("ratios") or [])
    except (OSError, ValueError) as exc:
        raise LayoutError("no_policy") from exc


def _apply_derived(pipeline: Path, guild: str, db: Path, actor: str, flat: dict, clean: dict, meta: dict, roster: list[str]) -> dict:
    """A record with a sale `total` for a group whose formula number the sheet explains (`derived`). Refusals write nothing."""
    derived = meta.get("derived")
    if meta.get("shape") != "rate_rows":
        return _fail(["total_not_accepted"])
    if not isinstance(derived, dict) or derived.get("status") != "proven":
        return _fail(["rate_unexplained"])
    total = meta.get("total")
    writes = flat.get("writes") or []
    fields = {item.get("field") for item in writes}
    if set(clean) - fields or any(not str(field).startswith("value:") for field in clean):
        return _fail(["layout_field"])
    if _bad_number(total, positive=True):
        return _fail(["bad_total"])
    if any(_bad_number(value, positive=False) for value in clean.values()):
        return _fail(["bad_value"])
    if not clean or sum(Decimal(str(value)) for value in clean.values()) <= 0:
        return _fail(["value_sum_zero"])
    try:
        ratios = _policy_ratios(pipeline, guild)
    except LayoutError as exc:
        return _fail([str(exc)])
    cut = next((r for r in ratios if r.get("key") == derived.get("cut_key") and r.get("group") == "cut"), None)
    if cut is None:
        return _fail(["no_cut"])
    try:
        cut_value = Decimal(str(cut["value"]))
    except (InvalidOperation, KeyError):
        return _fail(["bad_cut"])
    if not Decimal(0) <= cut_value < Decimal(1):
        return _fail(["bad_cut"])
    lifted = next(
        (r for r in ratios
         if (r.get("source") or {}).get("kind") == "input_cell" and r.get("lifted")
         and (r["source"].get("family"), r["source"].get("position")) == (derived.get("family"), derived.get("position"))),
        None,
    )
    if lifted is None:
        return _fail(["rate_not_lifted"])  # the number inside the formula has no input cell yet: a person approves the lift first
    value_sum = sum(Decimal(str(value)) for value in clean.values())
    rate = rate_from_total(total, cut_value, value_sum, int(derived["digits"]), derived["rounding"])
    if rate <= 0:
        return _fail(["rate_zero"])
    tab = writes[0]["tab"]
    rate_cell = lifted["source"]["cell"]
    conn = sqlite3.connect(str(db))
    try:
        def_id = record_calc._definition_id(conn, guild)
        before = {(item["tab"], item["cell"]): record_calc._cell(conn, def_id, item["tab"], item["cell"]) for item in writes}
        before[(tab, rate_cell)] = record_calc._cell(conn, def_id, tab, rate_cell)
    finally:
        conn.close()
    applied: list[tuple[str, str]] = []

    def undo() -> None:
        record_calc._restore(guild, db, actor, before, applied)

    steps = [{"tab": tab, "cell": rate_cell, "raw_value": record_calc._raw(rate)}]
    for item in writes:
        key = (item["tab"], item["cell"])
        if item["field"] in clean:
            steps.append({"tab": item["tab"], "cell": item["cell"], "raw_value": record_calc._raw(clean[item["field"]])})
        elif before[key][0] == "number" and before[key][1] not in (0, 0.0, None):
            steps.append({"tab": item["tab"], "cell": item["cell"], "raw_value": "0"})  # the record is the whole event
    try:
        cr.cmd_set_many(guild, db, actor, steps)  # one recompute; all or nothing
    except cr.CalcRuntimeError as exc:
        return _fail([str(exc)])
    applied.extend((step["tab"], step["cell"]) for step in steps)
    conn = sqlite3.connect(str(db))
    try:
        def_id = record_calc._definition_id(conn, guild)
        lines, problems = _read_lines(conn, def_id, flat.get("amounts") or [], set(roster))
        totals = _read_totals(conn, def_id, meta)
    finally:
        conn.close()
    pool = Decimal(str(total)) * (Decimal(1) - cut_value)
    remainder = pool - sum(Decimal(str(line["amount"])) for line in lines)
    if remainder < -Decimal(str(TOLERANCE)):
        problems.append("sum_mismatch")
    if problems:
        undo()
        return _fail(problems)
    restore_items = [{"tab": t, "cell": c, "kind": before[(t, c)][0], "num": before[(t, c)][1], "txt": before[(t, c)][2]} for t, c in applied]
    return {
        "ok": True, "reason": "", "unresolved": [], "lines": lines, "totals": totals, "restore": restore_items,
        "group": meta["group"], "shape": meta["shape"], "remainder": _number(float(remainder)),
        "derived": {"total": _number(total), "cut_pct": cut.get("pct"), "pool": _number(float(pool)), "rate": float(rate)},
    }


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
