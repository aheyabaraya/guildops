"""Service plan (D91): what of a sheet the GuildOps service keeps, after the classification.

The sheet is never copied cell by cell. From the confirmed classification this keeps:
- rules: formula families the confirmed features need, plus everything upstream of them
  (one stored row per family; cells that do not fit the family stay as exception rows);
- inputs: only non-empty input cells those rules read;
- results: the values of kept formula cells (the screens read the result families);
- records: tabs/ranges classified as service records (roster, participation, bank...) go to
  the service record tables, not to the calc tables;
- external values: cells using functions that read outside the sheet become inputs frozen at
  their upload value, tagged with who supplies them later.
Everything else stays in the original file (원본 보기) and is not stored.

The proof recomputes the kept set from the exact rows that will be stored and compares with
the full engine (which matches the sheet's cached values). Standard library only.
"""

from __future__ import annotations

import bisect
import re
from collections import Counter, defaultdict

from product.service.formula.evaluate import collect_calls
from product.service.formula.parser import collect_refs
from product.service.formula.values import a1, resolve_sheet_name
from product.service.formula.workbook import (
    cell_family_map,
    compact_coords,
    encode_value,
    formula_graph,
    formula_text_for_store,
    reconstruct_prepared,
    split_rule_cells,
    stored_formula_kind,
)
from product.service.sheet_fidelity import _input_value, compute_workbook

PLAN_KIND = "service_plan"
PLAN_VERSION = "1"

# Functions that read outside the sheet. Each becomes an input frozen at its upload value;
# the provider says who supplies the value afterwards.
EXTERNAL_PROVIDERS = {
    "IMPORTRANGE": "upload_source",  # the other spreadsheet is uploaded too, then it is a tab reference
    "GOOGLEFINANCE": "frozen_input",  # public prices are not fetched (AGENTS.md); the operator updates it
    "IMPORTDATA": "frozen_input",
    "IMPORTXML": "frozen_input",
    "IMPORTHTML": "frozen_input",
    "IMPORTFEED": "frozen_input",
    "NOW": "settlement_time",  # the server supplies the settlement cutoff time
    "TODAY": "settlement_time",
    "RAND": "platform_draw",  # ties use the platform's public draw
    "RANDBETWEEN": "platform_draw",
    "RANDARRAY": "platform_draw",
}
FALSE_FLAG_MIN = 1000  # trim only a big FALSE grid; the extra proof run is not worth it for a few cells
OK_STATUSES = {"match", "spill_of", "display_only"}
RECORD_SKIP_SLOTS = {"memo", "guild.source"}
NEEDED_DECISIONS = {"combine", "keep"}


def _is_false_flag(row: tuple) -> bool:
    """A stored input row (tab, row, col, kind, num, txt) that is a FALSE checkbox."""
    return row[3] == "bool" and row[4] == 0.0


def _fam_item_id(fam_id: str) -> str:
    return f"fam:{fam_id}"


def _functions(info: dict) -> set[str]:
    ast = info.get("ast")
    if ast is None:
        return set()
    try:
        return {name.upper() for name in collect_calls(ast)}
    except RecursionError:
        return set()


def external_cells(prepared: list[dict]) -> dict[tuple, dict]:
    """(tab, col, row) -> {function, provider, value} for formula cells that read outside the sheet."""
    found = {}
    for tab in prepared:
        for addr, info in tab["work"].items():
            names = _functions(info) & set(EXTERNAL_PROVIDERS)
            if not names:
                continue
            fn = sorted(names)[0]
            cell = tab["cells"].get(addr) or {}
            item = info["item"]
            found[(tab["name"], item["col"], item["row"])] = {
                "function": fn,
                "provider": EXTERNAL_PROVIDERS[fn],
                "value": _input_value(cell) if cell.get("has_cache") else None,
            }
    return found


def external_covered(external: dict, computed: dict, prepared: list[dict]) -> set:
    """Unsupported cells that only fail because they read an external value: frozen, they compute."""
    if not external:
        return set()
    status = computed.get("status") or {}
    _work, deps, _reverse, _dims = formula_graph(prepared)
    memo: dict = {}

    def only_external(key, trail=()) -> bool:
        if key in external:
            return True
        if key in memo:
            return memo[key]
        if key in trail or status.get(key, "unsupported") != "unsupported":
            return False
        bad = [dep for dep in deps.get(key) or () if status.get(dep, "match") == "unsupported" or dep in external]
        ok = bool(bad) and all(only_external(dep, trail + (key,)) for dep in bad)
        memo[key] = ok
        return ok

    return {key for key, st in status.items() if st == "unsupported" and only_external(key)}


