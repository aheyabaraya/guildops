"""Build, extract, and verify Google Sheets formula oracle vectors. Standard library only."""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CASES_PATH = ROOT / "examples" / "ax-agent" / "oracle" / "cases.json"
CASES_V2_PATH = ROOT / "examples" / "ax-agent" / "oracle" / "cases_v2.json"
CASES_V3_PATH = ROOT / "examples" / "ax-agent" / "oracle" / "cases_v3.json"
CASES_V4_PATH = ROOT / "examples" / "ax-agent" / "oracle" / "cases_v4.json"
CASES_V5_PATH = ROOT / "examples" / "ax-agent" / "oracle" / "cases_v5.json"
DEFAULT_ORACLE = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle.json"
DEFAULT_ORACLE_V2 = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle_v2.json"
DEFAULT_ORACLE_V3 = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle_v3.json"
DEFAULT_ORACLE_V4 = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle_v4.json"
DEFAULT_ORACLE_V5 = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle_v5.json"
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
ROW_STRIDE = 10
MAX_ARRAY = 8


def load_cases(path: Path = CASES_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def assign_case_cells(cases: list[dict]) -> list[dict]:
    out = []
    row = 1
    for case in cases:
        item = dict(case)
        item["tab"] = item.get("tab") or "Cases"
        if not item.get("cell"):
            item["cell"] = f"A{row}"
        out.append(item)
        loc = _a1_to_row(item["cell"])
        row = max(row, loc) + ROW_STRIDE
    return out


def _a1_to_row(addr: str) -> int:
    digits = "".join(ch for ch in addr if ch.isdigit())
    return int(digits) if digits else 1


def _esc(text) -> str:
    return escape(str(text), {'"': "&quot;"})


def _value_cell_xml(addr: str, raw) -> str:
    if isinstance(raw, dict) and "error" in raw:
        return f'<c r="{_esc(addr)}" t="e"><v>{_esc(raw["error"])}</v></c>'
    if isinstance(raw, bool):
        return f'<c r="{_esc(addr)}" t="b"><v>{"1" if raw else "0"}</v></c>'
    if isinstance(raw, str):
        return f'<c r="{_esc(addr)}" t="str"><v>{_esc(raw)}</v></c>'
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return f'<c r="{_esc(addr)}"><v>{raw}</v></c>'
    if raw is None:
        return ""
    return f'<c r="{_esc(addr)}" t="str"><v>{_esc(raw)}</v></c>'


def _formula_cell_xml(addr: str, formula: str) -> str:
    body = formula[1:] if formula.startswith("=") else formula
    return f'<c r="{_esc(addr)}"><f>{_esc(body)}</f></c>'


def _sheet_xml(cells_xml_by_row: dict[int, list[str]]) -> str:
    rows = "".join(
        f'<row r="{row}">{"".join(cells_xml_by_row[row])}</row>'
        for row in sorted(cells_xml_by_row)
    )
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<worksheet xmlns="{NS}"><sheetData>{rows}</sheetData></worksheet>'
    )


def write_oracle_xlsx(path: Path, tabs: dict[str, dict], cases: list[dict], names: dict[str, str] | None = None) -> None:
    sheets: list[tuple[str, str]] = []
    for name, cells in tabs.items():
        by_row: dict[int, list[str]] = {}
        for addr, raw in (cells or {}).items():
            xml = _value_cell_xml(addr, raw)
            if not xml:
                continue
            by_row.setdefault(_a1_to_row(addr), []).append(xml)
        sheets.append((name, _sheet_xml(by_row)))
    case_rows: dict[int, list[str]] = {}
    for case in cases:
        if case.get("tab") not in {None, "Cases"}:
            continue
        addr = case["cell"]
        case_rows.setdefault(_a1_to_row(addr), []).append(_formula_cell_xml(addr, case["formula"]))
    other_tabs = {case.get("tab") or "Cases" for case in cases} - {"Cases"} - set(tabs)
    for name in sorted(other_tabs):
        extra_rows: dict[int, list[str]] = {}
        for case in cases:
            if (case.get("tab") or "Cases") != name:
                continue
            extra_rows.setdefault(_a1_to_row(case["cell"]), []).append(
                _formula_cell_xml(case["cell"], case["formula"])
            )
        sheets.append((name, _sheet_xml(extra_rows)))
    sheets.append(("Cases", _sheet_xml(case_rows)))
    sheet_tags = []
    rels = []
    parts = []
    for index, (name, xml) in enumerate(sheets, start=1):
        sheet_tags.append(f'<sheet name="{_esc(name)}" sheetId="{index}" r:id="rId{index}"/>')
        rels.append(
            f'<Relationship Id="rId{index}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{index}.xml"/>'
        )
        parts.append((f"xl/worksheets/sheet{index}.xml", xml))
    workbook = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<workbook xmlns="{NS}" xmlns:r="{REL}">'
        f"<sheets>{''.join(sheet_tags)}</sheets>"
        f"{_defined_names_xml(names or {})}"
        "</workbook>"
    )
    workbook_rels = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Relationships xmlns="{PKG}">{"".join(rels)}</Relationships>'
    )
    rels_root = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Relationships xmlns="{PKG}">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("_rels/.rels", rels_root)
        book.writestr("xl/workbook.xml", workbook)
        book.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        for name, payload in parts:
            book.writestr(name, payload)


