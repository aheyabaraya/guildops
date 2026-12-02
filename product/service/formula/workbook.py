"""Shared workbook compute helpers for definition extraction and runtime.

Reuses the F1 engine in product.service.sheet_fidelity. Does not translate formulas to SQL.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import re
from collections import defaultdict

from product.service.formula.evaluate import ast_has_missing_sheet
from product.service.formula.parser import (
    ArrayLit,
    BinOp,
    Bool,
    Call,
    Err,
    Missing,
    Name,
    Number,
    Percent,
    Ref,
    String,
    UnaryOp,
    collect_refs,
    parse_formula,
    ParseError,
)
from product.service.formula.references import collect_read_refs, is_all_sheets, parse_defined_names
from product.service.formula.values import (
    Array,
    BLANK,
    ExcelError,
    Unsupported,
    a1,
    col_letters,
    fidelity_match,
    is_blank,
    is_bool,
    is_number,
    is_text,
    is_unsupported,
    parse_a1,
    resolve_sheet_name,
)
from product.service.formula.depgraph import DepsView, RangeGraph, ReverseView
from product.service.sheet_fidelity import (
    _nearest_anchor,
    add_ref_reads,
    expand_ref,
    prepare_tab,
    read_xlsx,
)

ENGINE_VERSION = "1"
LITERAL_MASK = "…"
LOOKUP_FUNS = {
    "VLOOKUP": (1,),
    "HLOOKUP": (1,),
    "XLOOKUP": (1, 2),
    "LOOKUP": (1,),
}
CRITERIA_FUNS_FIXED = {
    "COUNTIF": (0,),
    "SUMIF": (0,),
    "AVERAGEIF": (0,),
}
CRITERIA_FUNS_PAIRS_EVEN = {"COUNTIFS"}
CRITERIA_FUNS_PAIRS_ODD = {"SUMIFS", "AVERAGEIFS", "MAXIFS", "MINIFS"}
CMP_OPS = {"=", "<>", "<", ">", "<=", ">="}
ADD_OPS = {"+", "-"}
MUL_OPS = {"*", "/"}


def encode_value(value) -> tuple[str, float | None, str | None]:
    if is_unsupported(value):
        return "error", None, value.reason
    if isinstance(value, Array):
        return encode_value(value.top_left())
    if is_blank(value):
        return "blank", None, None
    if is_bool(value):
        return "bool", 1.0 if value else 0.0, None
    if is_number(value):
        return "number", float(value), None
    if isinstance(value, ExcelError):
        return "error", None, value.code
    if is_text(value):
        return "text", None, value
    return "text", None, str(value)


def decode_value(kind: str | None, num, txt):
    if kind == "bool":
        return bool(num)
    if kind == "number":
        return float(num) if num is not None else BLANK
    if kind == "text":
        return "" if txt is None else txt
    if kind == "error":
        text = txt or ""
        if text.startswith("#"):
            return ExcelError(text)
        return Unsupported(text or "unsupported")
    return BLANK


def stored_as_cache(kind: str | None, num, txt):
    value = decode_value(kind, num, txt)
    if kind == "bool":
        return value, "boolean"
    if kind == "number":
        return value, "number"
    if kind == "text":
        return value, "string"
    if kind == "error":
        if isinstance(value, ExcelError):
            return value, "error"
        return value, "string"
    return None, "blank"


def values_match(engine_val, kind: str | None, num, txt, status: str | None) -> bool:
    if is_unsupported(engine_val):
        return status == "unsupported" or kind == "error"
    cache, cache_kind = stored_as_cache(kind, num, txt)
    return fidelity_match(engine_val, cache, cache_kind)


def parse_set_value(raw: str):
    text = "" if raw is None else str(raw)
    stripped = text.strip()
    if stripped == "":
        return text
    upper = stripped.upper()
    if upper == "TRUE":
        return True
    if upper == "FALSE":
        return False
    try:
        return float(stripped)
    except ValueError:
        return text


def compact_coords(coords, runs: dict[int, list[tuple[int, int]]] | None = None) -> list[str]:
    """Rectangles covering the cells, in row-major order: from the first uncovered cell, extend right while the
    cells are there, then down while the whole span is there. coords are (col, row); runs are row -> sorted
    disjoint (first col, last col) spans (bare cells, sheet_fidelity._read_sheet). The same greedy cover as the
    cell-by-cell loop it replaces (2026-12-01; test_speed checks both on random sets), on spans, so a 2000 x 1216
    blank range is one rectangle instead of 2.4M set lookups."""
    from bisect import bisect_right

    by_row: dict[int, list[list[int]]] = {}
    for col, row in coords:
        by_row.setdefault(row, []).append([col, col])
    for row, spans in (runs or {}).items():
        by_row.setdefault(row, []).extend([a, b] for a, b in spans)
    if not by_row:
        return []
    for row, spans in by_row.items():
        spans.sort()
        merged: list[list[int]] = []
        for a, b in spans:
            if merged and a <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        by_row[row] = merged

    def holding(row: int, a: int, b: int) -> int:
        """Index of the span of `row` that holds a..b, or -1."""
        spans = by_row.get(row)
        if not spans:
            return -1
        i = bisect_right(spans, [a, float("inf")]) - 1
        if i >= 0 and spans[i][0] <= a and b <= spans[i][1]:
            return i
        return -1

    ranges = []
    for row in sorted(by_row):
        while by_row.get(row):
            a, b = by_row[row].pop(0)
            max_row = row
            while holding(max_row + 1, a, b) >= 0:
                max_row += 1
            for r in range(row + 1, max_row + 1):
                spans = by_row[r]
                i = holding(r, a, b)
                lo, hi = spans[i]
                pieces = ([[lo, a - 1]] if lo < a else []) + ([[b + 1, hi]] if b < hi else [])
                spans[i : i + 1] = pieces
            if a == b and row == max_row:
                ranges.append(a1(a, row))
            else:
                ranges.append(f"{a1(a, row)}:{a1(b, max_row)}")
        by_row.pop(row, None)
    return ranges


def definition_hash_for(doc: dict) -> str:
    payload = {key: value for key, value in doc.items() if key != "definition_hash"}
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def dumps_definition(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _r_part(row: int, abs_r: bool, current_row: int, whole_col: bool) -> str:
    if whole_col:
        return ""
    if abs_r:
        return f"R{row}"
    delta = row - current_row
    return "R" if delta == 0 else f"R[{delta}]"


def _c_part(col: int, abs_c: bool, current_col: int, whole_row: bool) -> str:
    if whole_row:
        return ""
    if abs_c:
        return f"C{col}"
    delta = col - current_col
    return "C" if delta == 0 else f"C[{delta}]"


def _sheet_prefix(sheet: str | None) -> str:
    if not sheet:
        return ""
    if re.search(r"[^\w.]", sheet, re.UNICODE):
        escaped = sheet.replace("'", "''")
        return f"'{escaped}'!"
    return f"{sheet}!"


def _render_ref(ref: Ref, col: int, row: int) -> str:
    left = _r_part(ref.r1, ref.abs_r1, row, ref.whole_col) + _c_part(
        ref.c1, ref.abs_c1, col, ref.whole_row
    )
    right = _r_part(ref.r2, ref.abs_r2, row, ref.whole_col) + _c_part(
        ref.c2, ref.abs_c2, col, ref.whole_row
    )
    token = left if left == right else f"{left}:{right}"
    return _sheet_prefix(ref.sheet) + token


def _prec(node) -> int:
    if isinstance(node, BinOp):
        if node.op in CMP_OPS:
            return 1
        if node.op == "&":
            return 2
        if node.op in ADD_OPS:
            return 3
        if node.op in MUL_OPS:
            return 4
        if node.op == "^":
            return 5
    if isinstance(node, UnaryOp):
        return 6
    if isinstance(node, Percent):
        return 7
    return 8


def _wrap(node, parent_prec: int, col: int, row: int) -> str:
    text = _render_node(node, col, row)
    if _prec(node) < parent_prec:
        return f"({text})"
    return text


def _render_node(node, col: int, row: int) -> str:
    if isinstance(node, Number):
        value = node.value
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(node, String):
        return f'"{LITERAL_MASK}"'
    if isinstance(node, Bool):
        return "TRUE" if node.value else "FALSE"
    if isinstance(node, Err):
        return node.code
    if isinstance(node, Missing):
        return ""
    if isinstance(node, Name):
        prefix = _sheet_prefix(node.sheet) if node.sheet else ""
        return prefix + node.name
    if isinstance(node, Ref):
        return _render_ref(node, col, row)
    if isinstance(node, Percent):
        return _wrap(node.expr, 7, col, row) + "%"
    if isinstance(node, UnaryOp):
        return node.op + _wrap(node.expr, 6, col, row)
    if isinstance(node, BinOp):
        prec = _prec(node)
        return _wrap(node.left, prec, col, row) + node.op + _wrap(node.right, prec, col, row)
    if isinstance(node, Call):
        args = ",".join(_render_node(arg, col, row) for arg in node.args)
        return f"{node.name}({args})"
    if isinstance(node, ArrayLit):
        rows = [",".join(_render_node(item, col, row) for item in row_items) for row_items in node.rows]
        return "{" + ";".join(rows) + "}"
    return ""


def _wrap_a1(node, parent_prec: int) -> str:
    text = _render_a1_node(node)
    if _prec(node) < parent_prec:
        return f"({text})"
    return text


def _render_a1_node(node) -> str:
    if isinstance(node, Number):
        value = node.value
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(node, String):
        return '"' + str(node.value).replace('"', '""') + '"'
    if isinstance(node, Bool):
        return "TRUE" if node.value else "FALSE"
    if isinstance(node, Err):
        return node.code
    if isinstance(node, Missing):
        return ""
    if isinstance(node, Name):
        prefix = _sheet_prefix(node.sheet) if node.sheet else ""
        return prefix + node.name
    if isinstance(node, Ref):
        return _sheet_prefix(node.sheet) + render_abs_a1(node)
    if isinstance(node, Percent):
        return _wrap_a1(node.expr, 7) + "%"
    if isinstance(node, UnaryOp):
        return node.op + _wrap_a1(node.expr, 6)
    if isinstance(node, BinOp):
        prec = _prec(node)
        return _wrap_a1(node.left, prec) + node.op + _wrap_a1(node.right, prec)
    if isinstance(node, Call):
        args = ",".join(_render_a1_node(arg) for arg in node.args)
        return f"{node.name}({args})"
    if isinstance(node, ArrayLit):
        rows = [",".join(_render_a1_node(item) for item in row_items) for row_items in node.rows]
        return "{" + ";".join(rows) + "}"
    return ""


def render_a1_formula(ast) -> str:
    return _render_a1_node(ast)


def is_shared_child(item: dict, kind: str) -> bool:
    if kind == "dummy":
        return False
    parent = item.get("shared_parent")
    if not parent:
        return False
    return parent.get("col") != item.get("col") or parent.get("row") != item.get("row")


def stored_formula_kind(info: dict) -> str:
    item = info.get("item") or {}
    kind = info.get("kind") or "normal"
    if item.get("formula_type") == "array":
        return "array"
    if kind in {"spill", "array_spill"} or info.get("array_child"):
        return "spill"
    if kind == "dummy":
        return "dummy"
    return "normal"


def formula_text_for_store(info: dict) -> str:
    item = info.get("item") or {}
    kind = info.get("kind") or "normal"
    if kind in {"dummy", "spill"}:
        return item.get("formula") or ""
    if kind == "array_spill" or info.get("array_child"):
        return item.get("formula") or ""
    ast = info.get("ast")
    if info.get("names_resolved") and ast is not None:
        return render_a1_formula(ast)
    if is_shared_child(item, kind) and ast is not None:
        return render_a1_formula(ast)
    return item.get("formula") or info.get("effective") or ""


def formula_r1c1(formula: str, col: int, row: int) -> str:
    if not (formula or "").strip():
        return "="
    try:
        ast = parse_formula(formula)
    except ParseError:
        return "=" + _mask_strings(formula[1:] if formula.startswith("=") else formula)
    return "=" + _render_node(ast, col, row)


def _mask_strings(text: str) -> str:
    out = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == '"':
            index += 1
            while index < length:
                if text[index] == '"':
                    if index + 1 < length and text[index + 1] == '"':
                        index += 2
                        continue
                    index += 1
                    break
                index += 1
            out.append(f'"{LITERAL_MASK}"')
            continue
        out.append(char)
        index += 1
    return "".join(out)


def is_absolute_ref(ref: Ref) -> bool:
    return bool(ref.abs_c1 or ref.abs_r1 or ref.abs_c2 or ref.abs_r2)


def render_abs_a1(ref: Ref) -> str:
    if ref.whole_col:
        left = ("$" if ref.abs_c1 else "") + col_letters(ref.c1)
        right = ("$" if ref.abs_c2 else "") + col_letters(ref.c2)
        return f"{left}:{right}"
    if ref.whole_row:
        left = ("$" if ref.abs_r1 else "") + str(ref.r1)
        right = ("$" if ref.abs_r2 else "") + str(ref.r2)
        return f"{left}:{right}"
    def cell(c, r, abs_c, abs_r):
        return ("$" if abs_c else "") + col_letters(c) + ("$" if abs_r else "") + str(r)
    left = cell(ref.c1, ref.r1, ref.abs_c1, ref.abs_r1)
    right = cell(ref.c2, ref.r2, ref.abs_c2, ref.abs_r2)
    return left if left == right else f"{left}:{right}"


def _criteria_indexes(name: str, n_args: int) -> tuple[int, ...]:
    if name in CRITERIA_FUNS_FIXED:
        return CRITERIA_FUNS_FIXED[name]
    if name in CRITERIA_FUNS_PAIRS_EVEN:
        return tuple(range(0, n_args, 2))
    if name in CRITERIA_FUNS_PAIRS_ODD:
        return tuple(range(1, n_args, 2))
    return ()


def _lookup_indexes(name: str) -> tuple[int, ...]:
    return LOOKUP_FUNS.get(name, ())


def _refs_in(node) -> list[Ref]:
    return list(collect_refs(node)) if node is not None else []


def collect_reference_tables(ast, family_id: str, current_tab: str, known_tabs: set[str]) -> list[dict]:
    found = []
    if ast is None:
        return found

    def visit(node):
        if isinstance(node, Call):
            name = (node.name or "").upper()
            n_args = len(node.args)
            for index in _lookup_indexes(name):
                if index < n_args:
                    for ref in _refs_in(node.args[index]):
                        if is_absolute_ref(ref):
                            found.append(_table_entry(ref, family_id, current_tab, known_tabs, "lookup"))
            for index in _criteria_indexes(name, n_args):
                if index < n_args:
                    for ref in _refs_in(node.args[index]):
                        if is_absolute_ref(ref):
                            found.append(_table_entry(ref, family_id, current_tab, known_tabs, "criteria"))
            for arg in node.args:
                visit(arg)
            return
        if isinstance(node, BinOp):
            visit(node.left)
            visit(node.right)
            return
        if isinstance(node, (UnaryOp, Percent)):
            visit(node.expr)
            return
        if isinstance(node, ArrayLit):
            for row in node.rows:
                for item in row:
                    visit(item)

    visit(ast)
    return found


def _table_entry(ref: Ref, family_id: str, current_tab: str, known_tabs: set[str], role: str) -> dict:
    if ref.sheet:
        tab = resolve_sheet_name(ref.sheet, known_tabs) or ref.sheet
    else:
        tab = current_tab
    return {"tab": tab, "range": render_abs_a1(ref), "used_by": [family_id], "role": role}


def _depends_on_tabs(ast, current_tab: str, known_tabs: set[str]) -> set[str]:
    names = set()
    if ast is None:
        return names
    for ref in collect_read_refs(ast):
        if not ref.sheet:
            continue
        if is_all_sheets(ref):
            names |= {tab for tab in known_tabs if tab != current_tab}
            continue
        resolved = resolve_sheet_name(ref.sheet, known_tabs)
        if resolved and resolved != current_tab:
            names.add(resolved)
        elif resolved is None:
            names.add(ref.sheet)
    return names


def _topo_order(deps: dict, tab_index: dict) -> list:
    indeg = {key: 0 for key in deps}
    reverse = defaultdict(list)
    for key, depset in deps.items():
        for dep in depset:
            if dep in indeg:
                indeg[key] += 1
                reverse[dep].append(key)

    def sort_key(item):
        return (tab_index.get(item[0], 10**9), item[1], item[2], item[0])

    heap = [(sort_key(key), key) for key, n in indeg.items() if n == 0]
    heapq.heapify(heap)
    order = []
    seen = set()
    while heap:
        _sk, key = heapq.heappop(heap)
        if key in seen:
            continue
        seen.add(key)
        order.append(key)
        for nxt in reverse.get(key) or []:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(heap, (sort_key(nxt), nxt))
    return order


def family_kind(infos: list[dict]) -> str:
    kinds = {info["kind"] for info in infos}
    if "array" in kinds or "array_spill" in kinds or any(info.get("array_child") for info in infos):
        return "array"
    if "dummy" in kinds:
        return "dummy"
    if "spill" in kinds:
        return "spill"
    return "normal"


def build_calc_definition(
    raw: dict,
    prepared: list[dict],
    computed: dict,
    game: str,
    roles: dict[str, str] | None = None,
    placements: dict | None = None,
) -> dict:
    roles = roles or {}
    placements = placements or {}
    dialect = raw.get("dialect") or computed.get("dialect") or "excel"
    known_tabs = {tab["name"] for tab in prepared}
    tab_index = {tab["name"]: tab.get("position") or i for i, tab in enumerate(prepared, start=1)}
    status_map = computed.get("status") or {}
    reasons_map = computed.get("reasons") or {}
    deps = computed.get("deps") or {}
    work_by_key = computed.get("work_by_key") or {}

    groups: dict[tuple[str, str], list] = {}
    array_children: list[tuple] = []
    for tab in prepared:
        sheet = tab["name"]
        for addr, info in tab["work"].items():
            item = info["item"]
            key = (sheet, item["col"], item["row"])
            if info.get("array_child") or info["kind"] == "array_spill":
                array_children.append((key, info))
                continue
            if info["kind"] == "spill":
                r1c1 = "=spill"
            elif info["ast"] is not None:
                r1c1 = "=" + _render_node(info["ast"], item["col"], item["row"])
            else:
                source = info.get("effective") or item.get("formula") or ""
                r1c1 = formula_r1c1(source, item["col"], item["row"])
            groups.setdefault((sheet, r1c1), []).append((item["col"], item["row"], info, addr))

    child_to_anchor = {}
    for key, info in array_children:
        child = info.get("array_child") or {}
        anchor_addr = child.get("anchor")
        if not anchor_addr:
            continue
        child_to_anchor[key] = (key[0], anchor_addr)

    families = []
    family_by_cell: dict[tuple, str] = {}
    family_seq = 1
    for tab in prepared:
        sheet = tab["name"]
        tab_groups = [(r1c1, members) for (tab_name, r1c1), members in groups.items() if tab_name == sheet]
        tab_groups.sort(key=lambda item: (min((m[1], m[0]) for m in item[1]), item[0]))
        for r1c1, members in tab_groups:
            members.sort(key=lambda item: (item[1], item[0]))
            infos = [item[2] for item in members]
            coords = [(item[0], item[1]) for item in members]
            for key, info in array_children:
                if key[0] != sheet:
                    continue
                anchor_addr = (child_to_anchor.get(key) or (None, None))[1]
                if any(addr == anchor_addr for _c, _r, _info, addr in members):
                    coords.append((key[1], key[2]))
                    infos.append(info)
                    members.append((key[1], key[2], info, a1(key[1], key[2])))
            coords = sorted(set(coords), key=lambda item: (item[1], item[0]))
            family_id = f"f{family_seq}"
            family_seq += 1
            anchor_col, anchor_row = coords[0]
            functions = sorted({name for info in infos for name in (info.get("functions") or set())})
            depends = set()
            for info in infos:
                depends |= _depends_on_tabs(info.get("ast"), sheet, known_tabs)
            cells = compact_coords(coords)
            family = {
                "id": family_id,
                "tab": sheet,
                "anchor": a1(anchor_col, anchor_row),
                "cells": ",".join(cells),
                "cell_count": len(coords),
                "r1c1": r1c1,
                "functions": functions,
                "kind": family_kind(infos),
                "depends_on_tabs": sorted(depends),
            }
            families.append(family)
            for col, row, _info, _addr in members:
                family_by_cell[(sheet, col, row)] = family_id

    ref_tables_raw = []
    for tab in prepared:
        sheet = tab["name"]
        for addr, info in tab["work"].items():
            item = info["item"]
            fam_id = family_by_cell.get((sheet, item["col"], item["row"]))
            if not fam_id:
                continue
            ref_tables_raw.extend(
                collect_reference_tables(info.get("ast"), fam_id, sheet, known_tabs)
            )
    merged_tables = {}
    for item in ref_tables_raw:
        key = (item["tab"], item["range"], item["role"])
        found = merged_tables.get(key)
        if found is None:
            merged_tables[key] = {
                "tab": item["tab"],
                "range": item["range"],
                "role": item["role"],
                "used_by": list(item["used_by"]),
            }
        else:
            for fam in item["used_by"]:
                if fam not in found["used_by"]:
                    found["used_by"].append(fam)
    reference_tables = []
    for key in sorted(merged_tables):
        item = merged_tables[key]
        item["used_by"] = sorted(item["used_by"])
        reference_tables.append(item)

    tab_dep: dict[str, set[str]] = {tab["name"]: set() for tab in prepared}
    local_blocked: dict[str, dict[str, int]] = {tab["name"]: {} for tab in prepared}
    local_ok: dict[str, bool] = {}
    for tab in prepared:
        sheet = tab["name"]
        mismatch = unsupported = uncomparable = 0
        reasons_count: dict[str, int] = {}
        for addr, info in tab["work"].items():
            item = info["item"]
            key = (sheet, item["col"], item["row"])
            st = status_map.get(key, "unsupported")
            if st == "mismatch":
                mismatch += 1
                reasons_count["mismatch"] = reasons_count.get("mismatch", 0) + 1
            elif st == "uncomparable":
                uncomparable += 1
                reasons_count["uncomparable"] = reasons_count.get("uncomparable", 0) + 1
            elif st == "unsupported":
                unsupported += 1
                reason = reasons_map.get(key, "unsupported")
                reasons_count[reason] = reasons_count.get(reason, 0) + 1
            ast = info.get("ast")
            tab_dep[sheet] |= {name for name in _depends_on_tabs(ast, sheet, known_tabs) if name in known_tabs}
        local_ok[sheet] = mismatch == 0 and unsupported == 0 and uncomparable == 0
        local_blocked[sheet] = reasons_count

    adoptable = {name: local_ok[name] for name in local_ok}
    changed = True
    while changed:
        changed = False
        for name, deps_tabs in tab_dep.items():
            if not adoptable.get(name):
                continue
            for dep in deps_tabs:
                if not adoptable.get(dep, False):
                    adoptable[name] = False
                    changed = True
                    break

    tabs_out = []
    for tab in prepared:
        sheet = tab["name"]
        blocked = dict(local_blocked[sheet])
        if not adoptable.get(sheet) and local_ok.get(sheet):
            blocked_deps = [dep for dep in sorted(tab_dep[sheet]) if not adoptable.get(dep, False)]
            if blocked_deps:
                blocked["depends_on_blocked"] = len(blocked_deps)
        elif not adoptable.get(sheet):
            blocked_deps = [dep for dep in sorted(tab_dep[sheet]) if not adoptable.get(dep, False)]
            if blocked_deps:
                blocked["depends_on_blocked"] = blocked.get("depends_on_blocked", 0) + len(blocked_deps)
        input_coords = [(col, row) for (col, row) in tab["inputs"]]
        blank_runs = tab.get("blank_runs")
        fam_ids = []
        for family in families:
            if family["tab"] == sheet:
                fam_ids.append(family["id"])
        placement = placements.get(sheet)
        missing_refs = 0
        for _addr, info in tab["work"].items():
            if ast_has_missing_sheet(info.get("ast"), known_tabs):
                missing_refs += 1
        tab_out = {
            "name": sheet,
            "calc_role": roles.get(sheet) or "none",
            "placement": placement,
            "adoptable": bool(adoptable.get(sheet)),
            "blocked_reasons": {key: int(value) for key, value in sorted(blocked.items()) if value},
            "input_ranges": compact_coords(input_coords, blank_runs),
            "families": fam_ids,
        }
        if missing_refs:
            tab_out["notes"] = {"missing_sheet_refs": int(missing_refs)}
        tabs_out.append(tab_out)

    results = []
    for family in families:
        results.append({"tab": family["tab"], "cells": family["cells"], "family": family["id"]})

    graph = getattr(deps, "graph", None)
    if graph is not None and set(work_by_key) <= graph.keyset:
        # 2026-12-02 (NEXT 0b): the same edge count and order as the per-cell sets below, without building them.
        edges = graph.edge_count()
        order, _left = graph.topo(graph.keys, sort_key=lambda item: (tab_index.get(item[0], 10**9), item[1], item[2], item[0]))
    else:
        formula_deps = {key: set(depset) for key, depset in deps.items()}
        for key in work_by_key:
            formula_deps.setdefault(key, set())
        edges = sum(len(depset) for depset in formula_deps.values())
        order = _topo_order(formula_deps, tab_index)
    order_addrs = [f"{sheet}!{a1(col, row)}" for sheet, col, row in order]
    order_hash = hashlib.sha256(
        json.dumps(order_addrs, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    doc = {
        "kind": "calc_definition",
        "schema_version": "1",
        "engine_version": ENGINE_VERSION,
        "workbook": {
            "sha256": raw.get("sha256") or "",
            "dialect": dialect,
            "game": game,
        },
        "tabs": tabs_out,
        "families": families,
        "reference_tables": reference_tables,
        "results": results,
        "graph": {"edges": int(edges), "order_hash": order_hash},
    }
    doc["definition_hash"] = definition_hash_for(doc)
    return doc


def _names_by_sheet(prepared: list[dict]) -> dict:
    return {tab["name"]: parse_defined_names(tab["defined_names"]) for tab in prepared if tab.get("defined_names")}


def formula_graph(prepared: list[dict]) -> tuple[dict, dict, dict, dict]:
    dims = {tab["name"]: (tab["max_col"], tab["max_row"]) for tab in prepared}
    names_by_sheet = _names_by_sheet(prepared)
    formula_by_col: dict[tuple, list] = defaultdict(list)
    work_by_key = {}
    for tab in prepared:
        sheet = tab["name"]
        for addr, info in tab["work"].items():
            item = info["item"]
            key = (sheet, item["col"], item["row"])
            work_by_key[key] = (tab, info)
            formula_by_col[(sheet, item["col"])].append(item["row"])
    for rows in formula_by_col.values():
        rows.sort()
    graph = RangeGraph(formula_by_col, work_by_key)
    for key, (tab, info) in work_by_key.items():
        if info["kind"] == "spill":
            anchor_addr = info.get("anchor_addr") or _nearest_anchor(tab["work"], key[1], key[2])
            if anchor_addr:
                item = tab["work"][anchor_addr]["item"]
                graph.add_single(key, (tab["name"], item["col"], item["row"]))
            continue
        child = info.get("array_child")
        if child:
            anchor = tab["cells"][child["anchor"]]
            graph.add_single(key, (tab["name"], anchor["col"], anchor["row"]))
            continue
        ast = info.get("ast")
        if ast is None:
            continue
        add_ref_reads(graph, key, ast, names_by_sheet.get(key[0]), dims)
    graph.finish()
    # Read-only views with the old dict shapes; transitive walks use .graph (down/up) instead of expanding ranges.
    deps = DepsView(graph)
    reverse = ReverseView(graph)
    return work_by_key, deps, reverse, dims


def dependents_of_input(prepared: list[dict], sheet: str, col: int, row: int) -> set:
    work_by_key, _deps, reverse, dims = formula_graph(prepared)
    names_by_sheet = _names_by_sheet(prepared)
    known = set(dims)
    affected = set()
    for key, (_tab, info) in work_by_key.items():
        ast = info.get("ast")
        if ast is None:
            continue
        for ref in collect_read_refs(ast, names_by_sheet.get(key[0])):
            if ref.sheet is None:
                target = key[0]
            elif is_all_sheets(ref):
                target = sheet
            else:
                target = resolve_sheet_name(ref.sheet, known)
                if target is None:
                    continue
            if target != sheet:
                continue
            c1, c2, r1, r2 = ref.c1, ref.c2, ref.r1, ref.r2
            max_col, max_row = dims.get(target, (1, 1))
            if ref.whole_col:
                r1, r2 = 1, max(max_row, 1)
            if ref.whole_row:
                c1, c2 = 1, max(max_col, 1)
            if min(c1, c2) <= col <= max(c1, c2) and min(r1, r2) <= row <= max(r1, r2):
                affected.add(key)
    return set(affected) | reverse.graph.down(affected)


def cell_family_map(definition: dict) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    for family in definition.get("families") or []:
        sheet = family.get("tab") or ""
        for part in (family.get("cells") or "").split(","):
            part = part.strip()
            if not part:
                continue
            if ":" in part:
                for col, row in expand_ref(part):
                    out[(sheet, a1(col, row))] = family["id"]
            else:
                out[(sheet, part)] = family["id"]
    return out


def _cache_kind_for_store(kind: str | None) -> str:
    if kind == "bool":
        return "boolean"
    if kind == "number":
        return "number"
    if kind == "text":
        return "string"
    if kind == "error":
        return "error"
    return "blank"


def _range_extent(text: str) -> tuple[int, int]:
    max_col = 1
    max_row = 1
    raw = (text or "").replace("$", "")
    if not raw:
        return max_col, max_row
    for part in raw.split(":"):
        loc = parse_a1(part)
        if loc is None:
            continue
        max_col = max(max_col, loc[0])
        max_row = max(max_row, loc[1])
    return max_col, max_row


def _apply_tab_extent(tab: dict, meta: dict, formulas: list[dict]) -> None:
    max_col = int(tab.get("max_col") or 1)
    max_row = int(tab.get("max_row") or 1)
    for part in meta.get("input_ranges") or []:
        col, row = _range_extent(part)
        max_col = max(max_col, col)
        max_row = max(max_row, row)
    sheet = meta.get("name") or tab.get("name")
    for item in formulas:
        if item.get("tab") != sheet:
            continue
        loc = parse_a1(item.get("addr") or "")
        if loc is not None:
            max_col = max(max_col, loc[0])
            max_row = max(max_row, loc[1])
        ref = item.get("array_ref") or ""
        if ref:
            col, row = _range_extent(ref)
            max_col = max(max_col, col)
            max_row = max(max_row, row)
    tab["max_col"] = max_col
    tab["max_row"] = max_row


def reconstruct_prepared(definition: dict, formulas: list[dict], inputs: list[dict]) -> list[dict]:
    fam_by_id = {item["id"]: item for item in definition.get("families") or []}
    tabs_meta = definition.get("tabs") or []
    cells_by_tab: dict[str, dict] = {item["name"]: {} for item in tabs_meta}
    for item in inputs:
        if item.get("kind") == "blank":
            continue
        sheet = item["tab"]
        col = int(item["col"])
        row = int(item["row"])
        addr = a1(col, row)
        value = decode_value(item.get("kind"), item.get("num"), item.get("txt"))
        cache_kind = _cache_kind_for_store(item.get("kind"))
        cells_by_tab.setdefault(sheet, {})[addr] = {
            "addr": addr,
            "col": col,
            "row": row,
            "formula": "",
            "formula_type": "",
            "si": "",
            "array_ref": "",
            "has_formula": False,
            "cache": value,
            "cache_kind": cache_kind,
            "has_cache": item.get("kind") not in (None, "blank"),
            "cell_type": "",
            "shared_parent": None,
        }
    for item in formulas:
        sheet = item["tab"]
        addr = item["addr"]
        loc = parse_a1(addr)
        if loc is None:
            continue
        col, row = loc
        fam = fam_by_id.get(item.get("family_id") or "")
        kind = item.get("kind") or ""
        array_ref = item.get("array_ref") or ""
        formula_text = item.get("formula_text") or ""
        formula_type = ""
        if kind == "array":
            formula_type = "array"
            if not array_ref and fam:
                array_ref = (fam.get("cells") or "").split(",", 1)[0]
        elif kind == "spill" and not formula_text.strip():
            formula_type = "array_spill"
        elif fam and fam.get("kind") == "array" and addr == fam.get("anchor"):
            formula_type = "array"
            if not array_ref:
                array_ref = (fam.get("cells") or "").split(",", 1)[0]
        cells_by_tab.setdefault(sheet, {})[addr] = {
            "addr": addr,
            "col": col,
            "row": row,
            "formula": formula_text,
            "formula_type": formula_type,
            "si": "",
            "array_ref": array_ref,
            "has_formula": True,
            "cache": None,
            "cache_kind": "blank",
            "has_cache": False,
            "cell_type": "",
            "shared_parent": None,
        }
    prepared = []
    for meta in tabs_meta:
        name = meta["name"]
        tab = prepare_tab({"name": name, "cells": cells_by_tab.get(name) or {}})
        _apply_tab_extent(tab, meta, formulas)
        prepared.append(tab)
    return prepared


def ref_signature(ref: Ref) -> tuple:
    return (
        ref.sheet,
        ref.c1,
        ref.r1,
        ref.c2,
        ref.r2,
        bool(ref.abs_c1),
        bool(ref.abs_r1),
        bool(ref.abs_c2),
        bool(ref.abs_r2),
        bool(ref.whole_col),
        bool(ref.whole_row),
    )


def work_ref_map(prepared: list[dict]) -> dict:
    out = {}
    for tab in prepared:
        sheet = tab["name"]
        for addr, info in tab["work"].items():
            ast = info.get("ast")
            refs = tuple(ref_signature(ref) for ref in (collect_refs(ast) if ast is not None else []))
            child = info.get("array_child")
            child_sig = None
            if child:
                child_sig = (child.get("anchor"), int(child.get("dcol") or 0), int(child.get("drow") or 0))
            out[(sheet, addr)] = (info.get("kind"), refs, child_sig)
    return out


def input_value_map(prepared: list[dict]) -> dict:
    out = {}
    for tab in prepared:
        sheet = tab["name"]
        for (col, row), value in tab["inputs"].items():
            if is_blank(value):
                continue
            out[(sheet, int(col), int(row))] = encode_value(value)
    return out


def is_protected_cell(formulas: list[dict], tab: str, col: int, row: int) -> bool:
    addr = a1(col, row)
    for item in formulas:
        if item.get("tab") != tab:
            continue
        if item.get("addr") == addr:
            return True
        ref = item.get("array_ref") or ""
        if not ref:
            continue
        for c, r in expand_ref(ref):
            if c == col and r == row:
                return True
    return False


def load_prepared(path) -> tuple[dict, list[dict]]:
    raw = read_xlsx(path, 1)
    prepared = [prepare_tab(tab) for tab in raw["tabs"]]
    for index, tab in enumerate(prepared, start=1):
        tab["position"] = index
    return raw, prepared


# Formula rules (D91): one stored row per family, expanded to cells on read.


def shift_ast(node, dcol: int, drow: int):
    """The same formula filled dcol columns right and drow rows down (relative parts move)."""
    if isinstance(node, Ref):
        def move(value: int, absolute: bool, delta: int, fixed: bool) -> int:
            return value if (absolute or fixed) else value + delta

        c1 = move(node.c1, node.abs_c1, dcol, node.whole_row)
        c2 = move(node.c2, node.abs_c2, dcol, node.whole_row)
        r1 = move(node.r1, node.abs_r1, drow, node.whole_col)
        r2 = move(node.r2, node.abs_r2, drow, node.whole_col)
        if min(c1, c2) < 1 or min(r1, r2) < 1:
            raise ValueError("shifted_out_of_sheet")
        return Ref(node.sheet, c1, r1, c2, r2, node.abs_c1, node.abs_r1, node.abs_c2, node.abs_r2, node.whole_col, node.whole_row)
    if isinstance(node, Call):
        return Call(node.name, [shift_ast(arg, dcol, drow) for arg in node.args])
    if isinstance(node, BinOp):
        return BinOp(node.op, shift_ast(node.left, dcol, drow), shift_ast(node.right, dcol, drow))
    if isinstance(node, UnaryOp):
        return UnaryOp(node.op, shift_ast(node.expr, dcol, drow))
    if isinstance(node, Percent):
        return Percent(shift_ast(node.expr, dcol, drow))
    if isinstance(node, ArrayLit):
        return ArrayLit([[shift_ast(item, dcol, drow) for item in row] for row in node.rows])
    return node


def _canonical(text: str) -> str | None:
    try:
        return render_a1_formula(parse_formula(text))
    except (ParseError, ValueError, RecursionError):
        return None


def rule_text_at(anchor_ast, anchor: tuple[int, int], cell: tuple[int, int]) -> str | None:
    try:
        return render_a1_formula(shift_ast(anchor_ast, cell[0] - anchor[0], cell[1] - anchor[1]))
    except ValueError:
        return None


def split_rule_cells(anchor_text: str, anchor_addr: str, cells: list[tuple[int, int, str]]) -> tuple[list, list]:
    """cells = [(col, row, stored_text)]. Returns (rule_cells, exceptions): a cell joins the rule
    only when filling the anchor formula to it gives the same formula as the sheet."""
    loc = parse_a1(anchor_addr)
    try:
        anchor_ast = parse_formula(anchor_text)
    except (ParseError, RecursionError):
        return [], list(cells)
    if loc is None:
        return [], list(cells)
    rule, exceptions = [], []
    for col, row, text in cells:
        own = _canonical(text)
        filled = rule_text_at(anchor_ast, loc, (col, row))
        if own is not None and filled is not None and own == filled:
            rule.append((col, row))
        else:
            exceptions.append((col, row, text))
    return rule, exceptions


def expand_rule(rule: dict) -> list[dict]:
    loc = parse_a1(rule["anchor"])
    anchor_ast = parse_formula(rule["formula_text"])
    out = []
    for part in (rule.get("cells") or "").split(","):
        part = part.strip()
        if not part:
            continue
        for col, row in expand_ref(part):
            text = rule_text_at(anchor_ast, loc, (col, row))
            if text is None:
                continue
            array = (rule.get("kind") or "normal") == "array1"
            out.append(
                {
                    "tab": rule["tab"],
                    "addr": a1(col, row),
                    "family_id": rule["family_id"],
                    "formula_text": text,
                    "array_ref": a1(col, row) if array else "",
                    "kind": "array" if array else "normal",
                }
            )
    return out