def blocked_families(definition: dict, prepared: list[dict], computed: dict, external: dict) -> dict[str, list[str]]:
    """Families with cells the engine cannot reproduce (not counting provided external values),
    mapped to every family downstream of them. Confirm is refused only when one of those is needed."""
    fam_of = cell_family_map(definition)
    status = computed.get("status") or {}
    work_by_key, _deps, reverse, _dims = formula_graph(prepared)
    covered = external_covered(external, computed, prepared)
    blocked: dict[str, set] = {}
    for key in work_by_key:
        if key in external or key in covered:
            continue
        if status.get(key, "unsupported") in OK_STATUSES:
            continue
        fam = fam_of.get((key[0], a1(key[1], key[2])))
        if not fam:
            continue
        seen = {key}
        queue = [key]
        while queue:
            cur = queue.pop()
            for nxt in reverse.get(cur) or []:
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        down = blocked.setdefault(fam, set())
        for cell in seen:
            other = fam_of.get((cell[0], a1(cell[1], cell[2])))
            if other and other != fam:
                down.add(other)
    return {fam: sorted(down) for fam, down in sorted(blocked.items())}


def scoped_strict_ok(blocked: dict[str, list[str]] | None, items: list[dict]) -> bool:
    """Strict gate on the applied calculation only (D91): a blocked family refuses confirm when it,
    or a family that reads it, is a needed (combine/keep) item."""
    if blocked is None:
        return False
    decision = {item.get("id"): item.get("decision") for item in items}
    for fam, down in blocked.items():
        for other in [fam, *down]:
            if decision.get(_fam_item_id(other)) in NEEDED_DECISIONS:
                return False
            if decision.get(_fam_item_id(other)) in (None, "unresolved"):
                return False
    return True


def _input_index(prepared: list[dict]) -> dict:
    index: dict[tuple, list[int]] = defaultdict(list)
    for tab in prepared:
        for (col, row), value in tab["inputs"].items():
            if encode_value(value)[0] == "blank":
                continue
            index[(tab["name"], col)].append(row)
    for rows in index.values():
        rows.sort()
    return index


def _read_inputs(prepared: list[dict], keys: set, work_by_key: dict, dims: dict, index: dict) -> set:
    """Non-empty inputs the given formulas may read, including static INDIRECT/OFFSET/name reads;
    a dynamic tab ("any tab") counts every tab's inputs in the referenced area."""
    from product.service.formula.references import collect_read_refs, is_all_sheets, parse_defined_names

    names = set(dims)
    names_by_sheet = {tab["name"]: parse_defined_names(tab["defined_names"]) for tab in prepared if tab.get("defined_names")}
    read = set()
    for key in keys:
        _tab, info = work_by_key[key]
        ast = info.get("ast")
        if ast is None:
            continue
        for ref in collect_read_refs(ast, names_by_sheet.get(key[0])):
            if is_all_sheets(ref):
                targets = sorted(names)
            else:
                target = key[0] if ref.sheet is None else resolve_sheet_name(ref.sheet, names)
                if target is None:
                    continue
                targets = [target]
            for target in targets:
                _add_reads(read, ref, target, dims, index)
    return read


def _add_reads(read: set, ref, target: str, dims: dict, index: dict) -> None:
    max_col, max_row = dims[target]
    c1, c2, r1, r2 = ref.c1, ref.c2, ref.r1, ref.r2
    if ref.whole_col:
        r1, r2 = 1, max_row
    if ref.whole_row:
        c1, c2 = 1, max_col
    r_lo, r_hi = min(r1, r2), max(r1, r2)
    for col in range(min(c1, c2), min(max(c1, c2), max_col) + 1):
        rows = index.get((target, col))
        if not rows:
            continue
        i = bisect.bisect_left(rows, r_lo)
        j = bisect.bisect_right(rows, r_hi)
        for row in rows[i:j]:
            read.add((target, col, row))