def _defined_names_xml(names: dict[str, str]) -> str:
    if not names:
        return ""
    items = "".join(
        f'<definedName name="{_esc(name)}">{_esc(target)}</definedName>' for name, target in sorted(names.items())
    )
    return f"<definedNames>{items}</definedNames>"


def cmd_build(out: Path, cases_path: Path = CASES_PATH) -> int:
    data = load_cases(cases_path)
    cases = assign_case_cells(list(data.get("cases") or []))
    write_oracle_xlsx(out, data.get("tabs") or {}, cases, data.get("names") or {})
    sys.stdout.write(f"built {len(cases)} cases -> {out}\n")
    return 0


def _cache_to_expect(item: dict):
    from product.service.formula.values import ExcelError, as_python_number, is_number

    if not item.get("has_cache"):
        return ""
    kind = item.get("cache_kind")
    cache = item.get("cache")
    if kind == "error" and isinstance(cache, ExcelError):
        return {"error": cache.code}
    if kind == "blank" or cache is None:
        return ""
    if kind == "boolean":
        return bool(cache)
    if kind == "number" and is_number(cache):
        return as_python_number(float(cache))
    if kind == "string":
        text = "" if cache is None else str(cache)
        if text in {
            "#DIV/0!",
            "#N/A",
            "#REF!",
            "#VALUE!",
            "#NAME?",
            "#NUM!",
            "#NULL!",
            "#ERROR!",
        }:
            return {"error": text}
        return text
    return cache


def _is_spill_item(item: dict) -> bool:
    from product.service.sheet_fidelity import SPILL_LITERAL, dummy_literal, unwrap_formula

    formula = item.get("formula") or ""
    if not formula:
        return False
    kind, _effective = unwrap_formula(formula)
    if kind == "spill":
        return True
    inner = dummy_literal(formula)
    return inner in {SPILL_LITERAL, "COMPUTED_VALUE", '"COMPUTED_VALUE"'}


def _normalize_formula(text: str) -> str:
    body = (text or "").strip()
    if not body.startswith("="):
        body = "=" + body
    return body


def _cell_present(item: dict | None) -> bool:
    if not item:
        return False
    if item.get("has_cache"):
        return True
    if item.get("has_formula"):
        return True
    return False


def _trim_block(grid: list[list]):
    if not grid:
        return grid
    last_r = -1
    last_c = -1
    for r, row in enumerate(grid):
        for c, value in enumerate(row):
            if value is not None:
                last_r = max(last_r, r)
                last_c = max(last_c, c)
    if last_r < 0:
        return []
    return [list(row[: last_c + 1]) for row in grid[: last_r + 1]]


def _block_expect(cells: dict, col: int, row: int, next_row: int):
    from product.service.formula.values import a1

    height = max(1, next_row - row)
    width = MAX_ARRAY
    grid = []
    present = 0
    for dr in range(height):
        grid_row = []
        for dc in range(width):
            addr = a1(1 + dc, row + dr)
            item = cells.get(addr)
            if _cell_present(item):
                value = _cache_to_expect(item) if item else None
                grid_row.append(value)
                present += 1
            else:
                grid_row.append(None)
        grid.append(grid_row)
    trimmed = _trim_block(grid)
    if present <= 1:
        item = cells.get(a1(col, row)) or {}
        return _cache_to_expect(item) if item else ""
    if not trimmed:
        return ""
    return {"array": trimmed}


