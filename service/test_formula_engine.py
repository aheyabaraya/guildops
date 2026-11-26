"""Formula engine covers the shared vectors and Excel-like edges."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from service.formula import evaluate_formula, expect_equal
from service.formula.values import Unsupported

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "ax-agent" / "formula_vectors.json"


def load_vectors():
    return json.loads(VECTORS.read_text(encoding="utf-8"))


class FormulaEngineTest(unittest.TestCase):
    def test_formula_vectors_all_pass(self):
        data = load_vectors()
        sheets = data["sheets"]
        self.assertGreaterEqual(len(data["cases"]), 80)
        failed = []
        for case in data["cases"]:
            got = evaluate_formula(case["formula"], case["sheet"], sheets)
            if not expect_equal(got, case["expect"]):
                failed.append((case["id"], case["expect"], got))
        self.assertEqual(failed, [], failed[:8])

    def test_unsupported_function_is_not_computed(self):
        result = evaluate_formula('=QUERY(A1:B2,"select A")', "S", {"S": {"A1": 1}})
        self.assertIsInstance(result, Unsupported)
        self.assertEqual(result.reason, "function:QUERY")

    def test_operator_precedence(self):
        sheets = {"S": {}}
        self.assertTrue(expect_equal(evaluate_formula("=-2^2", "S", sheets), 4))
        self.assertTrue(expect_equal(evaluate_formula('=2+3*4&"x"', "S", sheets), "14x"))
        self.assertTrue(expect_equal(evaluate_formula("=50%*2", "S", sheets), 1))

    def test_criteria_wildcards_and_operators(self):
        sheets = {"S": {"A1": "axc", "A2": "abc", "A3": "y", "A4": 5, "A5": 1}}
        self.assertTrue(expect_equal(evaluate_formula('=COUNTIF(A1:A3,"a?c")', "S", sheets), 2))
        self.assertTrue(expect_equal(evaluate_formula('=COUNTIF(A4:A5,">=5")', "S", sheets), 1))
        self.assertTrue(expect_equal(evaluate_formula('=COUNTIF(A1:A5,"<>y")', "S", sheets), 4))

    def test_vlookup_approx_and_exact(self):
        sheets = {"S": {"A1": 1, "A2": 3, "A3": 5, "B1": "a", "B2": "b", "B3": "c"}}
        self.assertTrue(expect_equal(evaluate_formula("=VLOOKUP(3,A1:B3,2,FALSE)", "S", sheets), "b"))
        self.assertTrue(expect_equal(evaluate_formula("=VLOOKUP(4,A1:B3,2,TRUE)", "S", sheets), "b"))
        self.assertTrue(
            expect_equal(
                evaluate_formula("=VLOOKUP(0,A1:B3,2,TRUE)", "S", sheets),
                {"error": "#N/A"},
            )
        )

    def test_xlookup_modes(self):
        sheets = {"S": {"A1": 1, "A2": 2, "A3": 4, "B1": "a", "B2": "b", "B3": "c"}}
        self.assertTrue(expect_equal(evaluate_formula("=XLOOKUP(1,A1:A3,B1:B3,,0,1)", "S", sheets), "a"))
        self.assertTrue(expect_equal(evaluate_formula("=XLOOKUP(2,A1:A3,B1:B3,,0,-1)", "S", sheets), "b"))
        self.assertTrue(expect_equal(evaluate_formula("=XLOOKUP(3,A1:A3,B1:B3,,-1)", "S", sheets), "b"))
        result = evaluate_formula("=XLOOKUP(1,A1:A3,B1:B3,,0,2)", "S", sheets)
        self.assertIsInstance(result, Unsupported)
        self.assertEqual(result.reason, "xlookup_mode")

    def test_trunc_rounddown_decimal_edges(self):
        sheets = {"S": {}}
        self.assertTrue(expect_equal(evaluate_formula("=TRUNC(-2.7)", "S", sheets), -2))
        self.assertTrue(expect_equal(evaluate_formula("=TRUNC(2.675,2)", "S", sheets), 2.67))
        self.assertTrue(expect_equal(evaluate_formula("=ROUNDDOWN(2.675,2)", "S", sheets), 2.67))
        self.assertTrue(expect_equal(evaluate_formula("=ROUNDDOWN(-2.675,2)", "S", sheets), -2.67))

    def test_array_arithmetic_and_filter_sort_sequence(self):
        sheets = {"S": {"A1": 1, "A2": 2, "A3": 3, "B1": 4, "B2": 5, "B3": 6}}
        self.assertTrue(
            expect_equal(
                evaluate_formula("=A1:A3*B1:B3", "S", sheets),
                {"array": [[4], [10], [18]]},
            )
        )
        self.assertTrue(
            expect_equal(
                evaluate_formula("=FILTER(A1:A3,A1:A3>1)", "S", sheets),
                {"array": [[2], [3]]},
            )
        )
        self.assertTrue(
            expect_equal(
                evaluate_formula("=SORT(A1:A3,1,-1)", "S", sheets),
                {"array": [[3], [2], [1]]},
            )
        )
        self.assertTrue(
            expect_equal(
                evaluate_formula("=SEQUENCE(2,2,1,1)", "S", sheets),
                {"array": [[1, 2], [3, 4]]},
            )
        )

    def test_blank_coercion(self):
        sheets = {"S": {"A1": 2}}
        self.assertTrue(expect_equal(evaluate_formula("=B1+A1", "S", sheets), 2))
        self.assertTrue(expect_equal(evaluate_formula('=B1&"x"', "S", sheets), "x"))
        self.assertTrue(expect_equal(evaluate_formula("=B1=0", "S", sheets), True))
        self.assertTrue(expect_equal(evaluate_formula('=B1=""', "S", sheets), True))

    def test_error_propagation(self):
        sheets = {"S": {"A1": {"error": "#N/A"}, "A2": 1}}
        self.assertTrue(expect_equal(evaluate_formula("=A1+A2", "S", sheets), {"error": "#N/A"}))
        self.assertTrue(expect_equal(evaluate_formula("=IF(A1,1,2)", "S", sheets), {"error": "#N/A"}))
        self.assertTrue(expect_equal(evaluate_formula("=ISNUMBER(A1)", "S", sheets), False))
        self.assertTrue(expect_equal(evaluate_formula("=IFERROR(A1,9)", "S", sheets), 9))


if __name__ == "__main__":
    unittest.main()