def _range_cells(tab_name: str, ranges: str, index_by_tab: dict) -> set:
    from product.service.sheet_fidelity import ref_bounds

    found = set()
    have = index_by_tab.get(tab_name) or set()
    for part in (ranges or "").split(","):
        part = part.strip()
        if not part or part == "*":
            if part == "*":
                found |= {(tab_name, c, r) for c, r in have}
            continue
        bounds = ref_bounds(part)  # the stored inputs inside the range, not every cell of it (speed, 2026-12-01)
        if not bounds:
            continue
        c1, r1, c2, r2 = bounds
        found |= {(tab_name, col, row) for col, row in have if c1 <= col <= c2 and r1 <= row <= r2}
    return found


def build_plan(
    definition: dict,
    binding: dict,
    prepared: list[dict],
    computed: dict,
    dialect: str = "excel",
    repairs: dict[str, dict] | None = None,
    graph: tuple | None = None,
) -> tuple[dict, dict]:
    """Returns (plan document, rows to store). Rows: rules, formulas (exceptions), inputs, results.
    repairs: missing tab name -> {"id", "target" (existing tab or None), "source"} from the findings node.
    graph: `formula_graph(prepared)` when the caller already built it for this same `prepared` (the implement node
    builds it once and shares it, 2026-12-02); it is only read, never changed."""
    positions = {tab["name"]: int(tab.get("position") or i) for i, tab in enumerate(prepared, start=1)}
    fam_of = cell_family_map(definition)
    fam_meta = {fam["id"]: fam for fam in definition.get("families") or []}
    items = binding.get("items") or []
    decision = {item.get("id"): item.get("decision") for item in items}
    work_by_key, deps, _reverse, dims = graph if graph is not None else formula_graph(prepared)
    external = external_cells(prepared)
    status = computed.get("status") or {}
    values = computed.get("computed") or {}

    # 1. Needed formula cells: families the confirmed features use, then everything upstream.
    needed_fams = {fid for fid in fam_meta if decision.get(_fam_item_id(fid)) in NEEDED_DECISIONS}
    seeds = {key for key in work_by_key if fam_of.get((key[0], a1(key[1], key[2]))) in needed_fams}
    kept = _closure(seeds, deps, work_by_key, external)

    # 1b. Formulas pointing at a tab that is not in the file: apply the candidate tab only when no
    # needed result changes; otherwise it goes to a person with the measured change.
    repair_rows = []
    applied: dict[tuple, tuple[str, str]] = {}
    for missing, entry in sorted(missing_tab_refs(prepared).items()):
        choice = (repairs or {}).get(missing) or {}
        target = choice.get("target")
        needed = entry["cells"] & kept
        row = {
            "id": choice.get("id") or "",
            "source": choice.get("source") or "none",
            "cells": len(entry["cells"]),
            "needed_cells": len(needed),
            "target_tab_index": positions.get(target) if target else None,
            "changed_results": 0,
        }
        if not needed:
            row["status"] = "not_used"
        elif not target:
            row["status"] = "no_candidate"
        else:
            row["changed_results"] = repoint_impact(prepared, computed, dialect, entry["cells"], missing, target, kept)
            row["status"] = "applied" if row["changed_results"] == 0 else "needs_approval"
            if row["status"] == "applied":
                for key in entry["cells"]:
                    applied[key] = (missing, target)
        repair_rows.append(row)
    if applied:
        prepared = _apply_repoints(prepared, applied)
        work_by_key, deps, _reverse, dims = formula_graph(prepared)
        kept = _closure(seeds, deps, work_by_key, external)
    frozen = {key for key in kept if key in external}
    formula_keys = kept - frozen
    kept_fams = {fam_of.get((key[0], a1(key[1], key[2]))) for key in kept} - {None}
    pulled_in = sorted(kept_fams - needed_fams, key=lambda f: int(f[1:]) if f[1:].isdigit() else 0)

    # 2. Inputs those formulas read (non-empty only; whole columns clipped to used rows).
    index = _input_index(prepared)
    inputs = _read_inputs(prepared, formula_keys, work_by_key, dims, index)

    # 3. Records: ranges classified as service records go to record tables.
    index_by_tab: dict[str, set] = defaultdict(set)
    for (tab_name, col), rows in index.items():
        for row in rows:
            index_by_tab[tab_name].add((col, row))
    records = []
    record_cells: set = set()
    cells_by_slot: dict[str, set] = defaultdict(set)
    claim_order = sorted(
        (item for item in items if item.get("decision") == "keep" and item.get("type") in {"tab", "input_range"}),
        key=lambda item: 0 if item.get("type") == "input_range" else 1,
    )
    for item in claim_order:
        slot = item.get("slot") or ""
        cells = _range_cells(item.get("tab") or "", item.get("cells") or "", index_by_tab) - record_cells
        if not slot or slot in RECORD_SKIP_SLOTS:
            record_cells |= set()  # memo / original view: stays in the file
            continue
        record_cells |= cells
        cells_by_slot[slot] |= cells
        records.append({"slot": slot, "item": item.get("id"), "tab_index": positions.get(item.get("tab")), "cells": len(cells)})
    by_slot: dict[tuple, int] = Counter()
    for rec in records:
        by_slot[(rec["slot"], rec["tab_index"])] += rec["cells"]
    records_out = [
        {"slot": slot, "tab_index": tab_index, "cells": count}
        for (slot, tab_index), count in sorted(by_slot.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0))
    ]

    # 4. Rows to store.
    by_fam: dict[str, list] = defaultdict(list)
    formula_rows = []
    for key in sorted(formula_keys):
        tab, info = work_by_key[key]
        item = info["item"]
        fam = fam_of.get((key[0], item["addr"])) or ""
        kind = stored_formula_kind(info)
        text = formula_text_for_store(info)
        single = (item.get("array_ref") or "") in ("", item["addr"], f"{item['addr']}:{item['addr']}")
        if fam and fam_meta.get(fam, {}).get("kind") == "normal" and (kind == "normal" or (kind == "array" and single)):
            by_fam[(fam, "array1" if kind == "array" else "normal")].append((key, item, text))
        else:
            formula_rows.append((key[0], item["addr"], fam, text, item.get("array_ref") or "", kind))
    rule_rows = []
    for (fam, rule_kind), members in sorted(by_fam.items()):
        meta = fam_meta[fam]
        anchor = meta.get("anchor") or members[0][1]["addr"]
        anchor_member = next((m for m in members if m[1]["addr"] == anchor), members[0])
        anchor = anchor_member[1]["addr"]
        cells = [(m[0][1], m[0][2], m[2]) for m in members]
        rule_cells, exceptions = split_rule_cells(anchor_member[2], anchor, cells)
        if len(rule_cells) > 1:
            rule_rows.append(
                (members[0][0][0], fam, anchor, _canonical_text(anchor_member[2]), ",".join(compact_coords(rule_cells)), rule_kind)
            )
        else:
            exceptions = cells
        for col, row, text in exceptions:
            if rule_kind == "array1":
                formula_rows.append((members[0][0][0], a1(col, row), fam, text, a1(col, row), "array"))
            else:
                formula_rows.append((members[0][0][0], a1(col, row), fam, text, "", "normal"))
    input_rows = []
    for key in sorted(inputs):
        tab_name, col, row = key
        value = next(t for t in prepared if t["name"] == tab_name)["inputs"].get((col, row))
        kind, num, txt = encode_value(value)
        input_rows.append((tab_name, row, col, kind, num, txt))
    flag_rows = [row for row in input_rows if _is_false_flag(row)]
    for key in sorted(frozen):
        kind, num, txt = encode_value(external[key]["value"])
        if kind != "blank":
            input_rows.append((key[0], key[2], key[1], kind, num, txt))
    # 5. Proof: recompute from exactly the stored rows; compare with the full engine, or with the
    # sheet's cached value where the full engine could not compute (cells reading frozen externals).
    rows = {"rules": rule_rows, "formulas": formula_rows, "inputs": input_rows}
    proof, got, healed = prove(definition, rows, values, status, formula_keys, dialect, prepared)
    false_flags_dropped = 0
    if len(flag_rows) >= FALSE_FLAG_MIN and proof["pass"]:
        # A big grid of FALSE checkboxes is the same as blank cells for formulas that count the TRUE ones.
        # Try storing only the other cells; keep the trim only if the proof still gives 0 differences.
        dropped = set(flag_rows)
        trimmed = dict(rows, inputs=[row for row in input_rows if row not in dropped])
        trial = prove(definition, trimmed, values, status, formula_keys, dialect, prepared)
        if trial[0]["pass"]:
            rows, (proof, got, healed), false_flags_dropped = trimmed, trial, len(flag_rows)
            input_rows = trimmed["inputs"]
    result_rows = []
    for key in sorted(formula_keys):
        if key in healed:
            kind, num, txt = encode_value(got.get(key))
            result_rows.append((key[0], key[2], key[1], kind, num, txt, "match"))
            continue
        kind, num, txt = encode_value(values.get(key))
        result_rows.append((key[0], key[2], key[1], kind, num, txt, status.get(key, "unsupported")))
    rows["results"] = result_rows

    # 6. Document (no names, no values).
    features = []
    for fname, parts in sorted((binding.get("features") or {}).items()):
        fams = {pid[4:] for part in parts.values() for pid in part if str(pid).startswith("fam:")}
        result_fams = {pid[4:] for pid in parts.get("result") or [] if str(pid).startswith("fam:")}
        fam_keys = {k for k in formula_keys if fam_of.get((k[0], a1(k[1], k[2]))) in fams}
        reads = _read_inputs(prepared, fam_keys, work_by_key, dims, index) if fam_keys else set()
        slots = sorted(slot for slot, cells in cells_by_slot.items() if cells & reads)
        features.append(
            {
                "feature": fname,
                "rules": sorted(fams & kept_fams, key=_fam_order),
                "results": sorted(result_fams & kept_fams, key=_fam_order),
                "formula_cells": len(fam_keys),
                "inputs": len(reads),
                "inputs_in_records": len(reads & record_cells),
                "records": slots,
            }
        )
    fn_counts: Counter = Counter()
    for _tab, info in work_by_key.values():
        for name in _functions(info):
            fn_counts[name] += 1
    nonempty_inputs = sum(len(rows_) for rows_ in index.values())
    external_out = [
        {
            "tab_index": positions.get(key[0]),
            "cell": a1(key[1], key[2]),
            "function": info["function"],
            "provider": info["provider"],
            "needed": key in kept,
        }
        for key, info in sorted(external.items())
    ]
    plan = {
        "kind": PLAN_KIND,
        "schema_version": PLAN_VERSION,
        "definition_hash": definition.get("definition_hash") or "",
        "sheet": {
            "tabs": len(prepared),
            "formula_cells": len(work_by_key),
            "input_cells": nonempty_inputs,
            "families": len(fam_meta),
            "functions": dict(sorted(fn_counts.items())),
        },
        "keep": {
            "families": len(kept_fams),
            "pulled_in": pulled_in,
            "formula_cells": len(formula_keys),
            "inputs": len(inputs),
            "inputs_in_records": len(inputs & record_cells),
            "external_frozen": len(frozen),
            "false_flags_dropped": false_flags_dropped,
        },
        "dropped": {
            "families": len(fam_meta) - len(kept_fams),
            "formula_cells": len(work_by_key) - len(kept),
            "input_cells": nonempty_inputs - len(inputs),
        },
        "records": records_out,
        "repairs": repair_rows,
        "features": features,
        "external": external_out,
        "load": {
            "before": {"formulas": len(work_by_key), "inputs": nonempty_inputs, "results": len(work_by_key)},
            "after": {
                "rules": len(rule_rows),
                "formulas": len(formula_rows),
                "inputs": len(input_rows),
                "results": len(result_rows),
            },
        },
        "proof": proof,
    }
    return plan, rows


