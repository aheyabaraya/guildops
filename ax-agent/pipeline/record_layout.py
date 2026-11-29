"""Record layout (proposal): where one new reward record goes into the guild's sheet calc.

B1b writes a record into input cells and reads the shares back from the engine. It needs a layout. The layout is
found by deterministic code from the distribution formulas and the dependency graph, never by a model: a header word
only names a column and never sets a value. Anything the graph cannot settle is dropped with a reason and the guild
gets no layout for it: a record then makes no draft and no equal-split fallback. Amounts are never computed here.

A layout holds groups, one per (tab, amount column). Two shapes cover the sheets seen so far:

* `budget_marks`: the formulas read one absolute budget input and, per row, a participation input (the Zeus-style
  split table). Record fields: `budget`, `mark:<name>` (1/0).
* `rate_rows`: each row reads one value input that a number written inside the formula multiplies (the weekly
  settlement tabs, the trade log). No budget cell. Record field: `value:<name>`.

`totals` are the SUM cells of the same tab (read-only). `content` follows the tab's words (boss, siege, war, points,
other). `default_group` is set only when the guild has one group; with several weekly clone tabs the record names the
group (which week). The layout file holds sheet names, so it is a local run artifact under the pipeline folder, never
committed. `amounts[].name` carries the name because the calc store keeps only the inputs a formula reads.
"""

from __future__ import annotations

import json
from pathlib import Path

from pipeline import policy as policy_mod
from product.service.formula.parser import Ref, collect_refs
from product.service.formula.values import a1
from product.service.formula.workbook import cell_family_map, formula_graph

KIND = "record_layout"
VERSION = "1"
LAYOUT_FILE = "record_layout.json"  # the file the platform and the job server read: <pipeline>/<guild>/record_layout.json
PROPOSAL_FILE = "record_layout_proposal.json"  # written when no group could be settled (never read by the face)


def content_of(tab_name: str) -> str:
    n = tab_name.replace(" ", "")
    if "보탐" in n or "보스" in n:
        return "boss"
    if "공성" in n or "침공" in n:
        return "siege"
    if "쟁" in n:
        return "war"
    if "포인트" in n or "점수" in n:
        return "points"
    return "other"


def _result(guild: str, game: str, groups: list[dict], unresolved: list[dict], default_group: str | None = None) -> dict:
    layout = None
    if groups:
        layout = {"groups": groups, "default_group": default_group}
        if default_group:
            chosen = next(g for g in groups if g["id"] == default_group)
            layout["writes"] = chosen["writes"]  # the flat shape product.service.record_calc.apply_record already reads
            layout["amounts"] = chosen["amounts"]
    return {
        "kind": KIND,
        "schema_version": VERSION,
        "guild": guild,
        "game": game,
        "status": "proposed" if groups else "unresolved",
        "layout": layout,
        "unresolved": unresolved,
        "shape": {"groups": len(groups), "by_shape": _count(g["shape"] for g in groups), "dropped": len(unresolved)},
        "requires_human_review": True,
        "amount_effect": "none",
    }


def _count(items) -> dict:
    out: dict = {}
    for item in items:
        out[item] = out.get(item, 0) + 1
    return out


def _column_header(labels: dict, col: int) -> str:
    rows = sorted(row for (c, row) in labels if c == col)
    return labels[(col, rows[0])] if rows else ""


def _unique(names: list[str], rows: list[int]) -> list[str]:
    """Names as written; a repeated or empty name becomes `<name>#<row>` / `row:<row>` so each row stays addressable."""
    seen: dict[str, int] = {}
    for name in names:
        seen[name] = seen.get(name, 0) + 1
    return [name if name and seen[name] == 1 else (f"{name}#{row}" if name else f"row:{row}") for name, row in zip(names, rows)]


