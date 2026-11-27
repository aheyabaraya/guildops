"""Calculation-role classification. Calls ax-agent/calc_graph.py."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VECTORS = json.loads((ROOT / "ax-agent" / "calc_vectors.json").read_text(encoding="utf-8"))
REAL_STRUCTURE = json.loads(
    (ROOT / "ax-agent" / "calc_real_structure.json").read_text(encoding="utf-8")
)
REAL_EXPECTED = json.loads(
    (ROOT / "ax-agent" / "calc_real_expected.json").read_text(encoding="utf-8")
)

sys.path.insert(0, str(ROOT / "ax-agent"))
import calc_graph  # noqa: E402


def _python_rows(tabs: list) -> list:
    return calc_graph.classify_calc_roles(tabs)


def _js_rows(tabs: list) -> list:
    snippet = """
import { readFileSync } from "node:fs";
import { classifyCalcRoles } from "./product/face/lib/intake/calc_graph.js";
const tabs = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(classifyCalcRoles(tabs)));
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", snippet],
        cwd=ROOT,
        input=json.dumps(tabs, ensure_ascii=False),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout.strip().splitlines()[-1])


def _js_structure_rows(structure: dict) -> list:
    snippet = """
import { readFileSync } from "node:fs";
import { classifyCalcRolesFromStructure } from "./product/face/lib/intake/calc_graph.js";
const structure = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(classifyCalcRolesFromStructure(structure)));
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", snippet],
        cwd=ROOT,
        input=json.dumps(structure, ensure_ascii=False),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout.strip().splitlines()[-1])


class CalcGraphTest(unittest.TestCase):
    def test_vector_roles_and_areas_match(self):
        book = VECTORS["synthetic_guild"]
        rows = _python_rows(book["tabs"])
        self.assertEqual(rows, book["expect"])

    def test_no_formula_unknown_tabs_stay_unplaced(self):
        book = VECTORS["no_formulas"]
        rows = _python_rows(book["tabs"])
        self.assertEqual(rows, book["expect"])
        for row in rows:
            self.assertEqual(row["area"], "unplaced")
            self.assertEqual(row["amount_effect"], "none")

    def test_result_tab_is_never_bank_ledger(self):
        rows = _python_rows(VECTORS["synthetic_guild"]["tabs"])
        results = [row for row in rows if row["calc_role"] == "result"]
        self.assertGreater(len(results), 0)
        for row in results:
            self.assertEqual(row["area"], "bank")
            self.assertEqual(row["bank_tab"], "checks")
            self.assertNotEqual(row["bank_tab"], "ledger")

    def test_referenced_tab_is_not_none(self):
        rows = _python_rows(VECTORS["synthetic_guild"]["tabs"])
        for row in rows:
            if row["feeds"]:
                self.assertNotEqual(row["calc_role"], "none", row["tab"])
            self.assertEqual(row["amount_effect"], "none", row["tab"])
            self.assertEqual(row["status"], "proposed", row["tab"])

    def test_js_and_python_agree_on_every_vector(self):
        for key, book in VECTORS.items():
            py_rows = _python_rows(book["tabs"])
            js_rows = _js_rows(book["tabs"])
            self.assertEqual(py_rows, js_rows, key)
            self.assertEqual(py_rows, book["expect"], key)

    def test_quoted_unquoted_escaped_indirect_external_refs(self):
        names = ["보스 참여 기록", "John's Tab", "Sheet1", "내판가표"]
        quoted = calc_graph.extract_formula_refs(
            "SUM('보스 참여 기록'!B:B,'내판가표'!C:C)", names, "3주차 정산내역"
        )
        self.assertEqual(quoted["refs"], ["보스 참여 기록", "내판가표"])
        unquoted = calc_graph.extract_formula_refs("Sheet1!A1+내판가표!C1", names, "other")
        self.assertIn("Sheet1", unquoted["refs"])
        self.assertIn("내판가표", unquoted["refs"])
        escaped = calc_graph.extract_formula_refs("'John''s Tab'!A1:B9", names, "other")
        self.assertEqual(escaped["refs"], ["John's Tab"])
        missing = calc_graph.extract_formula_refs("'없는탭'!A1", names, "other")
        self.assertEqual(missing["refs"], [])
        indirect = calc_graph.extract_formula_refs('INDIRECT("시트1!A1")', ["시트1"], "other")
        self.assertIn("indirect", indirect["flags"])
        self.assertEqual(indirect["refs"], [])
        external = calc_graph.extract_formula_refs("=[Other.xlsx]Sheet1!A1", names, "외부참조")
        self.assertIn("external_ref", external["flags"])
        self.assertEqual(external["refs"], [])

    def test_real_structure_tabs_match_expected(self):
        expected_tabs = REAL_EXPECTED["tabs"]
        self.assertEqual(len(expected_tabs), 73)
        matched = 0
        for book in REAL_STRUCTURE["workbooks"]:
            structure = {"tabs": book["tabs"], "edges": book["edges"]}
            rows = calc_graph.classify_from_structure(structure)
            wanted = [row for row in expected_tabs if row["game"] == book["game"]]
            self.assertEqual(len(rows), len(wanted), book["game"])
            got = {row["tab"]: row for row in rows}
            for item in wanted:
                row = got[item["name"]]
                self.assertEqual(row["calc_role"], item["calc_role"], item["name"])
                self.assertEqual(row["area"], item["area"], item["name"])
                self.assertEqual(row["bank_tab"], item["bank_tab"], item["name"])
                self.assertEqual(row["flags"], item["flags"], item["name"])
                self.assertEqual(row["amount_effect"], "none", item["name"])
                self.assertEqual(row["status"], "proposed", item["name"])
                matched += 1
        self.assertEqual(matched, 73)

    def test_js_and_python_agree_on_real_structure(self):
        for book in REAL_STRUCTURE["workbooks"]:
            structure = {"tabs": book["tabs"], "edges": book["edges"]}
            py_rows = calc_graph.classify_from_structure(structure)
            js_rows = _js_structure_rows(structure)
            self.assertEqual(py_rows, js_rows, book["game"])

    def test_cli_reads_stdin_and_keeps_amount_effect_none(self):
        payload = json.dumps(VECTORS["synthetic_guild"]["tabs"], ensure_ascii=False)
        result = subprocess.run(
            [sys.executable, "ax-agent/calc_graph.py"],
            cwd=ROOT,
            input=payload,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(rows, VECTORS["synthetic_guild"]["expect"])
        blob = json.dumps(rows)
        self.assertNotIn("approved", blob)
        self.assertNotIn("posted", blob)
