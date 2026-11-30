"""Run outputs the intake panel and the job log read: the guide in the run summary, the proposal -> review ->
confirmed decision counts, and the model calls of each node.

Run: product/bin/ax-pipeline test. Synthetic workbooks only.
Bad cases that must fail: a run whose summary has no guide while its folder has operator_guide.json, decision counts
that do not match the three files, model calls that do not add up to the run's cost or are put on the wrong node.
"""

from __future__ import annotations

import json
import subprocess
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
from pipeline import nodes as node_mod  # noqa: E402
from pipeline import test_graph as tg  # noqa: E402  (module import: its GraphTest must not be collected twice)

GUILD = tg.GUILD
simple_book = tg.simple_book


def _counts(items: list[dict]) -> dict:
    out: dict[str, int] = {}
    for item in items:
        out[item["decision"]] = out.get(item["decision"], 0) + 1
    return dict(sorted(out.items()))


class RunOutputsTest(unittest.TestCase):
    setUp = tg.GraphTest.setUp
    tearDown = tg.GraphTest.tearDown
    request = tg.GraphTest.request
    resolve_review = tg.GraphTest.resolve_review

    def folder(self, result: dict) -> Path:
        return self.dir / "work" / GUILD / "runs" / result["run_id"]

    def test_the_summary_carries_the_guide_written_to_the_run_folder(self):
        result = run_pipeline(self.request(simple_book(self.dir / "book.xlsx")))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        written = json.loads((self.folder(result) / "operator_guide.json").read_text(encoding="utf-8"))
        self.assertTrue(written["headline"] and written["next_steps"])
        self.assertEqual(result["guide"]["headline"], written["headline"])
        self.assertEqual(result["guide"]["next_steps"], written["next_steps"])
        self.assertEqual(result["guide"]["status"], "confirmed")
        stored = json.loads((self.folder(result) / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["guide"], result["guide"])
        placed = {tab["tab_index"]: tab for section in written["bundles"] for tab in section["tabs"]}
        self.assertEqual({tab["tab_index"] for tab in result["guide"]["tabs"]}, set(placed))
        for tab in result["guide"]["tabs"]:
            self.assertEqual(tab["screens"], placed[tab["tab_index"]]["screens"])

    def test_a_failed_run_still_carries_its_guide(self):
        result = run_pipeline(self.request(self.dir / "absent.xlsx"))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["guide"]["status"], "failed")
        self.assertTrue(result["guide"]["headline"])

    def test_issue_sentences_of_the_guide_match_the_issue_rows(self):
        xlsx = simple_book(self.dir / "book.xlsx", tab="SynthXYZ")
        result = run_pipeline(self.request(xlsx))
        self.assertEqual(result["status"], "needs_review")
        kinds = {row["kind"] for row in result["issues"]}
        guide_kinds = {row["kind"] for row in result["guide"]["issues"]}
        self.assertEqual(guide_kinds, kinds - {"reupload_unchanged"})
        unresolved = [row for row in result["guide"]["issues"] if row["kind"] == "unresolved_item"]
        self.assertTrue(unresolved and unresolved[0]["tab_name"] == "SynthXYZ" and "SynthXYZ" in unresolved[0]["fix_prompt"])

    def test_decisions_read_proposal_then_review_then_confirmed(self):
        xlsx = simple_book(self.dir / "book.xlsx", tab="SynthXYZ")
        first = run_pipeline(self.request(xlsx))
        review = self.resolve_review(first)
        stored = subprocess.run([sys.executable, str(HERE), "import-review", "--review-store", str(self.dir / "reviews"), str(review)],
                                capture_output=True, text=True, check=False)
        self.assertEqual(stored.returncode, 0, stored.stderr)
        second = run_pipeline(self.request(xlsx))
        self.assertEqual(second["status"], "confirmed", second["issue_summary"])
        folder = self.folder(second)
        proposal = json.loads((folder / "service_binding.json").read_text(encoding="utf-8"))["items"]
        changes = json.loads((folder / "review.json").read_text(encoding="utf-8"))["changes"]
        packets = self.dir / "work" / GUILD / "packets" / GUILD
        confirmed = json.loads((packets / f"confirmed-{second['confirmed_hash']}.json").read_text(encoding="utf-8"))["items"]
        decisions = second["decisions"]
        self.assertEqual(decisions["proposed"], _counts(proposal))
        self.assertEqual(decisions["review_changes"], len(changes))
        self.assertEqual(decisions["confirmed"], _counts(confirmed))
        self.assertIn("unresolved", decisions["proposed"])  # the proposal before review still has the open item ...
        self.assertNotIn("unresolved", decisions["confirmed"])  # ... the confirmed binding, with the review applied, does not
        self.assertNotEqual(decisions["proposed"], decisions["confirmed"])

    def test_every_node_row_counts_its_model_calls_and_they_add_up(self):
        result = run_pipeline(self.request(simple_book(self.dir / "book.xlsx")))
        rows = result["node_log"]
        self.assertTrue(all(isinstance(row.get("model_calls"), int) for row in rows))
        self.assertEqual(sum(row["model_calls"] for row in rows), int((result.get("cost") or {}).get("calls") or 0))

    def test_model_calls_go_to_the_node_that_made_them(self):
        def calling(state):
            cost = dict(state.get("cost") or {})
            cost["calls"] = int(cost.get("calls") or 0) + 2
            return {"cost": cost}

        def quiet(state):
            return {}

        state = {"cost": {"calls": 3}, "node_log": []}
        first = node_mod.timed("structure", calling)(state)
        self.assertEqual(first["node_log"][-1], {**first["node_log"][-1], "node": "structure", "model_calls": 2})
        state = {"cost": first["cost"], "node_log": first["node_log"]}
        second = node_mod.timed("implement", quiet)(state)
        self.assertEqual(second["node_log"][-1]["model_calls"], 0)
        self.assertEqual([row["model_calls"] for row in second["node_log"]], [2, 0])


if __name__ == "__main__":
    unittest.main()
