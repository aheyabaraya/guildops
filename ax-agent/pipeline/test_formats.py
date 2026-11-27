"""Layouts outside the three example guilds (A5): the graph finishes and leaves the unknown visible."""

from __future__ import annotations

import json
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

from pipeline import run_pipeline  # noqa: E402
from pipeline.graph import graph_order  # noqa: E402
from pipeline.issues import issue_reasons  # noqa: E402
from pipeline.synthetic_formats import CASES, PRIVATE  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402


class FormatsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.results = {}
        for name, (build, _kinds, _no_confirm) in CASES.items():
            xlsx = cls.dir / f"{name}.xlsx"
            write_xlsx(xlsx, build())
            cls.results[name] = run_pipeline(
                {
                    "guild": f"synth-{name}",
                    "game": "zeus",
                    "workbook_ref": str(xlsx),
                    "model": "none",
                    "work_dir": str(cls.dir / "work"),
                    "model_cache_dir": str(cls.dir / "cache"),
                    "review_store": str(cls.dir / "reviews"),
                }
            )

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def binding(self, name: str) -> dict:
        result = self.results[name]
        path = self.dir / "work" / f"synth-{name}" / "runs" / result["run_id"] / "service_binding.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_every_layout_runs_all_nine_nodes_without_failing(self):
        for name, result in self.results.items():
            with self.subTest(name=name):
                self.assertEqual([row["node"] for row in result["node_log"]], graph_order())
                self.assertTrue(all(row["ok"] for row in result["node_log"]))
                self.assertIn(result["status"], {"confirmed", "needs_review"})

    def test_expected_issue_kinds_and_never_confirm_on_mismatch(self):
        for name, (_build, kinds, no_confirm) in CASES.items():
            result = self.results[name]
            with self.subTest(name=name):
                for kind in kinds:
                    self.assertIn(kind, result["issue_summary"]["by_kind"])
                if no_confirm:
                    self.assertNotEqual(result["status"], "confirmed")
                    self.assertFalse(result["confirmed_hash"])

    def test_unknown_items_stay_unresolved_and_block_confirmation(self):
        unresolved_cases = 0
        for name, result in self.results.items():
            with self.subTest(name=name):
                unresolved = [item for item in self.binding(name)["items"] if item["decision"] == "unresolved"]
                if unresolved:
                    unresolved_cases += 1
                    self.assertNotEqual(result["status"], "confirmed")
                    if result["strict_pass"]:
                        self.assertEqual(result["issue_summary"]["by_kind"].get("unresolved_item"), len(unresolved))
        self.assertGreaterEqual(unresolved_cases, 5)

    def test_confirmed_means_strict_chain_and_no_blocking_issue(self):
        for name, result in self.results.items():
            if result["status"] != "confirmed":
                continue
            with self.subTest(name=name):
                self.assertTrue(result["strict_pass"])
                self.assertTrue(result["verify_pass"])
                self.assertEqual(result["issue_summary"]["block"], 0)

    def test_no_member_name_in_any_output_and_rows_storable(self):
        for name, result in self.results.items():
            with self.subTest(name=name):
                run_dir = self.dir / "work" / f"synth-{name}" / "runs" / result["run_id"]
                self.assertNotIn(PRIVATE, json.dumps(result, ensure_ascii=False))
                for file in ("run.json", "ingest_issues.json", "sheet_inventory.json", "fidelity_report.json", "calc_definition.json"):
                    self.assertNotIn(PRIVATE, (run_dir / file).read_text(encoding="utf-8"), file)
                for row in result["issues"]:
                    self.assertEqual(issue_reasons(row), [])


if __name__ == "__main__":
    unittest.main()
