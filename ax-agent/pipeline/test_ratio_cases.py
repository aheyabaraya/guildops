"""Ratio cases: the committed synthetic answers are what the engine gives now, and a ratio change lands only where it should.

Bad cases that must fail: a fixture that no longer equals a fresh engine run (the answers drifted), a weight change that
does not move the shares, a factor change that leaks into a tab that does not hold that factor, and a baseline that is not
the sheet's own values. Expected answers come from the engine and an independent recompute (ratio_cases.build_cases checks
both agree), never from a formula written in the test.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from pipeline import ratio_cases  # noqa: E402

FIXTURE = ROOT / "examples" / "ax-agent" / "ratio_cases" / "ratio_cases.json"


def by_cell(shares):
    return {(s["tab_index"], s["cell"]): s["amount"] for s in shares}


class RatioCasesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ratio-cases-test-"))
        cls.fresh = ratio_cases.build_cases(cls.tmp)
        cls.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def case(self, name):
        return next(c for c in self.fixture["cases"] if c["shape"] == name)

    def test_the_committed_answers_equal_a_fresh_engine_run(self):
        self.assertEqual(json.loads(json.dumps(self.fresh, ensure_ascii=False, sort_keys=True)), json.loads(json.dumps(self.fixture, sort_keys=True)))

    def test_every_shape_starts_at_the_sheet_and_keeps_the_chain(self):
        for entry in self.fixture["cases"]:
            self.assertTrue(entry["baseline_equals_sheet"], entry["shape"])
            self.assertEqual(entry["chain_check"], "PASS", entry["shape"])

    def test_weight_change_moves_the_shares_in_the_weighted_shape_only(self):
        zeus = self.case("zeus_like")
        base = by_cell(zeus["baseline_shares"])
        moved = by_cell(zeus["weight_scenarios"][1]["shares"])  # 70/30
        self.assertNotEqual(base, moved)
        self.assertEqual(zeus["weight_scenarios"][0]["shares"], zeus["baseline_shares"])  # 50/50 is the sheet
        for name in ("hit2_like", "lordsnine_like"):
            self.assertEqual(self.case(name)["weight_scenarios"], [], name)  # no weight cells: nothing to offer
            self.assertFalse([r for r in self.case(name)["ratios"] if r["adjustable"]], name)

    def test_a_factor_change_lands_only_in_the_tab_that_holds_it(self):
        entry = self.case("lordsnine_like")
        base = by_cell(entry["baseline_shares"])
        factors = [r for r in entry["ratios"] if r["group"] == "factors"]
        self.assertEqual(len(factors), len(entry["factor_scenarios"]))
        for ratio, scenario in zip(factors, entry["factor_scenarios"]):
            changed = {tab for (tab, cell), value in by_cell(scenario["shares"]).items() if value != base[(tab, cell)]}
            self.assertEqual(changed, {ratio["source"]["tab_index"]}, ratio["key"])

    def test_a_factor_of_one_family_leaves_the_other_family_alone(self):
        entry = self.case("hit2_like")
        base = by_cell(entry["baseline_shares"])
        c3 = next(s for s in entry["factor_scenarios"] if "c3" in s["set"])
        changed = {key for key, value in by_cell(c3["shares"]).items() if value != base[key]}
        self.assertEqual({cell for _tab, cell in changed}, {"D2", "D3", "D4"})  # the x0.5 column only, not the x1.6x0.7 one


if __name__ == "__main__":
    unittest.main()
