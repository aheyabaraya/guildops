"""Extract a value-free calc definition from a workbook. Counts and addresses only."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from product.service.formula.references import collect_read_refs, is_all_sheets
from product.service.formula.values import BLANK, is_number, resolve_sheet_name
from product.service.formula.workbook import (
    ENGINE_VERSION,
    build_calc_definition,
    dumps_definition,
    load_prepared,
)
from product.service.sheet_fidelity import FidelityError, compute_workbook
from product.service.sheet_inventory import GAMES, _ax, _placement

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "var" / "calc-definition.json"


class CalcDefinitionError(Exception):
    """Sized or format failure for one workbook."""


def _roles_and_placement(prepared: list[dict], game: str) -> tuple[dict[str, str], dict]:
    names = [tab["name"] for tab in prepared]
    known = set(names)
    structure_tabs = []
    edges = []
    seen_edge = set()
    for tab in prepared:
        formula_cells = 0
        literal_cells = 0
        numeric_cells = 0
        for item in (tab.get("cells") or {}).values():
            has_formula = bool(item.get("has_formula"))
            cache = item.get("cache")
            has_value = bool(item.get("has_cache")) and cache is not None and cache is not BLANK and cache != ""
            if has_formula:
                formula_cells += 1
            elif has_value:
                literal_cells += 1
            if has_value and is_number(cache):
                numeric_cells += 1
        sheet = tab["name"]
        for info in (tab.get("work") or {}).values():
            ast = info.get("ast")
            if ast is None:
                continue
            for ref in collect_read_refs(ast):
                if not ref.sheet or is_all_sheets(ref):
                    continue
                resolved = resolve_sheet_name(ref.sheet, known)
                if resolved and resolved != sheet:
                    key = (sheet, resolved)
                    if key not in seen_edge:
                        seen_edge.add(key)
                        edges.append({"from": sheet, "to": resolved})
        structure_tabs.append(
            {
                "name": sheet,
                "formula_cells": formula_cells,
                "literal_cells": literal_cells,
                "numeric_cells": numeric_cells,
                "flags": [],
            }
        )
    try:
        roles_list = _ax("calc_graph").classify_from_structure(
            {"tabs": structure_tabs, "edges": edges}
        )
    except Exception as exc:
        raise CalcDefinitionError("calc role failed: 1") from exc
    roles = {row.get("tab"): row.get("calc_role") or "none" for row in roles_list}
    placements = {tab["name"]: _placement(game, tab["name"]) for tab in prepared}
    return roles, placements


def calc_definition_for(path: Path, game: str) -> dict:
    if not path.is_file():
        raise CalcDefinitionError("missing workbook: 1")
    try:
        raw, prepared = load_prepared(path)
    except FidelityError as exc:
        raise CalcDefinitionError(str(exc)) from exc
    dialect = raw.get("dialect") or "excel"
    computed = compute_workbook(prepared, dialect)
    roles, placements = _roles_and_placement(prepared, game)
    return build_calc_definition(raw, prepared, computed, game, roles, placements)


def render_summary(doc: dict, out: Path) -> str:
    tabs = doc.get("tabs") or []
    adoptable = sum(1 for tab in tabs if tab.get("adoptable"))
    families = doc.get("families") or []
    tables = doc.get("reference_tables") or []
    try:
        display = str(out.resolve().relative_to(ROOT))
    except ValueError:
        display = str(out)
    return (
        f"tabs {len(tabs)}, families {len(families)}, reference_tables {len(tables)}, "
        f"adoptable {adoptable}/{len(tabs)}\n"
        f"engine_version {ENGINE_VERSION}\n"
        f"output: {display}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="product.service.calc_definition")
    parser.add_argument("--game", required=True, choices=list(GAMES))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("xlsx")
    args = parser.parse_args(argv)
    path = Path(args.xlsx)
    try:
        doc = calc_definition_for(path, args.game)
    except CalcDefinitionError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps_definition(doc), encoding="utf-8")
    sys.stdout.write(render_summary(doc, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
