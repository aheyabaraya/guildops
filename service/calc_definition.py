"""Extract a value-free calc definition from a workbook. Counts and addresses only."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from service.formula.workbook import (
    ENGINE_VERSION,
    build_calc_definition,
    dumps_definition,
    load_prepared,
)
from service.sheet_fidelity import FidelityError, compute_workbook
from service.sheet_inventory import GAMES, InventoryError, inventory_workbook

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "var" / "calc-definition.json"


class CalcDefinitionError(Exception):
    """Sized or format failure for one workbook."""


def _roles_and_placement(path: Path, game: str) -> tuple[dict[str, str], dict]:
    try:
        inv = inventory_workbook(path, game, 1)
    except InventoryError as exc:
        raise CalcDefinitionError(str(exc)) from exc
    roles = {}
    placements = {}
    for tab in inv.get("tabs") or []:
        name = tab.get("name") or ""
        roles[name] = tab.get("calc_role") or "none"
        placements[name] = tab.get("placement")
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
    roles, placements = _roles_and_placement(path, game)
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
    parser = argparse.ArgumentParser(prog="service.calc_definition")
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