def _closure(seeds: set, deps: dict, work_by_key: dict, external: dict) -> set:
    kept: set = set()
    queue = list(seeds)
    while queue:
        key = queue.pop()
        if key in kept:
            continue
        kept.add(key)
        if key in external:
            continue  # frozen: its own inputs are not needed
        for dep in deps.get(key) or ():
            if dep not in kept and dep in work_by_key:
                queue.append(dep)
    return kept


def _apply_repoints(prepared: list[dict], applied: dict) -> list[dict]:
    out = []
    for tab in prepared:
        work = dict(tab["work"])
        for addr, info in tab["work"].items():
            key = (tab["name"], info["item"]["col"], info["item"]["row"])
            if key not in applied or info.get("ast") is None:
                continue
            missing, target = applied[key]
            ast = repoint_ast(info["ast"], missing, target)
            from product.service.formula.workbook import render_a1_formula

            work[addr] = dict(info, ast=ast, item=dict(info["item"], formula=render_a1_formula(ast), shared_parent=None))
        out.append(dict(tab, work=work))
    return out


def _fam_order(fam: str) -> int:
    return int(fam[1:]) if fam[1:].isdigit() else 0


def _canonical_text(text: str) -> str:
    from product.service.formula.workbook import _canonical

    return _canonical(text) or text