def cmd_extract(xlsx: Path, out: Path, cases_path: Path = CASES_PATH) -> int:
    from product.service.formula.values import parse_a1
    from product.service.sheet_fidelity import dummy_literal, read_xlsx, unwrap_formula

    data = load_cases(cases_path)
    cases = assign_case_cells(list(data.get("cases") or []))
    raw = read_xlsx(xlsx, 1)
    tabs = {tab["name"]: tab for tab in raw["tabs"]}
    cases_tab = tabs.get("Cases")
    if cases_tab is None:
        sys.stderr.write("missing Cases tab\n")
        return 1
    cells = cases_tab["cells"]
    extracted = []
    for index, case in enumerate(cases):
        loc = parse_a1(case["cell"])
        if loc is None:
            continue
        col, row = loc
        next_row = row + ROW_STRIDE
        if index + 1 < len(cases):
            nxt = parse_a1(cases[index + 1].get("cell") or "")
            if nxt is not None:
                next_row = nxt[1]
        item = cells.get(case["cell"]) or {}
        expect = _block_expect(cells, col, row, next_row)
        record = {
            "expect": expect,
            "formula": case["formula"],
            "id": case["id"],
        }
        stored = item.get("formula") or ""
        if stored:
            kind, effective = unwrap_formula(stored if stored.startswith("=") else "=" + stored)
            inner = dummy_literal(stored)
            google_text = effective if kind == "dummy" else (stored if stored.startswith("=") else "=" + stored)
            if inner and kind == "dummy":
                google_text = inner if inner.startswith("=") else "=" + inner
            if _normalize_formula(google_text) != _normalize_formula(case["formula"]):
                record["google_formula"] = google_text if google_text.startswith("=") else "=" + google_text
        extracted.append(record)
    payload = {"cases": extracted, "version": "1"}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    sys.stdout.write(f"extracted {len(extracted)} cases -> {out}\n")
    return 0


def _expect_cache(expect):
    from product.service.formula.values import ExcelError

    if expect == "" or expect is None:
        return "", "string"
    if isinstance(expect, dict) and "error" in expect:
        return ExcelError(expect["error"]), "error"
    if isinstance(expect, bool):
        return expect, "boolean"
    if isinstance(expect, (int, float)) and not isinstance(expect, bool):
        return float(expect), "number"
    if isinstance(expect, str):
        return expect, "string"
    return expect, "string"


def _empty_like(value) -> bool:
    from product.service.formula.values import is_blank, is_empty_string

    return is_blank(value) or is_empty_string(value) or value is None or value == ""


def _array_match(got_shape, expect_array) -> bool:
    from product.service.formula.values import is_number, numbers_equal

    if len(got_shape) != len(expect_array):
        return False
    for grow, erow in zip(got_shape, expect_array):
        if len(grow) != len(erow):
            return False
        for gv, ev in zip(grow, erow):
            if _empty_like(gv) and _empty_like(ev):
                continue
            if isinstance(ev, dict) or isinstance(gv, dict):
                if gv != ev:
                    return False
            elif is_number(ev) and is_number(gv):
                if not numbers_equal(float(ev), float(gv)):
                    return False
            elif gv != ev:
                return False
    return True


def match_oracle(got, expect) -> str:
    from product.service.formula.values import (
        Array,
        fidelity_match,
        is_blank,
        is_empty_string,
        public_shape,
    )
    from product.service.formula.values import Unsupported

    if isinstance(got, Unsupported):
        return "unsupported"
    if isinstance(expect, dict) and "array" in expect:
        shaped = got if isinstance(got, Array) else Array([[got]])
        public = public_shape(shaped)
        if not isinstance(public, dict) or "array" not in public:
            return "fail"
        return "pass" if _array_match(public["array"], expect["array"]) else "fail"
    if expect == "" or expect is None:
        if isinstance(got, Array):
            got = got.top_left()
        if is_blank(got) or is_empty_string(got):
            return "pass"
        cache, kind = "", "string"
        return "pass" if fidelity_match(got, cache, kind) else "fail"
    cache, kind = _expect_cache(expect)
    compare = got.top_left() if isinstance(got, Array) else got
    return "pass" if fidelity_match(compare, cache, kind) else "fail"


