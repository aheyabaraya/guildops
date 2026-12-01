"""Count workbook structure without writing cell values, names, or formula text."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "var" / "sheet-inventory.json"
GAMES = ("zeus", "lordsnine", "hit2")
MAX_MEMBER_BYTES = 200 * 1024 * 1024
MAX_TOTAL_BYTES = 500 * 1024 * 1024
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
FUNC_RE = re.compile(r"([A-Z_][A-Z0-9._]*)\s*\(")
STRING_RE = re.compile(r'"(?:[^"]|"")*"')
DUMMY_HEAD_RE = re.compile(r"__XLUDF\.DUMMYFUNCTION\s*\(", re.IGNORECASE)
EXTERNAL_RE = re.compile(r"\[[^\]]+\]")
FUTURE_PREFIXES = ("_XLFN.", "_XLWS.", "_XLL.")
TAB_COUNT_KEYS = (
    "array_formula_cells",
    "conditional_formats",
    "cross_sheet_ref_cells",
    "data_table_cells",
    "data_validations",
    "external_ref_cells",
    "formula_cells",
    "formula_without_cache",
    "merged_ranges",
    "nonempty_cells",
    "shared_formula_cells",
    "sheets_only_function_cells",
)

_AX: dict = {}

# A formatted but empty cell: only attributes (a style), no type, no value, no formula. A real book (2026-12-01) had a
# 2000 x 1216 formatted range, 2.4M of these in 57 MB of XML; parsing them into elements took most of the analysis
# time and gigabytes of memory. They are cut out of the XML before parsing (one regex pass). The inventory counts
# nothing for them; the fidelity reader keeps only their coordinates as row runs (sheet_fidelity._read_sheet).
# Cells written another way (`<c ...></c>`, attributes in another order) are still parsed and treated the same.
BARE_CELL_RE = re.compile(rb'<c r="([A-Z]{1,3})([1-9][0-9]{0,6})"(?:\s+(?!t=)[A-Za-z_][\w.:-]*="[^"]*")*\s*/>')


def strip_bare_cells(data: bytes) -> bytes:
    return BARE_CELL_RE.sub(b"", data)


def col_number(letters: bytes | str) -> int:
    n = 0
    for ch in letters.encode("ascii") if isinstance(letters, str) else letters:
        n = n * 26 + ch - 64
    return n


def add_run(runs: dict[int, list[list[int]]], col: int, row: int) -> None:
    """One cell into row -> [[first col, last col], ...] (document order; normalize_runs sorts and merges)."""
    rows = runs.get(row)
    if rows is None:
        runs[row] = [[col, col]]
        return
    last = rows[-1]
    if last[1] == col - 1:
        last[1] = col
    else:
        rows.append([col, col])


def normalize_runs(runs: dict[int, list[list[int]]]) -> dict[int, list[tuple[int, int]]]:
    """Sorted, merged, disjoint (first col, last col) runs per row; a repeated cell counts once."""
    out: dict[int, list[tuple[int, int]]] = {}
    for row in sorted(runs):
        merged: list[list[int]] = []
        for a, b in sorted(runs[row]):
            if merged and a <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        out[row] = [(a, b) for a, b in merged]
    return out


def split_bare_cells(data: bytes) -> tuple[bytes, dict[int, list[list[int]]]]:
    """(XML without bare cells, their coordinates as un-normalized row runs)."""
    runs: dict[int, list[list[int]]] = {}
    cols: dict[bytes, int] = {}
    rows: dict[bytes, int] = {}
    found = False
    last_row_b = None
    current: list[int] = [0, 0]
    for col_b, row_b in BARE_CELL_RE.findall(data):
        found = True
        col = cols.get(col_b)
        if col is None:
            col = cols[col_b] = col_number(col_b)
        if row_b == last_row_b and current[1] == col - 1:  # the usual case: the next cell of the same row
            current[1] = col
            continue
        row = rows.get(row_b)
        if row is None:
            row = rows[row_b] = int(row_b)
        add_run(runs, col, row)
        current = runs[row][-1]
        last_row_b = row_b
    return (strip_bare_cells(data) if found else data), runs


class InventoryError(Exception):
    """Sized or format failure for one workbook index."""


def _ax(name: str):
    module = _AX.get(name)
    if module is not None:
        return module
    path = ROOT / "ax-agent" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"guildops_sheet_inventory_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _AX[name] = module
    return module


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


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


def _count_parts(names, pattern_prefix: str, startswith: str | None = None) -> int:
    total = 0
    for name in names:
        normalized = name.replace("\\", "/").lstrip("/")
        if not normalized.startswith(pattern_prefix):
            continue
        leaf = normalized.rsplit("/", 1)[-1]
        if startswith and not leaf.startswith(startswith):
            continue
        if leaf.endswith(".xml"):
            total += 1
    return total


def strip_string_literals(text: str) -> str:
    return STRING_RE.sub(" ", text)


def formula_body(text: str) -> str:
    body = (text or "").strip()
    if body.startswith("="):
        body = body[1:]
    return body


def _strip_future_prefixes(name: str) -> tuple[str, bool]:
    future = False
    while name:
        matched = False
        for prefix in FUTURE_PREFIXES:
            if name.startswith(prefix):
                name = name[len(prefix) :]
                future = True
                matched = True
                break
            bare = prefix[1:]
            if name.startswith(bare):
                name = name[len(bare) :]
                future = True
                matched = True
                break
        if not matched:
            break
    return name, future


def _parse_excel_string(text: str, start: int) -> tuple[str, int] | None:
    if start >= len(text) or text[start] != '"':
        return None
    chunks: list[str] = []
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == '"':
            if index + 1 < len(text) and text[index + 1] == '"':
                chunks.append('"')
                index += 2
                continue
            return "".join(chunks), index + 1
        chunks.append(char)
        index += 1
    return None


def _is_dummy_function(name: str) -> bool:
    return name == "DUMMYFUNCTION" or name.endswith(".DUMMYFUNCTION")


def _split_dummy_functions(text: str) -> tuple[str, list[str], int]:
    out: list[str] = []
    inners: list[str] = []
    dummy_count = 0
    index = 0
    length = len(text)
    while index < length:
        if text[index] == '"':
            parsed = _parse_excel_string(text, index)
            if parsed is None:
                out.append(text[index:])
                break
            _, end = parsed
            out.append(text[index:end])
            index = end
            continue
        match = DUMMY_HEAD_RE.match(text, index)
        if match:
            dummy_count += 1
            cursor = match.end()
            while cursor < length and text[cursor].isspace():
                cursor += 1
            parsed = _parse_excel_string(text, cursor)
            if parsed is not None:
                inner, end = parsed
                inners.append(inner)
                out.append(" ")
                index = end
            else:
                out.append(" ")
                index = match.end()
            continue
        out.append(text[index])
        index += 1
    return "".join(out), inners, dummy_count


def _names_from_formula_text(text: str) -> tuple[set[str], bool]:
    body = strip_string_literals(text).upper()
    names: set[str] = set()
    future = False
    for raw in FUNC_RE.findall(body):
        name, is_future = _strip_future_prefixes(raw)
        if is_future:
            future = True
        if not name or not name[0].isalpha() or _is_dummy_function(name):
            continue
        names.add(name)
    return names, future


def extract_functions(formula: str) -> tuple[set[str], bool, bool]:
    remaining, inners, dummy_count = _split_dummy_functions(formula_body(formula))
    names: set[str] = set()
    future = False
    sheets_only = dummy_count > 0
    for inner in inners:
        inner_names, inner_future, inner_sheets = extract_functions(inner)
        names |= inner_names
        future = future or inner_future
        sheets_only = sheets_only or inner_sheets
    more, more_future = _names_from_formula_text(remaining)
    names |= more
    future = future or more_future
    names = {name for name in names if not _is_dummy_function(name)}
    return names, future, sheets_only


def _has_cross_sheet(formula: str) -> bool:
    return "!" in strip_string_literals(formula_body(formula))


def _has_external(formula: str) -> bool:
    return bool(EXTERNAL_RE.search(strip_string_literals(formula_body(formula))))


def _cell_placeholder(cell_type: str, has_value: bool) -> str | None:
    if not has_value:
        return None
    if cell_type in {"s", "inlineStr", "str", "b", "e"}:
        return "x"
    return "0"


def _sheet_state(raw: str) -> str:
    if raw == "hidden":
        return "hidden"
    if raw == "veryHidden":
        return "veryHidden"
    return "visible"


def _parse_xml(data: bytes):
    return ElementTree.fromstring(data)


def _check_zip_size(book: zipfile.ZipFile, index: int, max_member_bytes: int, max_total_bytes: int) -> None:
    total = 0
    for info in book.infolist():
        size = int(info.file_size)
        if size > max_member_bytes:
            raise InventoryError(f"workbook too large: {index}")
        total += size
        if total > max_total_bytes:
            raise InventoryError(f"workbook too large: {index}")


def _load_rels(book: zipfile.ZipFile, names: set[str]) -> dict[str, str]:
    path = "xl/_rels/workbook.xml.rels"
    if path not in names:
        return {}
    root = _parse_xml(book.read(path))
    rels = {}
    for rel in list(root):
        rel_id = rel.attrib.get("Id") or ""
        target = rel.attrib.get("Target") or ""
        if rel_id:
            rels[rel_id] = target
    return rels


def _defined_name_count(workbook_root) -> int:
    return sum(1 for _ in _iter_named(workbook_root, "definedName"))


def _inventory_sheet(book: zipfile.ZipFile, names: set[str], part: str) -> dict:
    empty = {
        "array_formula_cells": 0,
        "cells": [],
        "conditional_formats": 0,
        "cross_sheet_ref_cells": 0,
        "data_table_cells": 0,
        "data_validations": 0,
        "error_cells": Counter(),
        "external_ref_cells": 0,
        "formula_cells": 0,
        "formula_without_cache": 0,
        "functions": Counter(),
        "future_function_cells": 0,
        "merged_ranges": 0,
        "nonempty_cells": 0,
        "shared_formula_cells": 0,
        "sheets_only_function_cells": 0,
    }
    if not part or part not in names:
        return empty
    root = _parse_xml(strip_bare_cells(book.read(part)))
    sheet_data = None
    for node in _iter_named(root, "sheetData"):
        sheet_data = node
        break
    shared_parents: dict[str, str] = {}
    raw_cells = []
    if sheet_data is not None:
        for row in _children(sheet_data, "row"):
            for cell in _children(row, "c"):
                formula_el = _find(cell, "f")
                value_el = _find(cell, "v")
                inline = _find(cell, "is")
                formula_type = ""
                si = ""
                formula_text = ""
                if formula_el is not None:
                    formula_type = formula_el.attrib.get("t") or ""
                    si = formula_el.attrib.get("si") or ""
                    formula_text = _text(formula_el)
                    if formula_type == "shared" and formula_text.strip():
                        shared_parents[si] = formula_text
                value_text = _text(value_el) if value_el is not None else ""
                has_value = bool(value_text.strip()) or inline is not None
                raw_cells.append(
                    {
                        "cell_type": cell.attrib.get("t") or "",
                        "f_el": formula_el is not None,
                        "f_type": formula_type,
                        "si": si,
                        "formula_text": formula_text,
                        "has_value": has_value,
                    }
                )
    functions: Counter[str] = Counter()
    error_cells: Counter[str] = Counter()
    array_formula_cells = 0
    data_table_cells = 0
    shared_formula_cells = 0
    formula_cells = 0
    formula_without_cache = 0
    cross_sheet_ref_cells = 0
    external_ref_cells = 0
    nonempty_cells = 0
    future_function_cells = 0
    sheets_only_function_cells = 0
    placeholders = []
    for item in raw_cells:
        formula_text = item["formula_text"]
        if item["f_type"] == "shared":
            shared_formula_cells += 1
            if not formula_text.strip():
                formula_text = shared_parents.get(item["si"], "")
        has_formula = item["f_el"]
        if has_formula:
            formula_cells += 1
            if item["f_type"] == "array":
                array_formula_cells += 1
            if item["f_type"] == "dataTable":
                data_table_cells += 1
            if not item["has_value"]:
                formula_without_cache += 1
            names_here, future, sheets_only = extract_functions(formula_text)
            for name in names_here:
                functions[name] += 1
            if future:
                future_function_cells += 1
            if sheets_only:
                sheets_only_function_cells += 1
            if _has_cross_sheet(formula_text):
                cross_sheet_ref_cells += 1
            if _has_external(formula_text):
                external_ref_cells += 1
        if has_formula or item["has_value"]:
            nonempty_cells += 1
        placeholders.append(
            {
                "v": _cell_placeholder(item["cell_type"], item["has_value"]),
                "f": formula_text if has_formula else None,
            }
        )
    if sheet_data is not None:
        for row in _children(sheet_data, "row"):
            for cell in _children(row, "c"):
                if (cell.attrib.get("t") or "") != "e":
                    continue
                value_el = _find(cell, "v")
                token = _text(value_el).strip()
                if token:
                    error_cells[token] += 1
    merged_ranges = sum(1 for _ in _iter_named(root, "mergeCell"))
    data_validations = sum(1 for _ in _iter_named(root, "dataValidation"))
    conditional_formats = sum(1 for _ in _iter_named(root, "conditionalFormatting"))
    return {
        "array_formula_cells": array_formula_cells,
        "cells": placeholders,
        "conditional_formats": conditional_formats,
        "cross_sheet_ref_cells": cross_sheet_ref_cells,
        "data_table_cells": data_table_cells,
        "data_validations": data_validations,
        "error_cells": error_cells,
        "external_ref_cells": external_ref_cells,
        "formula_cells": formula_cells,
        "formula_without_cache": formula_without_cache,
        "functions": functions,
        "future_function_cells": future_function_cells,
        "merged_ranges": merged_ranges,
        "nonempty_cells": nonempty_cells,
        "shared_formula_cells": shared_formula_cells,
        "sheets_only_function_cells": sheets_only_function_cells,
    }


def _calc_roles(tabs: list[dict], index: int) -> dict[str, str]:
    payload = []
    for tab in tabs:
        rows = [tab.get("cells") or []]
        payload.append({"name": tab["name"], "rows": rows})
    try:
        rows = _ax("calc_graph").classify_calc_roles(payload)
    except Exception as exc:
        raise InventoryError(f"calc role failed: {index}") from exc
    return {row.get("tab"): row.get("calc_role") or "none" for row in rows}


def _placement(game: str, name: str):
    found = _ax("classify_frame").placement(game, name)
    if not found:
        return None
    return {"cluster": found["cluster"], "destination": found["destination"]}


def _drop_zeros(counter: Counter) -> dict:
    return {key: int(value) for key, value in sorted(counter.items()) if value}


def inventory_workbook(
    path: Path,
    game: str,
    index: int,
    *,
    max_member_bytes: int = MAX_MEMBER_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> dict:
    if not path.is_file():
        raise InventoryError(f"missing workbook: {index}")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        book = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise InventoryError(f"not an xlsx: {index}") from exc
    with book:
        names = {name.replace("\\", "/") for name in book.namelist()}
        _check_zip_size(book, index, max_member_bytes, max_total_bytes)
        if "xl/workbook.xml" not in names:
            raise InventoryError(f"not an xlsx: {index}")
        workbook_root = _parse_xml(book.read("xl/workbook.xml"))
        rels = _load_rels(book, names)
        sheets_el = None
        for node in _iter_named(workbook_root, "sheets"):
            sheets_el = node
            break
        sheet_nodes = _children(sheets_el, "sheet") if sheets_el is not None else []
        parsed = []
        for position, node in enumerate(sheet_nodes, start=1):
            name = node.attrib.get("name") or ""
            state = _sheet_state(node.attrib.get("state") or "")
            part = _zip_part(names, rels.get(_rel_id(node), ""))
            stats = _inventory_sheet(book, names, part)
            parsed.append(
                {
                    "name": name,
                    "position": position,
                    "state": state,
                    **stats,
                }
            )
        roles = _calc_roles(parsed, index)
        tabs = []
        unread_tabs = 0
        workbook_functions: Counter[str] = Counter()
        future_function_cells = 0
        for item in parsed:
            functions = _drop_zeros(item["functions"])
            workbook_functions.update(item["functions"])
            future_function_cells += int(item["future_function_cells"])
            placement = _placement(game, item["name"])
            unread = placement is None and int(item["nonempty_cells"]) > 0
            if unread:
                unread_tabs += 1
            tabs.append(
                {
                    "array_formula_cells": int(item["array_formula_cells"]),
                    "calc_role": roles.get(item["name"]) or "none",
                    "conditional_formats": int(item["conditional_formats"]),
                    "cross_sheet_ref_cells": int(item["cross_sheet_ref_cells"]),
                    "data_table_cells": int(item["data_table_cells"]),
                    "data_validations": int(item["data_validations"]),
                    "error_cells": _drop_zeros(item["error_cells"]),
                    "external_ref_cells": int(item["external_ref_cells"]),
                    "formula_cells": int(item["formula_cells"]),
                    "formula_without_cache": int(item["formula_without_cache"]),
                    "functions": functions,
                    "merged_ranges": int(item["merged_ranges"]),
                    "name": item["name"],
                    "nonempty_cells": int(item["nonempty_cells"]),
                    "placement": placement,
                    "position": int(item["position"]),
                    "shared_formula_cells": int(item["shared_formula_cells"]),
                    "sheets_only_function_cells": int(item["sheets_only_function_cells"]),
                    "state": item["state"],
                    "unread": unread,
                }
            )
        totals = {
            key: sum(int(tab[key]) for tab in tabs) for key in TAB_COUNT_KEYS
        }
        totals["error_cells"] = sum(sum(tab["error_cells"].values()) for tab in tabs)
        totals["tabs"] = len(tabs)
        totals["hidden_tabs"] = sum(1 for tab in tabs if tab["state"] == "hidden")
        totals["very_hidden_tabs"] = sum(1 for tab in tabs if tab["state"] == "veryHidden")
        totals["defined_names"] = _defined_name_count(workbook_root)
        totals["pivot_tables"] = _count_parts(names, "xl/pivotTables/")
        totals["charts"] = _count_parts(names, "xl/charts/", startswith="chart")
        totals["external_links"] = _count_parts(names, "xl/externalLinks/")
        totals["future_function_cells"] = future_function_cells
        return {
            "functions": _drop_zeros(workbook_functions),
            "game": game,
            "index": index,
            "macro_present": "xl/vbaProject.bin" in names,
            "sha256": digest,
            "tabs": tabs,
            "totals": totals,
            "unread_tabs": unread_tabs,
        }


def inventory_hash_for(workbooks: list[dict]) -> str:
    payload = json.dumps(workbooks, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def inventory_document(workbooks: list[dict]) -> dict:
    return {
        "inventory_hash": inventory_hash_for(workbooks),
        "kind": "sheet_inventory",
        "schema_version": "1",
        "workbooks": workbooks,
    }


def dumps_inventory(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _display_out(path: Path) -> str:
    resolved = path if path.is_absolute() else (Path.cwd() / path)
    try:
        return str(resolved.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def render_summary(doc: dict, out: Path) -> str:
    lines = []
    for book in doc.get("workbooks") or []:
        totals = book.get("totals") or {}
        hidden = int(totals.get("hidden_tabs") or 0) + int(totals.get("very_hidden_tabs") or 0)
        lines.append(
            "workbook {index}: tabs {tabs}, hidden {hidden}, formula_cells {formula_cells}, "
            "functions {functions}, unread_tabs {unread}".format(
                index=book.get("index"),
                tabs=int(totals.get("tabs") or 0),
                hidden=hidden,
                formula_cells=int(totals.get("formula_cells") or 0),
                functions=len(book.get("functions") or {}),
                unread=int(book.get("unread_tabs") or 0),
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
        raise InventoryError("missing --game")
    if len(chosen) == 1:
        chosen = chosen * len(paths)
    if len(chosen) != len(paths):
        raise InventoryError("game count mismatch")
    return list(zip(paths, chosen))


def inventory_paths(
    pairs: list[tuple[Path, str]],
    *,
    max_member_bytes: int = MAX_MEMBER_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> dict:
    workbooks = []
    for index, (path, game) in enumerate(pairs, start=1):
        workbooks.append(
            inventory_workbook(
                path,
                game,
                index,
                max_member_bytes=max_member_bytes,
                max_total_bytes=max_total_bytes,
            )
        )
    return inventory_document(workbooks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="product.service.sheet_inventory")
    parser.add_argument("--game", action="append", choices=list(GAMES))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("files", nargs="*")
    args = parser.parse_args(argv)
    try:
        pairs = _resolve_targets(args.files, args.game)
        for index, (path, _) in enumerate(pairs, start=1):
            if not path.is_file():
                raise InventoryError(f"missing workbook: {index}")
        doc = inventory_paths(pairs)
    except InventoryError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps_inventory(doc), encoding="utf-8")
    sys.stdout.write(render_summary(doc, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
