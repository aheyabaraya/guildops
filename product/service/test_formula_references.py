"""INDIRECT, OFFSET and defined names: runtime values and dependency reads. Synthetic values only."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from product.service.formula import evaluate_formula
from product.service.formula.parser import parse_formula
from product.service.formula.references import ALL_SHEETS, collect_read_refs
from product.service.formula.values import ExcelError, Unsupported
from product.service.formula.workbook import (
    dependents_of_input,
    formula_text_for_store,
    load_prepared,
)
from product.service.sheet_fidelity import compute_workbook

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "check") not in sys.path:
    sys.path.insert(0, str(ROOT / "check"))

from formula_oracle import write_oracle_xlsx  # noqa: E402

SHEETS = {"W": {"A1": 1, "A2": 2, "A3": 3, "B1": "A2", "D1": 10, "D2": 20}, "Other Tab": {"B2": 7}}
NAMES = {"Rate": "W!$D$1", "Pair": "W!$D$1:$D$2"}


def _error(value) -> str:
    return value.code if isinstance(value, ExcelError) else ""


class IndirectOffsetValueTest(unittest.TestCase):
    def test_indirect_reads_text_reference(self):
        self.assertEqual(evaluate_formula('=INDIRECT("W!A2")', "C", SHEETS), 2.0)
        self.assertEqual(evaluate_formula('=INDIRECT("\'Other Tab\'!B2")', "C", SHEETS), 7.0)
        self.assertEqual(evaluate_formula("=INDIRECT(\"W!\"&W!B1)", "C", SHEETS), 2.0)
        self.assertEqual(evaluate_formula('=SUM(INDIRECT("W!A1:A3"))', "C", SHEETS), 6.0)
        self.assertEqual(evaluate_formula('=INDIRECT("W!R1C4",FALSE)', "C", SHEETS), 10.0)

    def test_indirect_bad_text_is_ref_error_not_a_value(self):
        for formula in ('=INDIRECT("not a ref")', '=INDIRECT("")', '=INDIRECT("nosuch!A1")', "=INDIRECT(W!A1)"):
            self.assertEqual(_error(evaluate_formula(formula, "C", SHEETS)), "#REF!", formula)

    def test_indirect_relative_r1c1_is_not_computed(self):
        result = evaluate_formula('=INDIRECT("W!R[1]C[1]",FALSE)', "C", SHEETS)
        self.assertIsInstance(result, Unsupported)

    def test_offset_moves_and_resizes(self):
        self.assertEqual(evaluate_formula("=OFFSET(W!A1,1,0)", "C", SHEETS), 2.0)
        self.assertEqual(evaluate_formula("=SUM(OFFSET(W!A1,0,0,3,1))", "C", SHEETS), 6.0)
        self.assertEqual(evaluate_formula("=SUM(OFFSET(W!A1:A2,0,3))", "C", SHEETS), 30.0)

    def test_offset_out_of_sheet_and_bad_size_are_errors(self):
        self.assertEqual(_error(evaluate_formula("=OFFSET(W!A1,-1,0)", "C", SHEETS)), "#REF!")
        self.assertEqual(_error(evaluate_formula("=OFFSET(W!A1,0,-1)", "C", SHEETS)), "#REF!")
        self.assertEqual(_error(evaluate_formula("=OFFSET(W!A1,0,0,0,1)", "C", SHEETS)), "#VALUE!")
        self.assertIsInstance(evaluate_formula("=OFFSET(W!A1,0,0,-2,1)", "C", SHEETS), Unsupported)

    def test_defined_names_resolve_and_unknown_name_is_not_computed(self):
        self.assertEqual(evaluate_formula("=Rate*2", "C", SHEETS, names=NAMES), 20.0)
        self.assertEqual(evaluate_formula("=SUM(Pair)", "C", SHEETS, names=NAMES), 30.0)
        self.assertEqual(evaluate_formula('=INDIRECT("Rate")', "C", SHEETS, names=NAMES), 10.0)
        self.assertIsInstance(evaluate_formula("=Missing+1", "C", SHEETS, names=NAMES), Unsupported)


class StaticReadTest(unittest.TestCase):
    def test_constant_indirect_and_offset_read_the_exact_cells(self):
        refs = collect_read_refs(parse_formula('=INDIRECT("W!A2")+OFFSET(W!A1,2,0)'))
        targets = {(r.sheet, r.c1, r.r1, r.c2, r.r2) for r in refs}
        self.assertIn(("W", 1, 2, 1, 2), targets)
        self.assertIn(("W", 1, 3, 1, 3), targets)

    def test_dynamic_indirect_reads_every_tab(self):
        refs = collect_read_refs(parse_formula('=INDIRECT(W!B1&"!A1")'))
        self.assertTrue(any(r.sheet == ALL_SHEETS for r in refs))

    def test_dynamic_offset_reads_the_whole_base_tab(self):
        refs = collect_read_refs(parse_formula("=OFFSET(W!A1,W!A1,0)"))
        whole = [r for r in refs if r.sheet == "W" and r.whole_col and r.whole_row]
        self.assertTrue(whole)


class WorkbookDependencyTest(unittest.TestCase):
    def _book(self, folder: str, formulas: dict[str, str], names: dict | None = None) -> Path:
        path = Path(folder) / "book.xlsx"
        cases = [{"id": addr, "tab": "Cases", "cell": addr, "formula": text} for addr, text in formulas.items()]
        tabs = {"W": {"A1": 1, "A2": 2, "A3": 3, "B1": "A2", "D1": 10}}
        write_oracle_xlsx(path, tabs, cases, names or {})
        return path

    def test_dynamic_indirect_recomputes_when_the_pointed_cell_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._book(folder, {"A1": '=INDIRECT("W!"&W!B1)'})
            _raw, prepared = load_prepared(path)
            computed = compute_workbook(prepared, "excel")
            self.assertEqual(computed["computed"][("Cases", 1, 1)], 2.0)
            # The text points at W!A2. Editing W!A2 (not written in the formula) must reach the formula.
            affected = dependents_of_input(prepared, "W", 1, 2)
            self.assertIn(("Cases", 1, 1), affected)
            # So must editing the text cell itself.
            self.assertIn(("Cases", 1, 1), dependents_of_input(prepared, "W", 2, 1))

    def test_constant_offset_depends_only_on_its_cell(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._book(folder, {"A1": "=OFFSET(W!A1,2,0)"})
            _raw, prepared = load_prepared(path)
            self.assertIn(("Cases", 1, 1), dependents_of_input(prepared, "W", 1, 3))
            self.assertNotIn(("Cases", 1, 1), dependents_of_input(prepared, "W", 4, 1))

    def test_defined_name_from_workbook_is_read_and_stored_as_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._book(folder, {"A1": "=Rate*2"}, {"Rate": "W!$D$1"})
            _raw, prepared = load_prepared(path)
            computed = compute_workbook(prepared, "excel")
            self.assertEqual(computed["computed"][("Cases", 1, 1)], 20.0)
            self.assertIn(("Cases", 1, 1), dependents_of_input(prepared, "W", 4, 1))
            cases_tab = next(tab for tab in prepared if tab["name"] == "Cases")
            stored = formula_text_for_store(cases_tab["work"]["A1"])
            self.assertNotIn("Rate", stored)
            self.assertIn("$D$1", stored)


if __name__ == "__main__":
    unittest.main()