def stored_rows_as_dicts(definition: dict, rows: dict) -> tuple[list[dict], list[dict]]:
    from product.service.formula.workbook import expand_rule

    formulas = [
        {"tab": t, "addr": addr, "family_id": fam, "formula_text": text, "array_ref": ref, "kind": kind}
        for t, addr, fam, text, ref, kind in rows["formulas"]
    ]
    for t, fam, anchor, text, cells, kind in rows["rules"]:
        formulas.extend(
            expand_rule({"tab": t, "family_id": fam, "anchor": anchor, "formula_text": text, "cells": cells, "kind": kind})
        )
    inputs = [
        {"tab": t, "row": r, "col": c, "kind": k, "num": n, "txt": x}
        for t, r, c, k, n, x in rows["inputs"]
    ]
    return formulas, inputs


def prove(
    definition: dict,
    rows: dict,
    values: dict,
    status: dict,
    formula_keys: set,
    dialect: str,
    prepared: list[dict],
) -> dict:
    """Engine cells: the kept set must give the full engine's value. Cells the full engine could
    not reproduce (they read a frozen external value) must give the sheet's cached value."""
    from product.service.formula.values import fidelity_match

    cells = {(tab["name"], c["col"], c["row"]): c for tab in prepared for c in tab["cells"].values()}
    healed = set()
    formulas, inputs = stored_rows_as_dicts(definition, rows)
    reduced = reconstruct_prepared(definition, formulas, inputs)
    result = compute_workbook(reduced, dialect, compare_cache=False)
    got = result.get("computed") or {}
    engine_diff = 0
    sheet_diff = 0
    for key in formula_keys:
        if status.get(key, "unsupported") in OK_STATUSES:
            if encode_value(got.get(key)) != encode_value(values.get(key)):
                engine_diff += 1
            continue
        cell = cells.get(key) or {}
        value = got.get(key)
        if hasattr(value, "top_left"):
            value = value.top_left()
        if not fidelity_match(value, cell.get("cache"), cell.get("cache_kind") or "blank"):
            sheet_diff += 1
        else:
            healed.add(key)
    missing = len(set(got) ^ set(formula_keys))
    return {
        "kept_cells": len(formula_keys),
        "engine_diff": engine_diff,
        "sheet_diff": sheet_diff,
        "cell_set_diff": missing,
        "from_sheet_cache": len(healed),
        "pass": engine_diff == 0 and sheet_diff == 0 and missing == 0,
    }, got, healed