def propose_layout(definition: dict, binding: dict, prepared: list[dict], *, guild: str = "", game: str = "") -> dict:
    fam_of = cell_family_map(definition)
    dist_fams = policy_mod.distribution_families(binding)
    by_name = {tab["name"]: tab for tab in prepared}
    positions = {tab["name"]: int(tab.get("position") or i) for i, tab in enumerate(prepared, start=1)}
    work_by_key = formula_graph(prepared)[0]
    keys = sorted(k for k in work_by_key if fam_of.get((k[0], a1(k[1], k[2]))) in dist_fams)
    if not keys:
        return _result(guild, game, [], [{"reason": "no_distribution"}])

    info: dict[tuple, dict] = {}
    for key in keys:
        ast = work_by_key[key][1].get("ast")
        if ast is None:
            continue
        budget: set = set()
        row_in: set = set()
        has_range = False
        for ref in collect_refs(ast):
            if not isinstance(ref, Ref) or ref.whole_col or ref.whole_row:
                continue
            tab_name = key[0] if ref.sheet is None else ref.sheet
            tab = by_name.get(tab_name)
            if tab is None:
                continue
            if ref.c1 != ref.c2 or ref.r1 != ref.r2:
                has_range = True
                continue
            if (tab_name, ref.c1, ref.r1) in work_by_key:
                continue
            raw = tab["inputs"].get((ref.c1, ref.r1))
            value = policy_mod._numeric(raw)
            if ref.abs_c1 and ref.abs_r1:
                if value is not None and value > 1:
                    budget.add((tab_name, ref.c1, ref.r1))
            elif tab_name == key[0] and ref.r1 == key[2] and (value is not None or raw in (None, "")):
                row_in.add((tab_name, ref.c1, ref.r1))
        info[key] = {"budget": budget, "row_in": row_in, "range": has_range}

    groups: dict[tuple, list] = {}
    totals: dict[str, list] = {}
    for key, item in info.items():
        if item["row_in"] and item["budget"]:
            groups.setdefault((key[0], key[1], "budget_marks"), []).append(key)
        elif item["row_in"]:
            groups.setdefault((key[0], key[1], "rate_rows"), []).append(key)
        elif item["range"] and not item["budget"]:
            totals.setdefault(key[0], []).append(key)

    out_groups: list[dict] = []
    dropped: list[dict] = []
    for (tab_name, amount_col, shape), members in sorted(groups.items(), key=lambda kv: (positions[kv[0][0]], kv[0][1])):
        tab = by_name[tab_name]
        labels = policy_mod._label_map(tab)
        members = sorted(members, key=lambda k: k[2])
        numeric = sum(1 for k in members if (tab["cells"].get(a1(k[1], k[2])) or {}).get("cache_kind") == "number")
        if numeric * 2 < len(members):
            # the result column does not hold amounts (an order table, text): never offered as a place for a record
            dropped.append({"reason": "amount_not_number", "tab_index": positions[tab_name], "shape": shape})
            continue
        if len(members) < 2:
            dropped.append({"reason": "too_few_rows", "tab_index": positions[tab_name], "shape": shape})
            continue
        writes: list[dict] = []
        if shape == "budget_marks":
            counts: dict[tuple, int] = {}
            for key in members:
                for cell in info[key]["budget"]:
                    counts[cell] = counts.get(cell, 0) + 1
            best = max(counts.values())
            top = [cell for cell, n in counts.items() if n == best]
            if len(top) != 1 or best * 2 < len(members):
                dropped.append({"reason": "budget_ambiguous", "tab_index": positions[tab_name], "shape": shape})
                continue
            writes.append({"field": "budget", "tab": top[0][0], "cell": a1(top[0][1], top[0][2])})
            columns = {cell[1] for key in members for cell in info[key]["row_in"]}
            mark_cols = sorted(c for c in columns if policy_mod.role_of(_column_header(labels, c)) == "participation")
            if len(mark_cols) != 1:
                dropped.append({"reason": "no_participation_input" if not mark_cols else "participation_ambiguous", "tab_index": positions[tab_name], "shape": shape})
                continue
            value_col, prefix = mark_cols[0], "mark"
        else:
            columns = {cell[1] for key in members for cell in info[key]["row_in"]}
            if len(columns) != 1:
                dropped.append({"reason": "value_ambiguous", "tab_index": positions[tab_name], "shape": shape})
                continue
            value_col, prefix = next(iter(columns)), "value"
        names, rows = [], []
        for key in members:
            row = key[2]
            if (tab_name, value_col, row) not in info[key]["row_in"]:
                dropped.append({"reason": "value_not_input", "tab_index": positions[tab_name], "shape": shape})
                break
            left = next((c for c in range(min(value_col, key[1]) - 1, 0, -1) if (c, row) in labels), None)
            names.append(labels[(left, row)] if left is not None else "")
            rows.append(row)
        else:
            fields = _unique(names, rows)
            amounts = []
            for key, name in zip(members, fields):
                left = next((c for c in range(min(value_col, key[1]) - 1, 0, -1) if (c, key[2]) in labels), None)
                name_cell = a1(left, key[2]) if left is not None else a1(value_col, key[2])
                amounts.append({"tab": tab_name, "name_cell": name_cell, "amount_cell": a1(key[1], key[2]), "name": name})
                writes.append({"field": f"{prefix}:{name}", "tab": tab_name, "cell": a1(value_col, key[2])})
            sums = [
                {"tab": tab_name, "cell": a1(k[1], k[2]), "label": "total"}
                for k in sorted(totals.get(tab_name, []), key=lambda k: (k[1], k[2]))
                if k[1] == amount_col
            ]
            out_groups.append(
                {"id": "", "shape": shape, "content": content_of(tab_name), "tab_index": positions[tab_name], "tab": tab_name,
                 "writes": writes, "amounts": amounts, "totals": sums}
            )
    for number, group in enumerate(out_groups, start=1):
        group["id"] = f"g{number}"
    default_group = out_groups[0]["id"] if len(out_groups) == 1 else None
    reasons = dropped or ([] if out_groups else [{"reason": "no_row_inputs"}])
    return _result(guild, game, out_groups, reasons, default_group)


