"""Load, confirm, incrementally recompute, and verify stored sheet calculations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from product.service.calc_definition import CalcDefinitionError, _roles_and_placement
from product.service.calc_store import (
    DEFAULT_DB,
    confirm_definition,
    connect,
    current_definition,
    definition_by_hash,
    get_input,
    insert_formulas,
    insert_inputs,
    insert_results,
    insert_rules,
    list_formulas,
    list_inputs,
    list_results,
    log_input_change,
    replace_definition,
    update_result_value,
    upsert_input,
)
from product.service.formula.workbook import (
    build_calc_definition,
    cell_family_map,
    decode_value,
    dependents_of_input,
    dumps_definition,
    encode_value,
    formula_text_for_store,
    is_protected_cell,
    load_prepared,
    parse_set_value,
    reconstruct_prepared,
    stored_formula_kind,
    values_match,
)
from product.service.formula.values import BLANK, a1, parse_a1
from product.service.sheet_fidelity import FidelityError, compute_workbook
from product.service.sheet_inventory import GAMES

ROOT = Path(__file__).resolve().parents[2]


class CalcRuntimeError(Exception):
    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def _load_json(row) -> dict:
    return json.loads(row["definition_json"])


def build_definition(game: str, xlsx: Path, loaded: tuple[dict, list[dict]] | None = None) -> dict:
    """Reads the workbook once, computes it, and builds the calc definition. Nothing is stored.
    loaded = (raw, prepared) from an earlier load_prepared of the same file, not changed since (the graph's
    evidence node reads it; reading 57 MB of sheet XML again cost minutes on a real book, 2026-12-01)."""
    if loaded is not None:
        raw, prepared = loaded
    else:
        try:
            raw, prepared = load_prepared(xlsx)
        except FidelityError as exc:
            raise CalcRuntimeError(str(exc)) from exc
    dialect = raw.get("dialect") or "excel"
    computed = compute_workbook(prepared, dialect)
    try:
        roles, placements = _roles_and_placement(prepared, game)
    except CalcDefinitionError as exc:
        raise CalcRuntimeError(str(exc)) from exc
    definition = build_calc_definition(raw, prepared, computed, game, roles, placements)
    return {"raw": raw, "prepared": prepared, "computed": computed, "definition": definition, "dialect": dialect}


def cmd_register(guild: str, db_path: Path, definition: dict) -> int:
    """Stores the definition only (structure, no cells). Cells go in after the classification (D91)."""
    conn = connect(db_path)
    try:
        def_id = replace_definition(conn, guild, definition["definition_hash"], dumps_definition(definition))
        conn.commit()
    finally:
        conn.close()
    return def_id


def cmd_load_plan(guild: str, db_path: Path, definition_hash: str, rows: dict) -> dict:
    """Stores what the service plan keeps: family rules, exception formulas, read inputs, results."""
    from product.service.calc_store import count_rows

    conn = connect(db_path)
    try:
        row = definition_by_hash(conn, guild, definition_hash)
        if row is None:
            raise CalcRuntimeError("hash_mismatch")
        def_id = int(row["id"])
        for table in ("calc_formulas", "calc_rules", "calc_inputs", "calc_results"):
            conn.execute(f"DELETE FROM {table} WHERE definition_id = ?", (def_id,))
        insert_rules(conn, def_id, [(def_id, *item) for item in rows["rules"]])
        insert_formulas(conn, def_id, [(def_id, *item) for item in rows["formulas"]])
        insert_inputs(conn, def_id, [(def_id, *item) for item in rows["inputs"]])
        insert_results(conn, def_id, [(def_id, *item) for item in rows["results"]])
        conn.commit()
        return count_rows(conn, def_id)
    finally:
        conn.close()


def cmd_load(game: str, guild: str, db_path: Path, xlsx: Path) -> str:
    """Every cell of the workbook. Synthetic engine tests only; the ax-agent pipeline stores the
    service plan instead (cmd_register + cmd_load_plan, D91)."""
    try:
        raw, prepared = load_prepared(xlsx)
    except FidelityError as exc:
        raise CalcRuntimeError(str(exc)) from exc
    dialect = raw.get("dialect") or "excel"
    computed = compute_workbook(prepared, dialect)
    try:
        roles, placements = _roles_and_placement(prepared, game)
    except CalcDefinitionError as exc:
        raise CalcRuntimeError(str(exc)) from exc
    definition = build_calc_definition(raw, prepared, computed, game, roles, placements)
    work_by_key = computed.get("work_by_key") or {}
    status_map = computed.get("status") or {}
    computed_values = computed.get("computed") or {}
    fam_map = cell_family_map(definition)
    formulas_rows = []
    for tab in prepared:
        sheet = tab["name"]
        for addr, info in tab["work"].items():
            item = info["item"]
            family_id = fam_map.get((sheet, item["addr"])) or ""
            formulas_rows.append(
                (
                    sheet,
                    item["addr"],
                    family_id,
                    formula_text_for_store(info),
                    item.get("array_ref") or "",
                    stored_formula_kind(info),
                )
            )
    input_rows = []
    for tab in prepared:
        sheet = tab["name"]
        for (col, row), value in tab["inputs"].items():
            kind, num, txt = encode_value(value)
            if kind == "blank":
                continue
            input_rows.append((sheet, row, col, kind, num, txt))
    result_rows = []
    verified = 0
    blocked = 0
    for key, (_tab, info) in work_by_key.items():
        sheet, col, row = key
        value = computed_values.get(key)
        kind, num, txt = encode_value(value)
        st = status_map.get(key, "unsupported")
        if st in {"match", "spill_of"}:
            verified += 1
        if st in {"mismatch", "unsupported", "uncomparable"}:
            blocked += 1
        result_rows.append((sheet, row, col, kind, num, txt, st))
    conn = connect(db_path)
    try:
        def_id = replace_definition(
            conn, guild, definition["definition_hash"], dumps_definition(definition)
        )
        insert_formulas(conn, def_id, [(def_id, *row) for row in formulas_rows])
        insert_inputs(conn, def_id, [(def_id, *row) for row in input_rows])
        insert_results(conn, def_id, [(def_id, *row) for row in result_rows])
        conn.commit()
    finally:
        conn.close()
    tabs = definition.get("tabs") or []
    adoptable = sum(1 for tab in tabs if tab.get("adoptable"))
    return (
        f"results {len(result_rows)}, verified {verified}, blocked {blocked}, "
        f"adoptable_tabs {adoptable}/{len(tabs)}\n"
    )


def cmd_confirm(guild: str, db_path: Path, digest: str, actor: str, binding_path: Path | None = None) -> str:
    from product.service.triage import bind_definition, has_unresolved

    conn = connect(db_path)
    try:
        row = definition_by_hash(conn, guild, digest)
        if row is None:
            raise CalcRuntimeError("hash_mismatch")
        if binding_path is not None:
            binding = json.loads(Path(binding_path).read_text(encoding="utf-8"))
        else:
            binding = bind_definition(_load_json(row))
        if has_unresolved(binding):
            raise CalcRuntimeError("unresolved_items")
        ok = confirm_definition(conn, guild, digest, actor)
        conn.commit()
    finally:
        conn.close()
    if not ok:
        raise CalcRuntimeError("hash_mismatch")
    return "confirmed 1\n"


def _preset_from_store(results: list[dict]) -> dict:
    preset = {}
    for item in results:
        key = (item["tab"], int(item["col"]), int(item["row"]))
        value = decode_value(item.get("kind"), item.get("num"), item.get("txt"))
        preset[key] = {"value": value, "status": item.get("status") or "unsupported"}
    return preset


def _apply_input_list(inputs: list[dict], tab: str, row: int, col: int, kind: str, num, txt) -> list[dict]:
    found = False
    out = []
    for item in inputs:
        if item["tab"] == tab and int(item["row"]) == row and int(item["col"]) == col:
            found = True
            if kind == "blank":
                continue
            item = dict(item)
            item["kind"] = kind
            item["num"] = num
            item["txt"] = txt
        out.append(item)
    if not found and kind != "blank":
        out.append(
            {
                "tab": tab,
                "row": row,
                "col": col,
                "kind": kind,
                "num": num,
                "txt": txt,
            }
        )
    return out


def cmd_set(
    guild: str,
    db_path: Path,
    actor: str,
    tab: str,
    cell: str,
    raw_value: str | None,
    clear: bool = False,
    encoded: tuple | None = None,
) -> str:
    """encoded=(kind, num, txt) writes an already stored value as is (no text parsing)."""
    return cmd_set_many(guild, db_path, actor, [{"tab": tab, "cell": cell, "raw_value": raw_value, "clear": clear, "encoded": encoded}])


def cmd_set_many(guild: str, db_path: Path, actor: str, items: list[dict]) -> str:
    """Several input changes as one step: each item is {tab, cell, raw_value?, clear?, encoded?} as `cmd_set` takes them.
    The end state is the one the same changes made one after another give, but the workbook is rebuilt and the affected
    cells are computed once, which is what costs time on a real sheet. All or nothing: a refused item changes nothing."""
    if not items:
        raise CalcRuntimeError("no_change")
    parsed = []
    for item in items:
        loc = parse_a1(item["cell"])
        if loc is None:
            raise CalcRuntimeError("bad_cell")
        parsed.append((item, loc[0], loc[1]))
    conn = connect(db_path)
    try:
        current = current_definition(conn, guild)
        if current is None:
            raise CalcRuntimeError("missing_definition")
        def_id = int(current["id"])
        definition = _load_json(current)
        tab_names = {entry["name"] for entry in definition.get("tabs") or []}
        formulas = list_formulas(conn, def_id)
        inputs = list_inputs(conn, def_id)
        steps = []
        for item, col, row in parsed:
            tab = item["tab"]
            if tab not in tab_names:
                raise CalcRuntimeError("unknown_tab")
            if is_protected_cell(formulas, tab, col, row):
                raise CalcRuntimeError("not_input")
            existing = get_input(conn, def_id, tab, row, col)
            if item.get("encoded") is not None:
                new_kind, new_num, new_txt = item["encoded"]
            elif item.get("clear"):
                new_kind, new_num, new_txt = encode_value(BLANK)
            else:
                raw_value = item.get("raw_value")
                new_kind, new_num, new_txt = encode_value(parse_set_value("" if raw_value is None else raw_value))
            old = (existing["kind"], existing["num"], existing["txt"]) if existing is not None else ("blank", None, None)
            inputs = _apply_input_list(inputs, tab, row, col, new_kind, new_num, new_txt)
            steps.append((tab, row, col, existing, old, (new_kind, new_num, new_txt)))
        results = list_results(conn, def_id)
        prepared = reconstruct_prepared(definition, formulas, inputs)
        dialect = ((definition.get("workbook") or {}).get("dialect")) or "excel"
        affected: set = set()
        for tab, row, col, existing, _old, _new in steps:
            reaches = dependents_of_input(prepared, tab, col, row)
            if existing is None and not reaches:
                raise CalcRuntimeError("not_calc_input")
            affected |= set(reaches)
        preset = _preset_from_store(results)
        recomputed = compute_workbook(
            prepared,
            dialect,
            only_keys=affected,
            preset=preset,
            compare_cache=False,
        )
        values = recomputed.get("computed") or {}
        for tab, row, col, _existing, old, new in steps:
            log_input_change(conn, def_id, tab, row, col, old[0], old[1], old[2], new[0], new[1], new[2], actor)
            upsert_input(conn, def_id, tab, row, col, new[0], new[1], new[2])
        for key in affected:
            sheet, c, r = key
            kind, num, txt = encode_value(values.get(key))
            update_result_value(conn, def_id, sheet, r, c, kind, num, txt)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return f"recomputed {len(affected)}\n"


def cmd_verify(guild: str, db_path: Path) -> tuple[int, str]:
    conn = connect(db_path)
    try:
        current = current_definition(conn, guild)
        if current is None:
            raise CalcRuntimeError("missing_definition")
        def_id = int(current["id"])
        definition = _load_json(current)
        formulas = list_formulas(conn, def_id)
        inputs = list_inputs(conn, def_id)
        results = list_results(conn, def_id)
    finally:
        conn.close()
    return verify_rows(definition, formulas, inputs, results)


def verify_rows(definition: dict, formulas: list[dict], inputs: list[dict], results: list[dict]) -> tuple[int, str]:
    """Chain check on rows in hand: stored results = a full engine recompute from exactly these rows."""
    prepared = reconstruct_prepared(definition, formulas, inputs)
    dialect = ((definition.get("workbook") or {}).get("dialect")) or "excel"
    recomputed = compute_workbook(prepared, dialect, compare_cache=False)
    values = recomputed.get("computed") or {}
    mismatched = []
    stored = {}
    for item in results:
        key = (item["tab"], int(item["col"]), int(item["row"]))
        stored[key] = item
        engine_val = values.get(key)
        if engine_val is None and key not in values:
            # result without a current formula key
            continue
        if not values_match(engine_val, item.get("kind"), item.get("num"), item.get("txt"), item.get("status")):
            mismatched.append(f"{item['tab']}!{a1(int(item['col']), int(item['row']))}")
    for key in values:
        if key not in stored:
            sheet, col, row = key
            mismatched.append(f"{sheet}!{a1(col, row)}")
    adoptable = {tab["name"] for tab in definition.get("tabs") or [] if tab.get("adoptable")}
    blocked_on_adoptable = []
    for item in results:
        if item["tab"] not in adoptable:
            continue
        if item.get("status") in {"mismatch", "unsupported", "uncomparable"}:
            blocked_on_adoptable.append(f"{item['tab']}!{a1(int(item['col']), int(item['row']))}")
    bad = []
    seen = set()
    for addr in mismatched + blocked_on_adoptable:
        if addr not in seen:
            seen.add(addr)
            bad.append(addr)
    if bad:
        shown = ",".join(bad[:50])
        extra = "" if len(bad) <= 50 else f" truncated {len(bad) - 50}"
        return 1, f"verify: FAIL\nmismatched {len(bad)}\ncells: {shown}{extra}\n"
    return 0, "verify: PASS\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="product.service.calc_runtime")
    sub = parser.add_subparsers(dest="cmd", required=True)

    load_p = sub.add_parser("load")
    load_p.add_argument("--game", required=True, choices=list(GAMES))
    load_p.add_argument("--guild", required=True)
    load_p.add_argument("--db", default=str(DEFAULT_DB))
    load_p.add_argument("xlsx")

    confirm_p = sub.add_parser("confirm")
    confirm_p.add_argument("--guild", required=True)
    confirm_p.add_argument("--db", default=str(DEFAULT_DB))
    confirm_p.add_argument("--hash", required=True)
    confirm_p.add_argument("--actor", required=True)
    confirm_p.add_argument("--binding")

    set_p = sub.add_parser("set")
    set_p.add_argument("--guild", required=True)
    set_p.add_argument("--db", default=str(DEFAULT_DB))
    set_p.add_argument("--actor", required=True)
    set_p.add_argument("--tab", required=True)
    set_p.add_argument("--cell", required=True)
    set_group = set_p.add_mutually_exclusive_group(required=True)
    set_group.add_argument("--value")
    set_group.add_argument("--clear", action="store_true")

    verify_p = sub.add_parser("verify")
    verify_p.add_argument("--guild", required=True)
    verify_p.add_argument("--db", default=str(DEFAULT_DB))

    args = parser.parse_args(argv)
    try:
        if args.cmd == "load":
            text = cmd_load(args.game, args.guild, Path(args.db), Path(args.xlsx))
            sys.stdout.write(text)
            return 0
        if args.cmd == "confirm":
            binding = Path(args.binding) if args.binding else None
            text = cmd_confirm(args.guild, Path(args.db), args.hash, args.actor, binding)
            sys.stdout.write(text)
            return 0
        if args.cmd == "set":
            text = cmd_set(
                args.guild,
                Path(args.db),
                args.actor,
                args.tab,
                args.cell,
                args.value,
                clear=bool(args.clear),
            )
            sys.stdout.write(text)
            return 0
        code, text = cmd_verify(args.guild, Path(args.db))
        sys.stdout.write(text)
        return code
    except CalcRuntimeError as exc:
        sys.stderr.write(str(exc) + "\n")
        return exc.code


if __name__ == "__main__":
    raise SystemExit(main())