def plan_reasons(plan: dict) -> list[str]:
    reasons = []
    if plan.get("kind") != PLAN_KIND:
        reasons.append("kind")
    for key in ("sheet", "keep", "dropped", "load", "proof"):
        if not isinstance(plan.get(key), dict):
            reasons.append(f"missing:{key}")
    after = (plan.get("load") or {}).get("after") or {}
    before = (plan.get("load") or {}).get("before") or {}
    if after and before and int(after.get("inputs") or 0) > int(before.get("inputs") or 0) + int((plan.get("keep") or {}).get("external_frozen") or 0):
        reasons.append("inputs_grew")
    for ext in plan.get("external") or []:
        if ext.get("provider") not in set(EXTERNAL_PROVIDERS.values()):
            reasons.append("bad_provider")
    return reasons


# Missing tab references (D91): a formula points at a tab that is not in the file.


def _norm_name(name: str) -> str:
    import unicodedata

    return re.sub(r"[\s_\-·.()\[\]~]+", "", unicodedata.normalize("NFKC", name or "")).lower()


def missing_tab_refs(prepared: list[dict]) -> dict[str, dict]:
    """missing tab name -> {"cells": set of formula keys, "max_col": widest column read, "from": tab names}."""
    names = {tab["name"] for tab in prepared}
    found: dict[str, dict] = {}
    for tab in prepared:
        for info in tab["work"].values():
            ast = info.get("ast")
            if ast is None:
                continue
            item = info["item"]
            for ref in collect_refs(ast):
                if ref.sheet is None or resolve_sheet_name(ref.sheet, names) is not None:
                    continue
                entry = found.setdefault(ref.sheet, {"cells": set(), "max_col": 1, "from": set()})
                entry["cells"].add((tab["name"], item["col"], item["row"]))
                entry["max_col"] = max(entry["max_col"], ref.c1, ref.c2 if not ref.whole_row else 1)
                entry["from"].add(tab["name"])
    return found