def _public(proposal: dict) -> dict:
    """The proposal file keeps cell addresses and reason codes only: no sheet or member names (it may be shared)."""
    groups = [
        {"id": g["id"], "shape": g["shape"], "content": g["content"], "tab_index": g["tab_index"], "rows": len(g["amounts"]),
         "total_cells": [t["cell"] for t in g["totals"]], "value_cells": [w["cell"] for w in g["writes"][:2]]}
        for g in ((proposal.get("layout") or {}).get("groups") or [])
    ]
    return {**{k: v for k, v in proposal.items() if k != "layout"}, "groups": groups, "default_group": (proposal.get("layout") or {}).get("default_group")}


def save(work_dir, guild: str, proposal: dict, run_dir: Path | None = None) -> Path | None:
    """A proposed layout is the file the platform and the job server read (it holds names, so it stays local). The
    proposal files beside it hold no names. A run that settles no group removes any older layout."""
    base = Path(work_dir) / guild
    base.mkdir(parents=True, exist_ok=True)
    current = base / LAYOUT_FILE
    public = json.dumps(_public(proposal), ensure_ascii=False, indent=2)
    if proposal["status"] == "proposed":
        body = {"kind": KIND, "schema_version": VERSION, "guild": guild, **proposal["layout"]}
        current.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
        (base / PROPOSAL_FILE).unlink(missing_ok=True)
    else:
        current.unlink(missing_ok=True)
        (base / PROPOSAL_FILE).write_text(public, encoding="utf-8")
    if run_dir is not None:
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        (Path(run_dir) / PROPOSAL_FILE).write_text(public, encoding="utf-8")
    return current if proposal["status"] == "proposed" else None
