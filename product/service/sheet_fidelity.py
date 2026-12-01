"""Recompute workbook formulas and compare cached values. Counts and addresses only."""

from __future__ import annotations

import argparse
import hashlib
from bisect import bisect_left, bisect_right
from dataclasses import replace
import io
import json
import sys
import zipfile
from collections import Counter, defaultdict, deque
from pathlib import Path
from xml.etree import ElementTree

from product.service.formula import ENGINE_FUNCTIONS
from product.service.formula.evaluate import (
    Context,
    NeedCell,
    ast_has_missing_sheet,
    eval_node,
    json_to_value,
    normalize_result,
)
from product.service.formula.functions import DISPLAY_SET, SUPPORTED_SET
from product.service.formula.parser import ParseError, collect_names, collect_refs, parse_formula, shift_node
from product.service.formula.references import (
    collect_read_refs,
    has_names,
    is_all_sheets,
    parse_defined_names,
    substitute_names,
)
from product.service.formula.values import (
    Array,
    BLANK,
    ExcelError,
    Range,
    Unsupported,
    a1,
    cell_read_value,
    col_num,
    fidelity_match,
    is_unsupported,
    parse_a1,
    resolve_sheet_name,
)
from product.service.sheet_inventory import (
    DUMMY_HEAD_RE,
    GAMES,
    MAX_MEMBER_BYTES,
    MAX_TOTAL_BYTES,
    InventoryError,
    _check_zip_size,
    _parse_excel_string,
    add_run,
    extract_functions,
    formula_body,
    normalize_runs,
    split_bare_cells,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "var" / "sheet-fidelity.json"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
STATUSES = ("match", "mismatch", "unsupported", "uncomparable", "display_only", "spill_of")
SPILL_LITERAL = '"COMPUTED_VALUE"'
UNSUPPORTED_KEEP = {
    "circular",
    "xlookup_mode",
    "defined_name",
    "parse",
    "spill_anchor_missing",
}
_EXTRACT_CACHE: dict[str, tuple] = {}


def _extract_cached(text: str) -> tuple:
    cached = _EXTRACT_CACHE.get(text)
    if cached is None:
        cached = extract_functions(text)
        _EXTRACT_CACHE[text] = cached
    names, future, sheets_only = cached
    return set(names), future, sheets_only


class FidelityError(Exception):
    """Sized or format failure for one workbook index."""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _is_tag(tag: str, name: str) -> bool:
    return tag == name or tag.endswith("}" + name)


def _children(el, name: str):
    return [child for child in list(el) if _local(child.tag) == name]


def _find(el, name: str):
    for child in list(el):
        if _local(child.tag) == name:
            return child
    return None


def _iter_named(el, name: str):
    for node in el.iter():
        if _local(node.tag) == name:
            yield node


def _rel_id(el) -> str:
    return el.attrib.get(REL_ID) or el.attrib.get("id") or ""


def _text(el) -> str:
    if el is None:
        return ""
    return "".join(el.itertext())


def _zip_part(names: set[str], target: str) -> str:
    if not target:
        return ""
    if target.startswith("/"):
        part = target[1:]
    elif target.startswith("xl/"):
        part = target
    else:
        part = "xl/" + target.lstrip("/")
    if part in names:
        return part
    return ""


def _load_rels(book: zipfile.ZipFile, names: set[str]) -> dict[str, str]:
    path = "xl/_rels/workbook.xml.rels"
    if path not in names:
        return {}
    root = ElementTree.fromstring(book.read(path))
    rels = {}
    for rel in list(root):
        rel_id = rel.attrib.get("Id") or ""
        target = rel.attrib.get("Target") or ""
        if rel_id:
            rels[rel_id] = target
    return rels


def _shared_strings(book: zipfile.ZipFile, names: set[str]) -> list[str]:
    if "xl/sharedStrings.xml" not in names:
        return []
    root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
    values = []
    for item in root:
        if not _is_tag(item.tag, "si"):
            continue
        texts = []
        for node in item.iter():
            if _is_tag(node.tag, "t"):
                texts.append(node.text or "")
        values.append("".join(texts))
    return values


def dummy_literal(formula: str) -> str | None:
    body = formula_body(formula)
    match = DUMMY_HEAD_RE.search(body)
    if not match:
        return None
    cursor = match.end()
    length = len(body)
    while cursor < length and body[cursor].isspace():
        cursor += 1
    parsed = _parse_excel_string(body, cursor)
    if parsed is None:
        return None
    inner, _end = parsed
    return inner


def unwrap_formula(formula: str) -> tuple[str, str]:
    inner = dummy_literal(formula)
    if inner is None:
        return "normal", formula
    if inner == SPILL_LITERAL or inner == "COMPUTED_VALUE":
        return "spill", formula
    text = inner if inner.startswith("=") else "=" + inner
    return "dummy", text


def parse_cache(cell_type: str, value_text: str, inline_text: str, strings: list[str], has_value: bool):
    if not has_value and not inline_text:
        return None, "blank", False
    if cell_type == "s":
        try:
            return strings[int(value_text)], "string", True
        except (ValueError, IndexError):
            return value_text, "string", True
    if cell_type == "inlineStr":
        return inline_text, "string", True
    if cell_type == "str":
        return value_text, "string", True
    if cell_type == "b":
        return value_text not in ("0", "false", "FALSE", ""), "boolean", True
    if cell_type == "e":
        return ExcelError(value_text or "#N/A"), "error", True
    if value_text == "" and not inline_text:
        return None, "blank", False
    try:
        return float(value_text), "number", True
    except (TypeError, ValueError):
        return value_text, "string", True


def ref_bounds(text: str) -> tuple[int, int, int, int] | None:
    """(c1, r1, c2, r2) of the cells expand_ref(text) lists, without listing them; None where it lists none.
    A 2000 x 1216 input range is 2.4M cells (speed, 2026-12-01)."""
    raw = (text or "").strip()
    if not raw:
        return None
    if ":" in raw:
        left, right = raw.split(":", 1)
        a = parse_a1(left)
        b = parse_a1(right)
        if a is None or b is None:
            return None
        c1, c2 = sorted((a[0], b[0]))
        r1, r2 = sorted((a[1], b[1]))
        return c1, r1, c2, r2
    loc = parse_a1(raw)
    return (loc[0], loc[1], loc[0], loc[1]) if loc else None


def expand_ref(text: str) -> list[tuple[int, int]]:
    raw = (text or "").strip()
    if not raw:
        return []
    if ":" in raw:
        left, right = raw.split(":", 1)
        a = parse_a1(left)
        b = parse_a1(right)
        if a is None or b is None:
            return []
        c1, r1 = a
        c2, r2 = b
        if c1 > c2:
            c1, c2 = c2, c1
        if r1 > r2:
            r1, r2 = r2, r1
        return [(c, r) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]
    loc = parse_a1(raw)
    return [loc] if loc else []


def empty_status_counts() -> dict[str, int]:
    counts = {key: 0 for key in STATUSES}
    counts["formula_cells"] = 0
    return counts


def _sheet_state(_raw: str) -> str:
    return "visible"


def read_xlsx(path: Path, index: int) -> dict:
    if not path.is_file():
        raise FidelityError(f"missing workbook: {index}")
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise FidelityError(f"missing workbook: {index}") from exc
    digest = hashlib.sha256(raw_bytes).hexdigest()
    try:
        book = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except (zipfile.BadZipFile, OSError) as exc:
        raise FidelityError(f"not an xlsx: {index}") from exc
    with book:
        names = {name.replace("\\", "/") for name in book.namelist()}
        try:
            _check_zip_size(book, index, MAX_MEMBER_BYTES, MAX_TOTAL_BYTES)
        except InventoryError as exc:
            raise FidelityError(str(exc)) from exc
        if "xl/workbook.xml" not in names:
            raise FidelityError(f"not an xlsx: {index}")
        workbook_root = ElementTree.fromstring(book.read("xl/workbook.xml"))
        rels = _load_rels(book, names)
        strings = _shared_strings(book, names)
        sheets_el = None
        for child in workbook_root:
            if _is_tag(child.tag, "sheets"):
                sheets_el = child
                break
        sheet_nodes = _children(sheets_el, "sheet") if sheets_el is not None else []
        global_names, local_names = _defined_names(workbook_root)
        tabs = []
        saw_xludf = False
        for position, node in enumerate(sheet_nodes, start=1):
            name = node.attrib.get("name") or ""
            part = _zip_part(names, rels.get(_rel_id(node), ""))
            cells, sheet_xludf, merges, bare = (
                _read_sheet(book, names, part, strings) if part else ({}, False, [], {})
            )
            saw_xludf = saw_xludf or sheet_xludf
            tab_out = {
                "name": name,
                "position": position,
                "cells": cells,
                "merges": merges,
            }
            if bare:
                tab_out["blank_runs"] = bare
            scoped = dict(global_names)
            scoped.update(local_names.get(position - 1) or {})
            if scoped:
                tab_out["defined_names"] = scoped
            tabs.append(tab_out)
        dialect = _detect_dialect(names, saw_xludf)
        return {"sha256": digest, "tabs": tabs, "dialect": dialect}


def _defined_names(workbook_root) -> tuple[dict[str, str], dict[int, dict[str, str]]]:
    """Workbook named ranges: global {name: target} and sheet-local {sheet index: {name: target}}.

    Built-in names (_xlnm.*: filter ranges, print areas) are not formula names and are skipped.
    """
    global_names: dict[str, str] = {}
    local_names: dict[int, dict[str, str]] = {}
    holder = None
    for child in workbook_root:
        if _is_tag(child.tag, "definedNames"):
            holder = child
            break
    if holder is None:
        return global_names, local_names
    for node in _children(holder, "definedName"):
        name = (node.attrib.get("name") or "").strip()
        target = (node.text or "").strip()
        if not name or not target or name.lower().startswith("_xlnm."):
            continue
        local = node.attrib.get("localSheetId")
        if local is not None and local.strip().isdigit():
            local_names.setdefault(int(local), {})[name] = target
        else:
            global_names[name] = target
    return global_names, local_names


def _detect_dialect(names: set[str], saw_xludf: bool) -> str:
    if "docProps/app.xml" not in names:
        return "google_sheets"
    if saw_xludf:
        return "google_sheets"
    return "excel"


def _elem_text(el) -> str:
    if el is None:
        return ""
    text = el.text
    if text and not len(el):
        return text
    return "".join(el.itertext())


def _in_runs(runs: dict[int, list[tuple[int, int]]], col: int, row: int) -> bool:
    for a, b in runs.get(row) or ():
        if a <= col <= b:
            return True
        if a > col:
            return False
    return False


def _read_sheet(
    book: zipfile.ZipFile, names: set[str], part: str, strings: list[str], keep_bare: bool = False
) -> tuple[dict, bool, list[str], dict]:
    """(cells, saw_xludf, merges, blank_runs). A bare cell (attributes only: no type, no value, no formula) is not
    made a cell item; its coordinate goes into blank_runs (row -> sorted (first col, last col) runs). The tab extent
    and the definition's input ranges still count it (_prepare_tab, build_calc_definition), and every reader of
    `cells` skips such an item anyway (no text, no number, no formula). Where a bare cell could change a result (an
    array formula's range covers it, or its address repeats) the sheet is read again the old way (keep_bare)."""
    data = book.read(part)
    raw_runs: dict[int, list[list[int]]] = {}
    if not keep_bare:
        data, raw_runs = split_bare_cells(data)
    root = ElementTree.fromstring(data)
    del data
    sheet_data = None
    merges: list[str] = []
    for child in root:
        if _is_tag(child.tag, "sheetData"):
            sheet_data = child
        elif _is_tag(child.tag, "mergeCells"):
            for merge in child:
                if _is_tag(merge.tag, "mergeCell"):
                    ref = merge.attrib.get("ref") or ""
                    if ref:
                        merges.append(ref)
    cells = {}
    shared_parents: dict[str, dict] = {}
    saw_xludf = False
    if sheet_data is None:
        return cells, False, merges, normalize_runs(raw_runs)
    pending = []
    for row in sheet_data:
        if not _is_tag(row.tag, "row"):
            continue
        for cell in row:
            if not _is_tag(cell.tag, "c"):
                continue
            addr = cell.attrib.get("r") or ""
            loc = parse_a1(addr)
            if loc is None:
                continue
            col, row_n = loc
            if not keep_bare and not len(cell) and "t" not in cell.attrib:
                add_run(raw_runs, col, row_n)
                continue
            formula_el = value_el = inline = None
            for child in cell:
                tag = child.tag
                if _is_tag(tag, "f"):
                    formula_el = child
                elif _is_tag(tag, "v"):
                    value_el = child
                elif _is_tag(tag, "is"):
                    inline = child
            formula_type = ""
            si = ""
            array_ref = ""
            formula_text = ""
            if formula_el is not None:
                formula_type = formula_el.attrib.get("t") or ""
                si = formula_el.attrib.get("si") or ""
                array_ref = formula_el.attrib.get("ref") or ""
                formula_text = _elem_text(formula_el)
                if formula_text and "__xludf" in formula_text.lower():
                    saw_xludf = True
                if formula_type == "shared" and formula_text.strip():
                    shared_parents[si] = {"formula": formula_text, "addr": addr, "col": col, "row": row_n}
            inline_text = _elem_text(inline) if inline is not None else ""
            value_text = _elem_text(value_el) if value_el is not None else ""
            has_value = value_el is not None or inline is not None
            cell_type = cell.attrib.get("t") or ""
            cache, cache_kind, has_cache = parse_cache(
                cell_type, value_text, inline_text, strings, has_value
            )
            item = {
                "addr": addr,
                "col": col,
                "row": row_n,
                "formula": formula_text,
                "formula_type": formula_type,
                "si": si,
                "array_ref": array_ref,
                "has_formula": formula_el is not None,
                "cache": cache,
                "cache_kind": cache_kind,
                "has_cache": has_cache,
                "cell_type": cell_type,
            }
            cells[addr] = item
            pending.append(item)
    for item in pending:
        if item["formula_type"] == "shared" and not item["formula"].strip():
            parent = shared_parents.get(item["si"])
            if parent:
                item["formula"] = parent["formula"]
                item["shared_parent"] = parent
            else:
                item["shared_parent"] = None
        elif item["formula_type"] == "shared":
            item["shared_parent"] = shared_parents.get(item["si"]) or {
                "formula": item["formula"],
                "addr": item["addr"],
                "col": item["col"],
                "row": item["row"],
            }
        else:
            item["shared_parent"] = None
    runs = normalize_runs(raw_runs)
    if runs and _bare_matters(cells, runs):
        return _read_sheet(book, names, part, strings, keep_bare=True)
    return cells, saw_xludf, merges, runs


def _bare_matters(cells: dict, runs: dict[int, list[tuple[int, int]]]) -> bool:
    """A bare cell shares an address with a real one (the later one wins), or an array formula's range covers it
    (it becomes an array child): read the sheet the old way."""
    for item in cells.values():
        if _in_runs(runs, item["col"], item["row"]):
            return True
        if item["formula_type"] == "array" and item["array_ref"]:
            for col, row in expand_ref(item["array_ref"]):
                if _in_runs(runs, col, row):
                    return True
    return False


def _input_value(item: dict):
    if not item["has_cache"]:
        return BLANK
    if item["cache_kind"] == "blank" or item["cache"] is None:
        return BLANK
    return item["cache"]


def _prepare_tab(tab: dict) -> dict:
    name = tab["name"]
    cells = tab["cells"]
    inputs = {}
    max_col = 1
    max_row = 1
    for item in cells.values():
        max_col = max(max_col, item["col"])
        max_row = max(max_row, item["row"])
    array_children = {}
    for item in cells.values():
        if not item["has_formula"]:
            continue
        if item["formula_type"] == "array" and item["array_ref"]:
            for col, row in expand_ref(item["array_ref"]):
                addr = a1(col, row)
                if addr == item["addr"]:
                    continue
                array_children[addr] = {
                    "anchor": item["addr"],
                    "dcol": col - item["col"],
                    "drow": row - item["row"],
                }
                if addr not in cells:
                    cells[addr] = {
                        "addr": addr,
                        "col": col,
                        "row": row,
                        "formula": "",
                        "formula_type": "array_spill",
                        "si": "",
                        "array_ref": "",
                        "has_formula": True,
                        "cache": None,
                        "cache_kind": "blank",
                        "has_cache": False,
                        "cell_type": "",
                        "shared_parent": None,
                    }
                    max_col = max(max_col, col)
                    max_row = max(max_row, row)
                else:
                    cells[addr]["has_formula"] = True
                    if not cells[addr].get("formula"):
                        cells[addr]["formula_type"] = cells[addr]["formula_type"] or "array_spill"
    for addr, item in cells.items():
        max_col = max(max_col, item["col"])
        max_row = max(max_row, item["row"])
        if item["has_formula"]:
            continue
        inputs[(item["col"], item["row"])] = _input_value(item)
    blank_runs = tab.get("blank_runs") or {}
    if blank_runs:
        # bare cells: blank inputs that only widen the extent and the input ranges (never a value)
        max_row = max(max_row, max(blank_runs))
        max_col = max(max_col, max(runs[-1][1] for runs in blank_runs.values()))
    work = {}
    parsed_source: dict[str, object] = {}
    defined = dict(tab.get("defined_names") or {})
    names_ast = parse_defined_names(defined) if defined else {}
    for addr, item in cells.items():
        if not item["has_formula"]:
            continue
        kind, effective = unwrap_formula(item["formula"]) if item["formula"] else ("normal", "")
        if item.get("formula_type") == "array_spill" or addr in array_children:
            if addr in array_children:
                kind = "array_spill"
        parent = item.get("shared_parent")
        ast = None
        parse_reason = None
        names_resolved = False
        if kind == "spill":
            ast = None
        elif kind == "array_spill":
            ast = None
        else:
            source = effective
            dcol = drow = 0
            if parent and kind != "dummy":
                dcol = item["col"] - parent["col"]
                drow = item["row"] - parent["row"]
                source = parent["formula"] if not effective else effective
                if kind == "normal":
                    source = parent["formula"]
            if kind == "dummy":
                source = effective
                dcol = drow = 0
            try:
                base = parsed_source.get(source or "0")
                if base is None:
                    base = parse_formula(source or "0")
                    parsed_source[source or "0"] = base
                ast = shift_node(base, dcol, drow) if dcol or drow else base
                if names_ast and has_names(ast):
                    ast = substitute_names(ast, names_ast)
                    names_resolved = True
            except ParseError:
                parse_reason = "parse"
                ast = None
        names, _future, _sheets = _extract_cached(item["formula"] or effective)
        if kind == "dummy" and effective:
            more, _, _ = _extract_cached(effective)
            names |= more
        work[addr] = {
            "item": item,
            "kind": kind,
            "effective": effective,
            "ast": ast,
            "parse_reason": parse_reason,
            "functions": names,
            "array_child": array_children.get(addr),
        }
        if names_resolved:
            work[addr]["names_resolved"] = True
    out = {
        "name": name,
        "cells": cells,
        "inputs": inputs,
        "max_col": max_col,
        "max_row": max_row,
        "work": work,
        "merges": list(tab.get("merges") or []),
    }
    if blank_runs:
        out["blank_runs"] = blank_runs
    if defined:
        out["defined_names"] = defined
    return out


def _nearest_anchor(sheet_work: dict, col: int, row: int):
    best = None
    best_key = None
    for addr, info in sheet_work.items():
        if info["kind"] == "spill":
            continue
        inner = dummy_literal(info["item"]["formula"])
        if inner is None or inner == SPILL_LITERAL or inner == "COMPUTED_VALUE":
            continue
        icol = info["item"]["col"]
        irow = info["item"]["row"]
        if irow > row or icol > col:
            continue
        if irow == row and icol == col:
            continue
        dist = (row - irow) + (col - icol)
        key = (dist, -irow, -icol)
        if best_key is None or key < best_key:
            best_key = key
            best = addr
    return best


def _kept_reason(reason: str) -> str:
    if reason.startswith("function:") or reason.startswith("query:") or reason in UNSUPPORTED_KEEP:
        return reason
    return "depends_on_unsupported"


def _clip_ref_cells(ref, sheet: str, dims: dict, formula_by_col: dict):
    if is_all_sheets(ref):
        found = []
        for target in dims:
            found.extend(_clip_ref_cells(replace(ref, sheet=target), target, dims, formula_by_col))
        return found
    if ref.sheet is None:
        target = sheet
    else:
        target = resolve_sheet_name(ref.sheet, dims.keys())
        if target is None:
            return []
    max_col, max_row = dims.get(target, (1, 1))
    c1, c2, r1, r2 = ref.c1, ref.c2, ref.r1, ref.r2
    if ref.whole_col:
        r1, r2 = 1, max(max_row, 1)
    if ref.whole_row:
        c1, c2 = 1, max(max_col, 1)
    c1 = max(1, min(c1, max(max_col, 1)))
    c2 = max(1, min(c2, max(max_col, 1)))
    r1 = max(1, min(r1, max(max_row, 1)))
    r2 = max(1, min(r2, max(max_row, 1)))
    if c1 > c2:
        c1, c2 = c2, c1
    if r1 > r2:
        r1, r2 = r2, r1
    found = []
    for col in range(c1, c2 + 1):
        rows = formula_by_col.get((target, col))
        if not rows:
            continue
        # rows are sorted (_compute_workbook): the slice r1..r2, not a scan of the whole column per reference
        # (a column of 4800 formulas each reading its own row was 23M comparisons, 2026-12-01)
        for row in rows[bisect_left(rows, r1) : bisect_right(rows, r2)]:
            found.append((target, col, row))
    return found


def _inherent_reason(info: dict, known_sheets=None) -> tuple[str, str] | None:
    names = info["functions"]
    if "SPARKLINE" in names:
        return "display_only", "function:SPARKLINE"
    unsupported = sorted(name for name in names if name not in SUPPORTED_SET and name not in DISPLAY_SET)
    if unsupported:
        return "unsupported", f"function:{unsupported[0]}"
    if info["parse_reason"]:
        return "unsupported", info["parse_reason"]
    if info["ast"] is not None:
        named = collect_names(info["ast"])
        if named:
            return "unsupported", "defined_name"
    return None


class FidelityContext(Context):
    def range_matrix(self, rng: Range):
        key = (rng.sheet, rng.c1, rng.r1, rng.c2, rng.r2, id(self.memo))
        cached = self._range_cache.get(key)
        if cached is not None:
            return cached
        rows = []
        for row in range(rng.r1, rng.r2 + 1):
            items = []
            for col in range(rng.c1, rng.c2 + 1):
                items.append(self.range_cell(rng.sheet, col, row))
            rows.append(items)
        self._range_cache[key] = rows
        return rows


def _eval_ast(ast, ctx: FidelityContext):
    try:
        result = eval_node(ast, ctx)
    except NeedCell:
        raise
    return normalize_result(result)


def _compute_workbook(
    prepared: list[dict],
    dialect: str = "excel",
    *,
    only_keys=None,
    preset=None,
    compare_cache: bool = True,
) -> dict:
    dims = {tab["name"]: (tab["max_col"], tab["max_row"]) for tab in prepared}
    inputs = {tab["name"]: tab["inputs"] for tab in prepared}
    formula_by_col: dict[tuple, list] = defaultdict(list)
    work_by_key = {}
    for tab in prepared:
        sheet = tab["name"]
        for addr, info in tab["work"].items():
            item = info["item"]
            key = (sheet, item["col"], item["row"])
            formula_by_col[(sheet, item["col"])].append(item["row"])
            work_by_key[key] = (tab, info)
    for rows in formula_by_col.values():
        rows.sort()

    status = {}
    reasons = {}
    computed = {}
    full = {}
    only = set(only_keys) if only_keys is not None else None
    if preset:
        for key, item in preset.items():
            if only is not None and key in only:
                continue
            computed[key] = item["value"]
            status[key] = item["status"]
            if item.get("reason"):
                reasons[key] = item["reason"]

    known_sheets = {tab["name"] for tab in prepared}
    names_by_sheet = {
        tab["name"]: parse_defined_names(tab["defined_names"]) for tab in prepared if tab.get("defined_names")
    }
    spill_keys = []
    array_child_keys = []
    for key, (_tab, info) in work_by_key.items():
        if only is not None and key not in only:
            continue
        if info["kind"] == "spill":
            spill_keys.append(key)
            continue
        if info["kind"] == "array_spill" or info.get("array_child"):
            array_child_keys.append(key)
            continue
        inherent = _inherent_reason(info, known_sheets)
        if inherent:
            status[key], reasons[key] = inherent
            computed[key] = Unsupported(reasons[key])

    for key in spill_keys:
        _tab, info = work_by_key[key]
        sheet = key[0]
        anchor_addr = _nearest_anchor(_tab["work"], key[1], key[2])
        if not anchor_addr:
            status[key] = "unsupported"
            reasons[key] = "spill_anchor_missing"
            computed[key] = Unsupported("spill_anchor_missing")
            continue
        info["anchor_addr"] = anchor_addr
        status[key] = "spill_of"

    deps = {key: set() for key in work_by_key}
    for key, (_tab, info) in work_by_key.items():
        if key in status and status[key] in {"unsupported", "display_only"}:
            continue
        if info["kind"] == "spill" and info.get("anchor_addr"):
            item = _tab["work"][info["anchor_addr"]]["item"]
            deps[key].add((_tab["name"], item["col"], item["row"]))
            continue
        child = info.get("array_child")
        if child:
            anchor = _tab["cells"][child["anchor"]]
            deps[key].add((_tab["name"], anchor["col"], anchor["row"]))
            continue
        ast = info["ast"]
        if ast is None:
            continue
        for ref in collect_read_refs(ast, names_by_sheet.get(key[0])):
            for dep in _clip_ref_cells(ref, key[0], dims, formula_by_col):
                if dep != key:
                    deps[key].add(dep)

    reverse = defaultdict(set)
    for key, depset in deps.items():
        for dep in depset:
            reverse[dep].add(key)

    changed = True
    while changed:
        changed = False
        for key, depset in deps.items():
            if only is not None and key not in only:
                continue
            if key in status and status[key] in {"unsupported", "display_only"}:
                continue
            for dep in depset:
                if dep in status and status[dep] in {"unsupported", "display_only"}:
                    if key not in status or status[key] not in {"unsupported", "display_only"}:
                        status[key] = "unsupported"
                        reasons[key] = "depends_on_unsupported"
                        computed[key] = Unsupported("depends_on_unsupported")
                        changed = True
                    break

    eval_keys = [key for key in work_by_key if key not in status or status[key] == "spill_of"]
    if only is not None:
        eval_keys = [key for key in eval_keys if key in only]
    # Sets for membership: a list here made the sort quadratic in the formula count (real book 2026-12-01).
    eval_set = set(eval_keys)
    indeg = {}
    for key in eval_keys:
        indeg[key] = sum(1 for dep in deps[key] if dep in eval_set and dep in work_by_key)
    queue = deque([key for key, n in indeg.items() if n == 0])
    order = []
    while queue:
        key = queue.popleft()
        order.append(key)
        for nxt in reverse[key]:
            if nxt in indeg:
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    queue.append(nxt)
    ordered = set(order)
    leftover = [key for key in eval_keys if key not in ordered]
    for key in leftover:
        if key not in status or status[key] == "spill_of":
            status[key] = "unsupported"
            reasons[key] = "circular"
            computed[key] = Unsupported("circular")
    leftover_set = set(leftover)
    for key in leftover:
        for nxt in reverse[key]:
            if only is not None and nxt not in only:
                continue
            if nxt not in status or status.get(nxt) not in {"unsupported", "display_only"}:
                if nxt in leftover_set:
                    continue
                status[nxt] = "unsupported"
                reasons[nxt] = "depends_on_unsupported"
                computed[nxt] = Unsupported("depends_on_unsupported")

    memo = {}
    for key, value in computed.items():
        memo[key] = value
    visiting = set()
    ctx_by_sheet = {}

    def ctx_for(sheet: str) -> FidelityContext:
        found = ctx_by_sheet.get(sheet)
        if found is None:
            found = FidelityContext(sheet, inputs, dims, work_by_key, memo, visiting, names=names_by_sheet.get(sheet))
            ctx_by_sheet[sheet] = found
        else:
            found.current_sheet = sheet
        return found

    def ensure(key):
        if key in memo:
            return memo[key]
        if key not in work_by_key:
            return BLANK
        if key in visiting:
            value = Unsupported("circular")
            memo[key] = value
            status[key] = "unsupported"
            reasons[key] = "circular"
            return value
        visiting.add(key)
        try:
            value = _compute_key(key)
        finally:
            visiting.discard(key)
        memo[key] = value
        return value

    def _compute_key(key):
        tab, info = work_by_key[key]
        sheet = key[0]
        ctx = ctx_for(sheet)
        if info["kind"] == "spill":
            anchor_addr = info.get("anchor_addr")
            if not anchor_addr:
                return Unsupported("spill_anchor_missing")
            anchor_item = tab["work"][anchor_addr]["item"]
            anchor_key = (sheet, anchor_item["col"], anchor_item["row"])
            anchor_val = ensure(anchor_key)
            full[anchor_key] = full.get(anchor_key, anchor_val)
            return _spill_value(full.get(anchor_key, anchor_val), key[1] - anchor_item["col"], key[2] - anchor_item["row"])
        child = info.get("array_child")
        if child:
            anchor = tab["cells"][child["anchor"]]
            anchor_key = (sheet, anchor["col"], anchor["row"])
            anchor_val = ensure(anchor_key)
            stored = full.get(anchor_key, anchor_val)
            return _spill_value(stored, child["dcol"], child["drow"])
        if info["ast"] is None:
            return Unsupported(info["parse_reason"] or "parse")
        ctx.current_sheet = sheet
        previous = getattr(ctx, "array_context", False)
        if info["item"].get("formula_type") == "array":
            ctx.array_context = True
        try:
            result = _eval_ast(info["ast"], ctx)
        except NeedCell as exc:
            dep = (exc.sheet, exc.col, exc.row)
            ensure(dep)
            result = _eval_ast(info["ast"], ctx)
        finally:
            ctx.array_context = previous
        full[key] = result
        if isinstance(result, Array):
            return result
        return result

    original_cell_value = FidelityContext.cell_value

    def cell_value(self, sheet: str, col: int, row: int):
        key = (sheet, col, row)
        if key in work_by_key:
            if key in memo:
                return cell_read_value(memo[key])
            if key in visiting:
                return Unsupported("circular")
            return cell_read_value(ensure(key))
        return original_cell_value(self, sheet, col, row)

    FidelityContext.cell_value = cell_value

    try:
        for key in order:
            if key in memo and status.get(key) in {"unsupported", "display_only"}:
                continue
            value = ensure(key)
            if key not in full:
                full[key] = value
            if is_unsupported(value):
                if status.get(key) == "spill_of":
                    if value.reason == "spill_anchor_missing":
                        status[key] = "unsupported"
                        reasons[key] = "spill_anchor_missing"
                    else:
                        status[key] = "unsupported"
                        reasons[key] = _kept_reason(value.reason)
                elif key not in status or status[key] not in {"unsupported", "display_only"}:
                    reasons[key] = _kept_reason(value.reason)
                    status[key] = "unsupported"
            computed[key] = value
    finally:
        FidelityContext.cell_value = original_cell_value

    if compare_cache:
        for key, (_tab, info) in work_by_key.items():
            item = info["item"]
            if status.get(key) in {"unsupported", "display_only"}:
                continue
            value = computed.get(key, memo.get(key))
            if is_unsupported(value):
                status[key] = "unsupported"
                reasons[key] = _kept_reason(value.reason)
                continue
            compare_value = value
            if isinstance(value, Array) and info["kind"] not in {"spill", "array_spill"} and not info.get("array_child"):
                compare_value = value.top_left()
                full[key] = value
            if info["kind"] == "spill":
                status[key] = _compare_status(item, compare_value, dialect, spill=True)
                continue
            status[key] = _compare_status(item, compare_value, dialect, spill=False)
    return {
        "status": status,
        "reasons": reasons,
        "work_by_key": work_by_key,
        "prepared": prepared,
        "dialect": dialect,
        "computed": computed,
        "deps": deps,
        "reverse": reverse,
        "full": full,
        "dims": dims,
    }


def _compare_status(item: dict, compare_value, dialect: str, *, spill: bool) -> str:
    has_cache = item["has_cache"]
    cache = item["cache"]
    cache_kind = item["cache_kind"]
    if not has_cache:
        if dialect == "google_sheets":
            cache, cache_kind = "", "string"
        else:
            return "uncomparable"
    matched = fidelity_match(compare_value, cache, cache_kind)
    if spill:
        return "spill_of" if matched else "mismatch"
    return "match" if matched else "mismatch"


def _spill_value(anchor_val, dcol: int, drow: int):
    if is_unsupported(anchor_val):
        return anchor_val
    if isinstance(anchor_val, ExcelError):
        return anchor_val
    if isinstance(anchor_val, Array):
        return anchor_val.at(drow, dcol)
    if dcol == 0 and drow == 0:
        return anchor_val
    return BLANK


def _inc_status(counts: dict, status: str):
    counts[status] = counts.get(status, 0) + 1
    counts["formula_cells"] = counts.get("formula_cells", 0) + 1


def _sort_addrs(addrs: list[str]) -> list[str]:
    def key(addr: str):
        loc = parse_a1(addr)
        if loc is None:
            return (10**9, 10**9, addr)
        return (loc[0], loc[1], addr)

    return sorted(addrs, key=key)


def _coverage_from_totals(totals: dict) -> dict:
    formula_cells = int(totals.get("formula_cells") or 0)
    verified = int(totals.get("match") or 0) + int(totals.get("spill_of") or 0)
    display_only = int(totals.get("display_only") or 0)
    blocked = (
        int(totals.get("mismatch") or 0)
        + int(totals.get("unsupported") or 0)
        + int(totals.get("uncomparable") or 0)
    )
    if verified + display_only + blocked != formula_cells:
        raise RuntimeError("coverage_sum")
    return {
        "blocked": blocked,
        "display_only": display_only,
        "formula_cells": formula_cells,
        "verified": verified,
    }


def _complete_from_totals(totals: dict) -> bool:
    return (
        int(totals.get("mismatch") or 0) == 0
        and int(totals.get("unsupported") or 0) == 0
        and int(totals.get("uncomparable") or 0) == 0
        and int(totals.get("formula_cells") or 0) >= 0
    )


def _status_totals(counts: dict) -> dict:
    return {
        k: int(counts[k])
        for k in ["display_only", "formula_cells", "match", "mismatch", "spill_of", "uncomparable", "unsupported"]
    }


def fidelity_workbook(path: Path, game: str, index: int, built: dict | None = None) -> dict:
    """built = {"raw", "prepared", "computed"} from one earlier read+compute (the ax-agent graph
    computes a workbook once and shares it between the checker and the calc definition)."""
    if built is None:
        raw = read_xlsx(path, index)
        prepared = [_prepare_tab(tab) for tab in raw["tabs"]]
        dialect = raw.get("dialect") or "excel"
        result = _compute_workbook(prepared, dialect)
    else:
        raw, prepared, result = built["raw"], built["prepared"], built["computed"]
        dialect = raw.get("dialect") or "excel"
    status_map = result["status"]
    reasons_map = result["reasons"]
    work_by_key = result["work_by_key"]
    totals = empty_status_counts()
    by_function: dict[str, Counter] = defaultdict(Counter)
    unsupported_reasons: Counter[str] = Counter()
    tabs_out = []
    for tab in prepared:
        sheet = tab["name"]
        tab_totals = empty_status_counts()
        mismatch_cells = []
        mismatch_by_function: Counter[str] = Counter()
        for addr, info in tab["work"].items():
            item = info["item"]
            key = (sheet, item["col"], item["row"])
            st = status_map.get(key, "unsupported")
            _inc_status(tab_totals, st)
            _inc_status(totals, st)
            for fn in sorted(info["functions"]):
                by_function[fn][st] += 1
                if st == "mismatch":
                    mismatch_by_function[fn] += 1
            if st == "unsupported":
                unsupported_reasons[reasons_map.get(key, "unsupported")] += 1
            if st == "mismatch":
                mismatch_cells.append(item["addr"])
        mismatch_cells = _sort_addrs(mismatch_cells)
        truncated = len(mismatch_cells) > 200
        comparable = tab_totals["match"] + tab_totals["mismatch"]
        fully = tab_totals["mismatch"] == 0 and tab_totals["unsupported"] == 0 and (
            comparable >= 1 or tab_totals["formula_cells"] == 0
        )
        tab_totals_out = _status_totals(tab_totals)
        tabs_out.append(
            {
                "complete": _complete_from_totals(tab_totals_out),
                "coverage": _coverage_from_totals(tab_totals_out),
                "fully_matched": fully,
                "mismatch_by_function": {k: int(v) for k, v in sorted(mismatch_by_function.items()) if v},
                "mismatch_cells": mismatch_cells[:200],
                "mismatch_cells_truncated": truncated,
                "name": sheet,
                "totals": tab_totals_out,
            }
        )
    by_function_out = {}
    for fn, counter in sorted(by_function.items()):
        by_function_out[fn] = {k: int(counter[k]) for k in STATUSES if counter[k]}
        if not by_function_out[fn]:
            by_function_out[fn] = {}
    totals_out = _status_totals(totals)
    known_sheets = {tab["name"] for tab in prepared}
    missing_sheet_refs = 0
    for tab in prepared:
        for _addr, info in tab["work"].items():
            if ast_has_missing_sheet(info.get("ast"), known_sheets):
                missing_sheet_refs += 1
    return {
        "by_function": by_function_out,
        "complete": _complete_from_totals(totals_out),
        "coverage": _coverage_from_totals(totals_out),
        "dialect": dialect,
        "game": game,
        "index": index,
        "missing_sheet_refs": int(missing_sheet_refs),
        "sha256": raw["sha256"],
        "tabs": tabs_out,
        "totals": totals_out,
        "unsupported_reasons": {k: int(v) for k, v in sorted(unsupported_reasons.items()) if v},
    }


def report_hash_for(doc: dict) -> str:
    payload = {key: value for key, value in doc.items() if key != "report_hash"}
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def fidelity_document(workbooks: list[dict]) -> dict:
    doc = {
        "engine_functions": sorted(ENGINE_FUNCTIONS),
        "kind": "fidelity_report",
        "schema_version": "1",
        "workbooks": workbooks,
    }
    doc["report_hash"] = report_hash_for(doc)
    return doc


def dumps_fidelity(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _display_out(path: Path) -> str:
    resolved = path if path.is_absolute() else (Path.cwd() / path)
    try:
        return str(resolved.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def _match_rate(totals: dict) -> str:
    match = int(totals.get("match") or 0)
    mismatch = int(totals.get("mismatch") or 0)
    denom = match + mismatch
    if denom == 0:
        return "n/a"
    pct = 100.0 * match / denom
    if abs(pct - round(pct)) < 1e-9:
        return f"{int(round(pct))}%"
    return f"{pct:.1f}%"


def render_summary(doc: dict, out: Path) -> str:
    lines = []
    for book in doc.get("workbooks") or []:
        totals = book.get("totals") or {}
        lines.append(
            "workbook {index}: formula_cells {formula_cells}, match {match}, mismatch {mismatch}, "
            "unsupported {unsupported}, uncomparable {uncomparable}, display_only {display_only}, "
            "spill {spill}, match_rate_comparable {rate}, missing_sheet_refs {missing}".format(
                index=book.get("index"),
                formula_cells=int(totals.get("formula_cells") or 0),
                match=int(totals.get("match") or 0),
                mismatch=int(totals.get("mismatch") or 0),
                unsupported=int(totals.get("unsupported") or 0),
                uncomparable=int(totals.get("uncomparable") or 0),
                display_only=int(totals.get("display_only") or 0),
                spill=int(totals.get("spill_of") or 0),
                rate=_match_rate(totals),
                missing=int(book.get("missing_sheet_refs") or 0),
            )
        )
    lines.append("cell_values_written: no")
    lines.append(f"output: {_display_out(out)}")
    return "\n".join(lines) + "\n"


def _resolve_targets(files: list[str], games: list[str] | None) -> list[tuple[Path, str]]:
    if not files:
        from product.service.workbook_index import DEFAULT_FILES

        return list(zip(DEFAULT_FILES, GAMES))
    paths = [Path(item) for item in files]
    chosen = list(games or [])
    if not chosen:
        raise FidelityError("missing --game")
    if len(chosen) == 1:
        chosen = chosen * len(paths)
    if len(chosen) != len(paths):
        raise FidelityError("game count mismatch")
    return list(zip(paths, chosen))


def fidelity_paths(pairs: list[tuple[Path, str]]) -> dict:
    workbooks = []
    for index, (path, game) in enumerate(pairs, start=1):
        workbooks.append(fidelity_workbook(path, game, index))
    return fidelity_document(workbooks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="product.service.sheet_fidelity")
    parser.add_argument("--game", action="append", choices=list(GAMES))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("files", nargs="*")
    args = parser.parse_args(argv)
    try:
        pairs = _resolve_targets(args.files, args.game)
        for index, (path, _) in enumerate(pairs, start=1):
            if not path.is_file():
                raise FidelityError(f"missing workbook: {index}")
        doc = fidelity_paths(pairs)
    except FidelityError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps_fidelity(doc), encoding="utf-8")
    sys.stdout.write(render_summary(doc, out))
    if args.strict:
        ok = all(bool(book.get("complete")) for book in doc.get("workbooks") or [])
        sys.stdout.write("strict: PASS\n" if ok else "strict: FAIL\n")
        return 0 if ok else 1
    return 0


prepare_tab = _prepare_tab
compute_workbook = _compute_workbook


def computed_by_addr(path: Path) -> tuple[dict, dict, str]:
    """Public engine snapshot: {(tab, addr): value}, status map, dialect."""
    raw = read_xlsx(path, 1)
    prepared = [_prepare_tab(tab) for tab in raw["tabs"]]
    dialect = raw.get("dialect") or "excel"
    result = _compute_workbook(prepared, dialect)
    values = {}
    statuses = {}
    for key, value in result["computed"].items():
        sheet, col, row = key
        addr = a1(col, row)
        values[(sheet, addr)] = value
        statuses[(sheet, addr)] = result["status"].get(key, "unsupported")
    return values, statuses, dialect


if __name__ == "__main__":
    raise SystemExit(main())