def rule_candidate(missing: str, entry: dict, prepared: list[dict]) -> str | None:
    """Closest existing tab by name, only if it is wide enough for the columns the formulas read."""
    import difflib

    want = _norm_name(missing)
    scored = []
    for tab in prepared:
        if tab["max_col"] < entry["max_col"]:
            continue
        ratio = difflib.SequenceMatcher(None, want, _norm_name(tab["name"])).ratio()
        scored.append((ratio, tab["name"]))
    scored.sort(reverse=True)
    if not scored or scored[0][0] < 0.6:
        return None
    if len(scored) > 1 and scored[1][0] >= scored[0][0] - 0.05:
        return None  # two tabs look equally likely: leave it to the model or a person
    return scored[0][1]


def repoint_ast(node, missing: str, target: str):
    from product.service.formula.parser import ArrayLit, BinOp, Call, Percent, Ref, UnaryOp

    if isinstance(node, Ref):
        if node.sheet == missing:
            return Ref(target, node.c1, node.r1, node.c2, node.r2, node.abs_c1, node.abs_r1, node.abs_c2, node.abs_r2,
                       node.whole_col, node.whole_row)
        return node
    if isinstance(node, Call):
        return Call(node.name, [repoint_ast(arg, missing, target) for arg in node.args])
    if isinstance(node, BinOp):
        return BinOp(node.op, repoint_ast(node.left, missing, target), repoint_ast(node.right, missing, target))
    if isinstance(node, UnaryOp):
        return UnaryOp(node.op, repoint_ast(node.expr, missing, target))
    if isinstance(node, Percent):
        return Percent(repoint_ast(node.expr, missing, target))
    if isinstance(node, ArrayLit):
        return ArrayLit([[repoint_ast(item, missing, target) for item in row] for row in node.rows])
    return node


def repoint_impact(prepared: list[dict], computed: dict, dialect: str, cells: set, missing: str, target: str,
                   watch: set) -> int:
    """How many watched cells change value if the formulas pointed at `target` instead of `missing`."""
    work_by_key, _deps, reverse, _dims = formula_graph(prepared)
    changed_prepared = []
    for tab in prepared:
        work = dict(tab["work"])
        for addr, info in tab["work"].items():
            key = (tab["name"], info["item"]["col"], info["item"]["row"])
            if key in cells and info.get("ast") is not None:
                work[addr] = dict(info, ast=repoint_ast(info["ast"], missing, target))
        changed_prepared.append(dict(tab, work=work))
    affected = set(cells)
    queue = list(cells)
    while queue:
        cur = queue.pop()
        for nxt in reverse.get(cur) or []:
            if nxt not in affected:
                affected.add(nxt)
                queue.append(nxt)
    status = computed.get("status") or {}
    values = computed.get("computed") or {}
    preset = {key: {"value": values.get(key), "status": status.get(key, "unsupported")} for key in work_by_key if key not in affected}
    result = compute_workbook(changed_prepared, dialect, only_keys=affected, preset=preset, compare_cache=False)
    got = result.get("computed") or {}
    return sum(1 for key in affected & watch if encode_value(got.get(key)) != encode_value(values.get(key)))


def repoint_text(text: str, missing: str, target: str) -> str:
    from product.service.formula.parser import parse_formula
    from product.service.formula.workbook import render_a1_formula

    return render_a1_formula(repoint_ast(parse_formula(text), missing, target))
