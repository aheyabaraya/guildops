"""Operator guide (D88): bundles in platform order, fix prompts for every issue kind, retry limit."""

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
from pipeline.bundles import item_bundle  # noqa: E402
from pipeline.guide import FIX_PROMPTS, build_guide, render_html  # noqa: E402
from pipeline.issues import CATALOG, make_issue  # noqa: E402
from pipeline.synthetic_formats import wrong_cache  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402


class GuideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_book(self, xlsx: Path, guild: str = "synth-guild") -> tuple[dict, dict]:
        result = run_pipeline({"guild": guild, "game": "zeus", "workbook_ref": str(xlsx), "model": "none",
                               "work_dir": str(self.dir / "work"), "model_cache_dir": str(self.dir / "cache"),
                               "review_store": str(self.dir / "reviews")})
        run_dir = self.dir / "work" / guild / "runs" / result["run_id"]
        return result, json.loads((run_dir / "operator_guide.json").read_text(encoding="utf-8"))

    def test_every_issue_kind_has_a_fix_prompt_entry(self):
        self.assertEqual(set(FIX_PROMPTS), set(CATALOG))

    def test_guide_has_three_bundles_in_platform_order(self):
        _result, guide = self.run_book(simple_book(self.dir / "b.xlsx"))
        self.assertEqual([section["bundle"] for section in guide["bundles"]], ["members", "bank", "other"])
        self.assertEqual([section["area"] for section in guide["bundles"]], ["길드관리", "은행관리", "기타메모"])
        self.assertEqual(guide["status"], "confirmed")
        self.assertTrue(guide["next_steps"])

    def test_mismatch_issue_carries_tab_cell_and_ready_prompt(self):
        write_xlsx(self.dir / "w.xlsx", wrong_cache())
        result, guide = self.run_book(self.dir / "w.xlsx")
        self.assertEqual(guide["status"], "needs_review")
        wrong = [row for row in guide["issues"] if row["kind"] == "wrong_cell"][0]
        self.assertEqual(wrong["tab_name"], "분배")
        self.assertEqual(wrong["cells"], ["B2"])
        self.assertIn("‘분배’ 탭 B2 칸", wrong["fix_prompt"])
        for row in guide["issues"]:
            self.assertNotIn("[", row["fix_prompt"])  # no blanks for the operator to fill
        self.assertEqual(guide["issues"][0]["severity"], "block")
        html = (self.dir / "work" / "synth-guild" / "runs" / result["run_id"] / "operator_guide.html").read_text(encoding="utf-8")
        self.assertIn("대화창에 붙여 넣을 문장", html)
        self.assertIn("--accent:#5C7BA8", html)  # GuildOps face tokens

    def test_empty_prompt_kinds_stay_empty_not_unknown(self):
        for kind in ("view_only_tab", "confirm_refused", "reupload_unchanged"):
            guide = build_guide(guild="g", status="needs_review", bundles_doc=None, items=[],
                                issues=[make_issue(kind, "implement", code="strict_fail")], retries={}, tab_names={})
            rows = guide["issues"]
            self.assertTrue(all(row["fix_prompt"] == "" for row in rows), kind)

    def test_retry_count_shown_and_capped(self):
        issue = make_issue("model_failed", "structure", code="members:runner")
        guide = build_guide(guild="g", status="needs_review", bundles_doc=None, items=[], issues=[issue],
                            retries={"structure": 2}, tab_names={})
        row = guide["issues"][0]
        self.assertEqual((row["auto_retries"], row["retry_limit"]), (2, 2))
        self.assertIn("자동 재시도 2/2", render_html(guide))

    def test_distribution_inputs_vote_members_and_raw_view_does_not_vote(self):
        self.assertEqual(item_bundle({"decision": "combine", "feature": "distribution", "part": "input"}), "members")
        self.assertEqual(item_bundle({"decision": "combine", "feature": "distribution", "part": "result"}), "bank")
        self.assertIsNone(item_bundle({"decision": "keep", "slot": "guild.source"}))
        self.assertEqual(item_bundle({"decision": "keep", "slot": "staff.bids"}), "bank")

    def test_unchanged_reupload_guide_keeps_previous_bundles(self):
        xlsx = simple_book(self.dir / "b.xlsx")
        _first, guide1 = self.run_book(xlsx)
        result, guide2 = self.run_book(xlsx)
        self.assertEqual(result["status"], "unchanged")
        self.assertEqual(guide2["status"], "unchanged")
        self.assertEqual(guide2["bundles"], guide1["bundles"])
        self.assertEqual(guide2["issues"], [])

    def test_example_page_is_synthetic_and_current(self):
        from pipeline.example_guide import build

        out = build(self.dir / "example.html")
        text = out.read_text(encoding="utf-8")
        committed = (ROOT / "goals" / "streams" / "A-operator-guide-example.html").read_text(encoding="utf-8")
        self.assertEqual(text, committed, "run product/bin/ax-pipeline example-guide")
        self.assertIn("합성 예시", text)


if __name__ == "__main__":
    unittest.main()
