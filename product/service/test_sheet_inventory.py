"""Sheet inventory counts structure. Calls python3 -m product.service.sheet_inventory."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import product.service.sheet_inventory as sheet_inventory
from product.service.sheet_inventory import InventoryError, inventory_workbook

ROOT = Path(__file__).resolve().parents[2]
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CHECKER = ROOT / "ax-agent" / "check_node_output.py"
PRIVATE = "SYNTH_PRIVATE_합성값"
KNOWN_TAB = "길드창고"


def _esc(text) -> str:
    return escape(str(text), {'"': "&quot;"})


def _cell_xml(cell: dict) -> str:
    attrs = [f'r="{_esc(cell["r"])}"']
    if cell.get("t"):
        attrs.append(f't="{_esc(cell["t"])}"')
    inner = []
    if "f" in cell or cell.get("f_t"):
        f_attrs = []
        if cell.get("f_t"):
            f_attrs.append(f't="{_esc(cell["f_t"])}"')
        if cell.get("f_si") is not None:
            f_attrs.append(f'si="{_esc(cell["f_si"])}"')
        if cell.get("f_ref"):
            f_attrs.append(f'ref="{_esc(cell["f_ref"])}"')
        attr = (" " + " ".join(f_attrs)) if f_attrs else ""
        body = _esc(cell["f"]) if cell.get("f") else ""
        inner.append(f"<f{attr}>{body}</f>")
    if cell.get("v") is not None:
        inner.append(f"<v>{_esc(cell['v'])}</v>")
    return f'<c {" ".join(attrs)}>{"".join(inner)}</c>'


def _row_number(ref: str) -> int:
    digits = "".join(ch for ch in ref if ch.isdigit())
    return int(digits) if digits else 1


def write_xlsx(path: Path, sheets: list[dict], defined_names: list[tuple[str, str]] | None = None, extra: dict | None = None) -> None:
    sheet_xmls = []
    sheet_tags = []
    rels = []
    for index, sheet in enumerate(sheets, start=1):
        name = sheet["name"]
        state = sheet.get("state")
        state_attr = f' state="{_esc(state)}"' if state and state != "visible" else ""
        sheet_tags.append(
            f'<sheet name="{_esc(name)}" sheetId="{index}"{state_attr} r:id="rId{index}"/>'
        )
        rels.append(
            f'<Relationship Id="rId{index}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{index}.xml"/>'
        )
        by_row: dict[int, list[str]] = {}
        for cell in sheet.get("cells") or []:
            by_row.setdefault(_row_number(cell["r"]), []).append(_cell_xml(cell))
        rows = "".join(
            f'<row r="{row}">{"".join(by_row[row])}</row>' for row in sorted(by_row)
        )
        tail = []
        merges = sheet.get("merges") or []
        if merges:
            tail.append(
                f'<mergeCells count="{len(merges)}">'
                + "".join(f'<mergeCell ref="{_esc(item)}"/>' for item in merges)
                + "</mergeCells>"
            )
        validations = int(sheet.get("validations") or 0)
        if validations:
            tail.append(
                f'<dataValidations count="{validations}">'
                + "".join(
                    f'<dataValidation type="list" sqref="A{i}"><formula1>1</formula1></dataValidation>'
                    for i in range(1, validations + 1)
                )
                + "</dataValidations>"
            )
        cf = int(sheet.get("cf") or 0)
        if cf:
            tail.append(
                "".join(
                    f'<conditionalFormatting sqref="A{i}">'
                    '<cfRule type="expression" dxfId="0" priority="1"><formula>1</formula></cfRule>'
                    "</conditionalFormatting>"
                    for i in range(1, cf + 1)
                )
            )
        sheet_xmls.append(
            (
                f"xl/worksheets/sheet{index}.xml",
                (
                    f'<?xml version="1.0" encoding="UTF-8"?>'
                    f'<worksheet xmlns="{NS}">'
                    f"<sheetData>{rows}</sheetData>"
                    f"{''.join(tail)}"
                    "</worksheet>"
                ),
            )
        )
    names_xml = ""
    if defined_names:
        inner = "".join(
            f'<definedName name="{_esc(name)}">{_esc(ref)}</definedName>'
            for name, ref in defined_names
        )
        names_xml = f"<definedNames>{inner}</definedNames>"
    workbook = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<workbook xmlns="{NS}" xmlns:r="{REL}">'
        f"<sheets>{''.join(sheet_tags)}</sheets>"
        f"{names_xml}"
        "</workbook>"
    )
    workbook_rels = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Relationships xmlns="{PKG}">'
        f"{''.join(rels)}"
        "</Relationships>"
    )
    rels_root = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Relationships xmlns="{PKG}">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("_rels/.rels", rels_root)
        book.writestr("xl/workbook.xml", workbook)
        book.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        for name, payload in sheet_xmls:
            book.writestr(name, payload)
        for name, payload in (extra or {}).items():
            book.writestr(name, payload)


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_node_output", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SheetInventoryTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.dir = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def _run(self, files, game="zeus"):
        out = self.dir / "sheet-inventory.json"
        cmd = [sys.executable, "-m", "product.service.sheet_inventory"]
        games = [game] if isinstance(game, str) else list(game)
        for item in games:
            cmd.extend(["--game", item])
        cmd.extend(["--out", str(out)])
        cmd.extend(str(path) for path in files)
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        doc = None
        if out.is_file():
            doc = json.loads(out.read_text(encoding="utf-8"))
        return result, out, doc

    def _book(self, name="synth.xlsx"):
        return self.dir / name

    def test_inventory_counts_formulas_and_functions(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthFormulas",
                    "cells": [
                        {"r": "A1", "f": "SUM(1,2)", "v": "3"},
                        {"r": "B1", "f": "SUM(3,4)", "v": "7"},
                        {"r": "C1", "f": "_xlfn.FILTER(A1:A2,A1:A2<>0)", "v": "1"},
                        {"r": "D1", "f": "IF(SUM(1,2),1,0)", "v": "1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        book = doc["workbooks"][0]
        self.assertEqual(book["functions"]["SUM"], 3)
        self.assertEqual(book["functions"]["IF"], 1)
        self.assertEqual(book["functions"]["FILTER"], 1)
        self.assertEqual(book["totals"]["future_function_cells"], 1)
        self.assertEqual(book["totals"]["formula_cells"], 4)

    def test_inventory_shared_formula_children_count_parent_functions(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthShared",
                    "cells": [
                        {
                            "r": "A1",
                            "f": "SUMIF(B:B,C1,D:D)",
                            "f_t": "shared",
                            "f_si": "0",
                            "f_ref": "A1:A4",
                            "v": "1",
                        },
                        {"r": "A2", "f_t": "shared", "f_si": "0", "v": "1"},
                        {"r": "A3", "f_t": "shared", "f_si": "0", "v": "1"},
                        {"r": "A4", "f_t": "shared", "f_si": "0", "v": "1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        book = doc["workbooks"][0]
        self.assertEqual(book["functions"]["SUMIF"], 4)
        self.assertEqual(book["totals"]["shared_formula_cells"], 4)
        self.assertEqual(book["tabs"][0]["shared_formula_cells"], 4)

    def test_inventory_ignores_names_inside_string_literals(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthLiteral",
                    "cells": [
                        {"r": "A1", "f": 'IF(A1="VLOOKUP(x)",1,0)', "v": "1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        functions = doc["workbooks"][0]["functions"]
        self.assertNotIn("VLOOKUP", functions)
        self.assertEqual(functions.get("IF"), 1)

    def test_inventory_counts_hidden_and_very_hidden_tabs(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {"name": "SynthVisible", "cells": [{"r": "A1", "v": "1"}]},
                {"name": "SynthHidden", "state": "hidden", "cells": [{"r": "A1", "v": "1"}]},
                {"name": "SynthVeryHidden", "state": "veryHidden", "cells": [{"r": "A1", "v": "1"}]},
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        book = doc["workbooks"][0]
        self.assertEqual(book["totals"]["tabs"], 3)
        self.assertEqual(book["totals"]["hidden_tabs"], 1)
        self.assertEqual(book["totals"]["very_hidden_tabs"], 1)
        states = {tab["name"]: tab["state"] for tab in book["tabs"]}
        self.assertEqual(states["SynthVisible"], "visible")
        self.assertEqual(states["SynthHidden"], "hidden")
        self.assertEqual(states["SynthVeryHidden"], "veryHidden")

    def test_inventory_counts_cross_sheet_and_external_refs(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthOne",
                    "cells": [
                        {"r": "A1", "f": "SynthTwo!A1", "v": "1"},
                        {"r": "B1", "f": "[1]SynthTwo!A1", "v": "1"},
                        {"r": "C1", "f": "[Other.xlsx]Sheet1!A1", "v": "1"},
                    ],
                },
                {"name": "SynthTwo", "cells": [{"r": "A1", "v": "1"}]},
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        tab = doc["workbooks"][0]["tabs"][0]
        self.assertEqual(tab["cross_sheet_ref_cells"], 3)
        self.assertEqual(tab["external_ref_cells"], 2)

    def test_inventory_counts_errors_and_missing_cache(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthErrors",
                    "cells": [
                        {"r": "A1", "t": "e", "v": "#REF!"},
                        {"r": "B1", "t": "e", "v": "#REF!"},
                        {"r": "C1", "t": "e", "v": "#N/A"},
                        {"r": "D1", "f": "SUM(1,2)"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        tab = doc["workbooks"][0]["tabs"][0]
        self.assertEqual(tab["error_cells"]["#REF!"], 2)
        self.assertEqual(tab["error_cells"]["#N/A"], 1)
        self.assertEqual(tab["formula_without_cache"], 1)

    def test_inventory_counts_names_merges_validations_cf_pivot_chart_macro(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthParts",
                    "cells": [{"r": "A1", "v": "1"}],
                    "merges": ["A1:B1"],
                    "validations": 1,
                    "cf": 1,
                }
            ],
            defined_names=[("SynthNameOne", "SynthParts!$A$1"), ("SynthNameTwo", "SynthParts!$B$1")],
            extra={
                "xl/pivotTables/pivotTable1.xml": "<pivotTableDefinition/>",
                "xl/charts/chart1.xml": "<chartSpace/>",
                "xl/externalLinks/externalLink1.xml": "<externalLink/>",
                "xl/vbaProject.bin": b"synth-macro",
            },
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        totals = doc["workbooks"][0]["totals"]
        tab = doc["workbooks"][0]["tabs"][0]
        self.assertEqual(totals["defined_names"], 2)
        self.assertEqual(tab["merged_ranges"], 1)
        self.assertEqual(tab["data_validations"], 1)
        self.assertEqual(tab["conditional_formats"], 1)
        self.assertEqual(totals["pivot_tables"], 1)
        self.assertEqual(totals["charts"], 1)
        self.assertEqual(totals["external_links"], 1)
        self.assertTrue(doc["workbooks"][0]["macro_present"])

    def test_inventory_marks_unread_tabs(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {"name": KNOWN_TAB, "cells": [{"r": "A1", "v": "1"}]},
                {"name": "SynthUnreadTab", "cells": [{"r": "A1", "v": "1"}]},
                {"name": "SynthEmptyTab", "cells": []},
            ],
        )
        result, _, doc = self._run([path], game="hit2")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        by_name = {tab["name"]: tab for tab in doc["workbooks"][0]["tabs"]}
        self.assertEqual(by_name[KNOWN_TAB]["placement"]["cluster"], "central")
        self.assertEqual(by_name[KNOWN_TAB]["placement"]["destination"], "bank")
        self.assertFalse(by_name[KNOWN_TAB]["unread"])
        self.assertIsNone(by_name["SynthUnreadTab"]["placement"])
        self.assertTrue(by_name["SynthUnreadTab"]["unread"])
        self.assertIsNone(by_name["SynthEmptyTab"]["placement"])
        self.assertFalse(by_name["SynthEmptyTab"]["unread"])
        self.assertEqual(doc["workbooks"][0]["unread_tabs"], 1)

    def test_inventory_output_has_no_values_or_formula_text(self):
        path = self.dir / "합성길드표지.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthPrivate",
                    "cells": [
                        {"r": "A1", "t": "s", "v": "0"},
                        {"r": "B1", "f": f'IF(A1="{PRIVATE}",1,0)', "v": "1"},
                    ],
                }
            ],
            defined_names=[(PRIVATE, "SynthPrivate!$A$1")],
            extra={
                "xl/sharedStrings.xml": (
                    f'<?xml version="1.0" encoding="UTF-8"?>'
                    f'<sst xmlns="{NS}"><si><t>{_esc(PRIVATE)}</t></si></sst>'
                )
            },
        )
        result, out, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        dumped = json.dumps(doc, ensure_ascii=False)
        screen = result.stdout + result.stderr
        blob = dumped + screen + out.read_text(encoding="utf-8")
        self.assertNotIn(PRIVATE, blob)
        self.assertNotIn("합성길드표지.xlsx", screen)
        self.assertNotIn("합성길드표지", screen)

    def test_inventory_is_deterministic(self):
        path = self._book()
        write_xlsx(
            path,
            [{"name": "SynthOnce", "cells": [{"r": "A1", "f": "SUM(1,2)", "v": "3"}]}],
        )
        first = self._run([path])
        self.assertEqual(first[0].returncode, 0, first[0].stdout + first[0].stderr)
        first_bytes = first[1].read_bytes()
        first[1].unlink()
        second = self._run([path])
        self.assertEqual(second[0].returncode, 0, second[0].stdout + second[0].stderr)
        self.assertEqual(first[2]["inventory_hash"], second[2]["inventory_hash"])
        self.assertEqual(first_bytes, second[1].read_bytes())

    def test_inventory_refuses_oversize_and_non_xlsx(self):
        path = self._book()
        write_xlsx(path, [{"name": "SynthTiny", "cells": [{"r": "A1", "v": "1"}]}])
        with self.assertRaises(InventoryError) as oversized:
            inventory_workbook(path, "zeus", 1, max_member_bytes=1, max_total_bytes=1)
        self.assertEqual(str(oversized.exception), "workbook too large: 1")
        with self.assertRaises(InventoryError) as total:
            inventory_workbook(path, "zeus", 3, max_member_bytes=10**9, max_total_bytes=1)
        self.assertEqual(str(total.exception), "workbook too large: 3")
        other = self.dir / "not-sheet.zip"
        with zipfile.ZipFile(other, "w") as book:
            book.writestr("readme.txt", "synth")
        result, _, doc = self._run([other])
        self.assertEqual(result.returncode, 1)
        self.assertIsNone(doc)
        self.assertIn("not an xlsx: 1", result.stderr + result.stdout)
        self.assertNotIn("not-sheet.zip", result.stdout)

    def test_inventory_output_passes_artifact_check(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthCheck",
                    "cells": [
                        {"r": "A1", "f": "SUM(1,2)", "v": "3"},
                        {"r": "B1", "t": "e", "v": "#REF!"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        reasons = load_checker().check_artifact("sheet_inventory", doc)
        self.assertEqual(reasons, [])
        self.assertIn("cell_values_written: no", result.stdout)
        self.assertRegex(
            result.stdout,
            r"workbook 1: tabs \d+, hidden \d+, formula_cells \d+, functions \d+, unread_tabs \d+",
        )

    def test_inventory_strips_stacked_future_prefixes(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthStacked",
                    "cells": [
                        {"r": "A1", "f": "_xlfn._xlws.FILTER(A1:A2,A1:A2<>0)", "v": "1"},
                        {"r": "B1", "f": "_xlfn._xlws.SORT(A1:A2,1,1)", "v": "1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        functions = doc["workbooks"][0]["functions"]
        self.assertEqual(functions.get("FILTER"), 1)
        self.assertEqual(functions.get("SORT"), 1)
        self.assertNotIn("XLFN._XLWS.FILTER", functions)
        self.assertNotIn("XLFN._XLWS.SORT", functions)
        self.assertEqual(doc["workbooks"][0]["totals"]["future_function_cells"], 2)

    def test_inventory_counts_google_sheets_dummyfunction(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthSheets",
                    "cells": [
                        {
                            "r": "A1",
                            "f": (
                                'IFERROR(__xludf.DUMMYFUNCTION("QUERY(A:B,""select A '
                                "where B='"
                                + PRIVATE
                                + '\'"")"),0)'
                            ),
                            "v": "0",
                        },
                        {
                            "r": "B1",
                            "f": '__xludf.DUMMYFUNCTION("ARRAYFORMULA(SUM(A1:A3))")',
                            "v": "0",
                        },
                    ],
                }
            ],
        )
        result, out, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        book = doc["workbooks"][0]
        functions = book["functions"]
        self.assertEqual(functions.get("QUERY"), 1)
        self.assertEqual(functions.get("ARRAYFORMULA"), 1)
        self.assertEqual(functions.get("SUM"), 1)
        self.assertEqual(functions.get("IFERROR"), 1)
        self.assertNotIn("DUMMYFUNCTION", functions)
        self.assertNotIn("__XLUDF.DUMMYFUNCTION", functions)
        self.assertNotIn("XLUDF.DUMMYFUNCTION", functions)
        self.assertEqual(book["totals"]["sheets_only_function_cells"], 2)
        self.assertEqual(book["tabs"][0]["sheets_only_function_cells"], 2)
        blob = json.dumps(doc, ensure_ascii=False) + result.stdout + result.stderr + out.read_text(
            encoding="utf-8"
        )
        self.assertNotIn(PRIVATE, blob)

    def test_inventory_calc_role_failure_is_visible(self):
        path = self._book()
        write_xlsx(path, [{"name": "SynthCalcFail", "cells": [{"r": "A1", "v": "1"}]}])

        def exploding(_name):
            raise RuntimeError("synth-calc-fail")

        err = StringIO()
        with patch.object(sheet_inventory, "_ax", exploding):
            with self.assertRaises(InventoryError) as caught:
                inventory_workbook(path, "zeus", 4)
            self.assertEqual(str(caught.exception), "calc role failed: 4")
            with patch.object(sys, "stderr", err):
                code = sheet_inventory.main(
                    ["--game", "zeus", "--out", str(self.dir / "calc-fail.json"), str(path)]
                )
        self.assertEqual(code, 1)
        self.assertIn("calc role failed: 1", err.getvalue())
        self.assertFalse((self.dir / "calc-fail.json").is_file())


if __name__ == "__main__":
    unittest.main()
