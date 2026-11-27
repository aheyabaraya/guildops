"""Formula engine covers the shared vectors and Excel-like edges."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from product.service.formula import evaluate_formula, expect_equal
from product.service.formula.values import Unsupported

ROOT = Path(__file__).resolve().parents[2]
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
        result = evaluate_formula("=INDEX(A1:A3,1)", "S", {"S": {"A1": 1}})
        self.assertIsInstance(result, Unsupported)
        self.assertEqual(result.reason, "function:INDEX")

    def test_query_select_where_order_limit(self):
        sheets = {
            "S": {
                "A1": 1,
                "A2": 2,
                "A3": 3,
                "A4": 4,
                "B1": 10,
                "B2": 20,
                "B3": 5,
                "B4": 40,
                "C1": "d",
                "C2": "c",
                "C3": "b",
                "C4": "a",
            }
        }
        got = evaluate_formula(
            '=QUERY(A1:C4,"select A, C where B >= 10 order by C desc limit 2",0)',
            "S",
            sheets,
        )
        self.assertTrue(expect_equal(got, {"array": [[1, "d"], [2, "c"]]}), got)

    def test_query_array_literal_colN(self):
        sheets = {"S": {"A1": 1, "A2": 2, "A3": 3, "B1": 0, "B2": 10, "B3": 5}}
        got = evaluate_formula(
            '=QUERY({A1:A3,B1:B3},"select Col1 where Col2 > 1",0)',
            "S",
            sheets,
        )
        self.assertTrue(expect_equal(got, {"array": [[2], [3]]}), got)

    def test_query_unsupported_clause_is_not_computed(self):
        sheets = {"S": {"A1": 1, "A2": 2, "B1": 3, "B2": 4}}
        cases = [
            ('=QUERY(A1:B2,"select A group by A",0)', "query:group by"),
            ('=QUERY(A1:B2,"select A pivot B",0)', "query:pivot"),
            ('=QUERY(A1:B2,"select A label A \'x\'",0)', "query:label"),
            ('=QUERY(A1:B2,"select A format A \'0\'",0)', "query:format"),
            ('=QUERY(A1:B2,"select sum(A)",0)', "query:sum"),
            ('=QUERY(A1:B2,"select A")', "query:headers_omitted"),
        ]
        for formula, reason in cases:
            result = evaluate_formula(formula, "S", sheets)
            self.assertIsInstance(result, Unsupported, formula)
            self.assertEqual(result.reason, reason, formula)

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

    def test_xlookup_return_row_from_vertical_lookup(self):
        sheets = {
            "S": {
                "I1": 1,
                "I2": 3,
                "I3": 5,
                "J1": "a",
                "J2": "b",
                "J3": "c",
            }
        }
        got = evaluate_formula("=XLOOKUP(1,I1:I3,I1:J3)", "S", sheets)
        self.assertTrue(expect_equal(got, {"array": [[1, "a"]]}), got)

    def test_xlookup_return_column_from_horizontal_lookup(self):
        sheets = {
            "S": {
                "A1": 1,
                "B1": 2,
                "C1": 3,
                "A2": "a",
                "B2": "b",
                "C2": "c",
                "A3": 10,
                "B3": 20,
                "C3": 30,
            }
        }
        got = evaluate_formula("=XLOOKUP(2,A1:C1,A1:C3)", "S", sheets)
        self.assertTrue(expect_equal(got, {"array": [[2], ["b"], [20]]}), got)

    def test_sort_keeps_error_cells_stable(self):
        sheets = {
            "S": {
                "G1": {"error": "#N/A"},
                "G2": {"error": "#DIV/0!"},
            }
        }
        got = evaluate_formula("=SORT(G1:G2)", "S", sheets)
        self.assertTrue(
            expect_equal(
                got,
                {"array": [[{"error": "#N/A"}], [{"error": "#DIV/0!"}]]},
            ),
            got,
        )

    def test_sort_errors_after_values(self):
        sheets = {
            "S": {
                "A1": 2,
                "A2": {"error": "#N/A"},
                "A3": 1,
            }
        }
        got = evaluate_formula("=SORT(A1:A3)", "S", sheets)
        self.assertTrue(
            expect_equal(got, {"array": [[1], [2], [{"error": "#N/A"}]]}),
            got,
        )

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
                {"array": [[1], [2], [3]]},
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