def _verify_one(oracle_path: Path, cases_path: Path) -> tuple[int, int, int, int, int]:
    from product.service.formula import evaluate_formula
    from product.service.formula.values import public_shape

    data = load_cases(cases_path)
    if not oracle_path.is_file():
        sys.stderr.write(f"missing oracle: {oracle_path}\n")
        return 1, 0, 0, 0, 0
    oracle = json.loads(oracle_path.read_text(encoding="utf-8"))
    workbook = dict(data.get("tabs") or {})
    workbook.setdefault("Cases", {})
    assigned = assign_case_cells(list(data.get("cases") or []))
    cases_by_id = {item["id"]: item for item in assigned}
    declined_ids = {item["id"] for item in assigned if item.get("engine_declines")}
    passed = failed = unsupported = declined = 0
    total = 0
    for item in oracle.get("cases") or []:
        total += 1
        case_id = item.get("id") or ""
        formula = item.get("formula") or (cases_by_id.get(case_id, {}) or {}).get("formula")
        sheet = (cases_by_id.get(case_id) or {}).get("tab") or "Cases"
        got = evaluate_formula(formula, sheet, workbook, names=data.get("names") or None)
        status = match_oracle(got, item.get("expect"))
        if status == "pass":
            passed += 1
        elif status == "unsupported":
            if case_id in declined_ids:
                declined += 1
            else:
                unsupported += 1
                sys.stdout.write(
                    f"unsupported {case_id} | {formula} | google: {item.get('expect')!r} | engine: {public_shape(got)!r}\n"
                )
        else:
            failed += 1
            sys.stdout.write(
                f"fail {case_id} | {formula} | google: {item.get('expect')!r} | engine: {public_shape(got)!r}\n"
            )
    sys.stdout.write(
        f"oracle: {total} cases, pass {passed}, fail {failed}, declined {declined}, unsupported {unsupported}\n"
    )
    return total, passed, failed, declined, unsupported


def cmd_verify(oracle_path: Path | None, cases_path: Path | None) -> int:
    if oracle_path is None:
        pairs = [
            (DEFAULT_ORACLE, CASES_PATH),
            (DEFAULT_ORACLE_V2, CASES_V2_PATH),
            (DEFAULT_ORACLE_V3, CASES_V3_PATH),
            (DEFAULT_ORACLE_V4, CASES_V4_PATH),
            (DEFAULT_ORACLE_V5, CASES_V5_PATH),
        ]
        totals = [0, 0, 0, 0, 0]
        for oracle, cases in pairs:
            if not oracle.is_file():
                sys.stderr.write(f"missing oracle: {oracle}\n")
                return 1
            result = _verify_one(oracle, cases)
            for index, value in enumerate(result):
                totals[index] += value
        sys.stdout.write(
            "oracle total: "
            f"{totals[0]} cases, pass {totals[1]}, fail {totals[2]}, "
            f"declined {totals[3]}, unsupported {totals[4]}\n"
        )
        return 1 if totals[2] or totals[4] else 0
    if not oracle_path.is_file():
        sys.stderr.write(f"missing oracle: {oracle_path}\n")
        return 1
    cases = cases_path or _cases_for_oracle(oracle_path)
    _total, _passed, failed, _declined, unsupported = _verify_one(oracle_path, cases)
    if failed or unsupported:
        return 1
    return 0


def _cases_for_oracle(oracle_path: Path) -> Path:
    name = oracle_path.name
    if "v5" in name:
        return CASES_V5_PATH
    if "v4" in name:
        return CASES_V4_PATH
    if "v3" in name:
        return CASES_V3_PATH
    if "v2" in name:
        return CASES_V2_PATH
    return CASES_PATH


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check.formula_oracle")
    sub = parser.add_subparsers(dest="cmd", required=True)
    build = sub.add_parser("build")
    build.add_argument("--out", required=True)
    build.add_argument("--cases", default=str(CASES_PATH))
    extract = sub.add_parser("extract")
    extract.add_argument("xlsx")
    extract.add_argument("--out", required=True)
    extract.add_argument("--cases", default=str(CASES_PATH))
    verify = sub.add_parser("verify")
    verify.add_argument("--oracle", default=None)
    verify.add_argument("--cases", default=None)
    args = parser.parse_args(argv)
    if args.cmd == "build":
        return cmd_build(Path(args.out), Path(args.cases))
    if args.cmd == "extract":
        return cmd_extract(Path(args.xlsx), Path(args.out), Path(args.cases))
    if args.cmd == "verify":
        oracle = Path(args.oracle) if args.oracle else None
        cases = Path(args.cases) if args.cases else None
        return cmd_verify(oracle, cases)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
