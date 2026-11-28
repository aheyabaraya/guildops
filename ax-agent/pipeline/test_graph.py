"""The LangGraph pipeline runs the shipped nodes end to end on synthetic workbooks.

Run: product/bin/ax-pipeline test  (= .venv/bin/python -m unittest discover -s ax-agent/pipeline -t ax-agent)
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
except ModuleNotFoundError:  # system python: the graph needs the pinned .venv
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from pipeline import run_pipeline  # noqa: E402
from pipeline import nodes as node_mod  # noqa: E402
from pipeline.graph import graph_order  # noqa: E402
from pipeline.issues import CATALOG, issue_reasons  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

PRIVATE = "SYNTH_PRIVATE_합성값"
GUILD = "synth-guild"


def simple_book(path: Path, tab: str = "Synth분배") -> Path:
    write_xlsx(
        path,
        [
            {
                "name": tab,
                "cells": [
                    {"r": "A1", "t": "str", "v": "분배"},
                    {"r": "B1", "t": "str", "v": "합계"},
                    {"r": "A2", "v": "1"},
                    {"r": "A3", "v": "2"},
                    {"r": "B2", "f": "A2+A3", "v": "3"},
                ],
            }
        ],
    )
    return path


def unsupported_book(path: Path) -> Path:
    write_xlsx(
        path,
        [
            {
                "name": "Synth분배",
                "cells": [
                    {"r": "A1", "v": "1"},
                    {"r": "B1", "f": "NOTAFUNCTION(A1)", "v": "1"},
                ],
            }
        ],
    )
    return path


class GraphTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def request(self, xlsx: Path, **extra) -> dict:
        base = {
            "guild": GUILD,
            "game": "zeus",
            "workbook_ref": str(xlsx),
            "model": "none",
            "work_dir": str(self.dir / "work"),
            "model_cache_dir": str(self.dir / "cache"),
            "review_store": str(self.dir / "reviews"),
        }
        base.update(extra)
        return base

    def resolve_review(self, result: dict) -> Path:
        """Agent review for the synthetic packet: every unresolved item -> discard scratch (no money)."""
        packet_path = self.dir / "work" / GUILD / "packets" / GUILD
        digest = result["packet_hash"]
        packet = json.loads((packet_path / f"{digest}.json").read_text(encoding="utf-8"))
        changes = []
        for item in packet["items"]:
            if item["decision"] != "unresolved":
                continue
            if item.get("money_chain") or item.get("money_candidate"):
                change = {"decision": "keep", "slot": "bank.settlements", "feature": None, "part": None}
            else:
                change = {"decision": "discard", "slot": None, "feature": None, "part": None}
            change.update({"id": item["id"], "reason": "human_decision", "evidence": "synthetic"})
            changes.append(change)
        path = self.dir / "review.json"
        path.write_text(
            json.dumps({"packet_hash": digest, "reviewer": "agent-review", "changes": changes}),
            encoding="utf-8",
        )
        return path

    def test_graph_order_is_graph_yaml_nine_nodes(self):
        self.assertEqual(
            graph_order(),
            ["frame", "evidence", "findings", "options", "structure", "human_packet", "implement", "judge_result", "handoff"],
        )
        self.assertEqual(list(node_mod.NODE_FUNCS), graph_order())

    def test_synthetic_workbook_runs_all_nodes_then_confirms_with_stored_review(self):
        # A tab no rule knows -> unresolved item -> stop point waits for the agent review.
        xlsx = simple_book(self.dir / "book.xlsx", tab="SynthXYZ")
        first = run_pipeline(self.request(xlsx))
        self.assertEqual([row["node"] for row in first["node_log"]], graph_order())
        self.assertTrue(all(row["ok"] for row in first["node_log"]))
        self.assertTrue(first["strict_pass"])
        self.assertEqual(first["status"], "needs_review")
        kinds = first["issue_summary"]["by_kind"]
        self.assertIn("review_missing", kinds)
        self.assertIn("unresolved_item", kinds)
        self.assertFalse(first["confirmed_hash"])
        review = self.resolve_review(first)
        stored = subprocess.run(
            [sys.executable, str(HERE), "import-review", "--review-store", str(self.dir / "reviews"), str(review)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(stored.returncode, 0, stored.stderr)
        second = run_pipeline(self.request(xlsx))
        self.assertEqual(second["review_source"], "stored")
        self.assertEqual(second["status"], "confirmed", second["issue_summary"])
        self.assertTrue(second["verify_pass"])
        self.assertTrue(second["confirmed_ok"])
        self.assertTrue(second["confirmed_hash"])
        for name in ("sheet_inventory", "fidelity_report", "calc_definition", "service_binding", "packet", "review", "ingest_issues"):
            self.assertIn(name, second["artifacts"])

    def test_known_tab_without_unresolved_confirms_with_empty_review(self):
        result = run_pipeline(self.request(simple_book(self.dir / "book.xlsx")))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        self.assertEqual(result["review_source"], "empty")

    def test_review_that_fails_server_validation_is_not_confirmed(self):
        xlsx = simple_book(self.dir / "book.xlsx", tab="SynthXYZ")
        first = run_pipeline(self.request(xlsx))
        review = json.loads(self.resolve_review(first).read_text(encoding="utf-8"))
        for change in review["changes"]:
            change.update({"decision": "keep", "slot": "not_a_slot"})
        from pipeline.review import store_review

        store_review(self.dir / "reviews", review)
        second = run_pipeline(self.request(xlsx))
        self.assertEqual(second["status"], "needs_review")
        self.assertIn("review_rejected", second["issue_summary"]["by_kind"])
        self.assertFalse(second["confirmed_hash"])

    def test_failed_artifact_check_stops_before_next_node(self):
        xlsx = simple_book(self.dir / "book.xlsx")
        real = node_mod._checker

        class Rejecting:
            def check_artifact(self, kind, doc, definition=None):
                if kind == "fidelity_report":
                    return ["forbidden_key:value"]
                return real().check_artifact(kind, doc, definition)

        node_mod._checker = lambda: Rejecting()
        try:
            result = run_pipeline(self.request(xlsx))
        finally:
            node_mod._checker = real
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failed_node"], "findings")
        self.assertEqual([row["node"] for row in result["node_log"]], ["frame", "evidence", "findings"])
        self.assertFalse(result["node_log"][-1]["ok"])
        self.assertIn("artifact_rejected", result["issue_summary"]["by_kind"])
        self.assertNotIn("calc_definition", result["artifacts"])

    def test_missing_workbook_fails_at_frame(self):
        result = run_pipeline(self.request(self.dir / "absent.xlsx"))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failed_node"], "frame")
        self.assertIn("workbook_unreadable", result["issue_summary"]["by_kind"])

    def run_files(self, result: dict) -> Path:
        return self.dir / "work" / GUILD / "runs" / result["run_id"]

    def test_a_failed_run_still_leaves_issue_rows_and_the_operator_guide(self):
        result = run_pipeline(self.request(self.dir / "absent.xlsx"))
        self.assertEqual(result["status"], "failed")
        folder = self.run_files(result)
        rows = json.loads((folder / "ingest_issues.json").read_text(encoding="utf-8"))["issues"]
        self.assertEqual([row["kind"] for row in rows], ["workbook_unreadable"])
        guide = json.loads((folder / "operator_guide.json").read_text(encoding="utf-8"))
        self.assertEqual((guide["kind"], guide["status"]), ("operator_guide", "failed"))
        self.assertEqual([row["kind"] for row in guide["issues"]], ["workbook_unreadable"])
        self.assertTrue((folder / "run.json").is_file())
        self.assertIn("operator_guide", result["artifacts"])

    def test_an_unsafe_guild_id_writes_no_files(self):
        result = run_pipeline(self.request(simple_book(self.dir / "b.xlsx"), guild="../x"))
        self.assertEqual(result["status"], "failed")
        self.assertFalse((self.dir / "x").exists())
        self.assertFalse((self.dir / "work").exists())

    def test_run_summary_tells_a_direct_run_from_a_job(self):
        book = simple_book(self.dir / "b.xlsx")
        direct = run_pipeline(self.request(book))
        self.assertEqual((direct["origin"], direct["job_id"], direct["rerun_of"]), ("cli", "", ""))
        saved = json.loads((self.run_files(direct) / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["origin"], saved["job_id"]), ("cli", ""))
        job = run_pipeline(self.request(book, guild="synth-guild-b", job_id="abc123", rerun_of="old1"))
        self.assertEqual((job["origin"], job["job_id"], job["rerun_of"]), ("job", "abc123", "old1"))

    def test_not_an_xlsx_fails_at_frame(self):
        bad = self.dir / "bad.xlsx"
        bad.write_text("not a zip", encoding="utf-8")
        result = run_pipeline(self.request(bad))
        self.assertEqual(result["failed_node"], "frame")

    def test_unsupported_function_finishes_graph_but_never_confirms(self):
        xlsx = unsupported_book(self.dir / "book.xlsx")
        result = run_pipeline(self.request(xlsx))
        self.assertEqual([row["node"] for row in result["node_log"]], graph_order())
        self.assertEqual(result["status"], "needs_review")
        self.assertFalse(result["strict_pass"])
        self.assertFalse(result["confirmed_hash"])
        kinds = result["issue_summary"]["by_kind"]
        self.assertIn("rejected_function", kinds)
        self.assertIn("view_only_tab", kinds)

    def test_cache_mode_miss_is_model_failure_not_crash(self):
        xlsx = simple_book(self.dir / "book.xlsx")
        result = run_pipeline(self.request(xlsx, model="cache"))
        self.assertNotEqual(result["status"], "failed")
        self.assertIn("model_failed", result["issue_summary"]["by_kind"])
        self.assertEqual(result["cost"].get("calls", 0), 0)

    def test_outputs_have_no_tab_names_or_cell_values(self):
        xlsx = simple_book(self.dir / "book.xlsx", tab=f"{PRIVATE}분배")
        result = run_pipeline(self.request(xlsx))
        text = json.dumps(result, ensure_ascii=False)
        self.assertNotIn(PRIVATE, text)
        run_dir = self.dir / "work" / GUILD / "runs" / result["run_id"]
        for name in ("run.json", "ingest_issues.json"):
            self.assertNotIn(PRIVATE, (run_dir / name).read_text(encoding="utf-8"))
        for row in result["issues"]:
            self.assertEqual(issue_reasons(row), [])

    def test_cli_exit_codes_and_value_free_output(self):
        xlsx = unsupported_book(self.dir / "book.xlsx")
        proc = subprocess.run(
            [
                sys.executable,
                str(HERE),
                "run",
                "--game",
                "zeus",
                "--guild",
                GUILD,
                "--model",
                "none",
                "--work-dir",
                str(self.dir / "work"),
                "--model-cache",
                str(self.dir / "cache"),
                "--review-store",
                str(self.dir / "reviews"),
                str(xlsx),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("status needs_review", proc.stdout)
        self.assertNotIn("Synth분배", proc.stdout)

    def test_on_step_reports_each_node(self):
        xlsx = simple_book(self.dir / "book.xlsx")
        seen = []
        run_pipeline(self.request(xlsx), on_step=lambda node, summary: seen.append(node))
        self.assertEqual(seen, graph_order())


class BundleSourceTabsTest(unittest.TestCase):
    def test_a_tab_kept_only_as_original_view_goes_to_the_guild_bundle_not_its_name_guess(self):
        from pipeline.bundles import final_bundles

        first = {
            "판매 기록": {"bundle": "bank", "source": "name"},
            "은행 입출금": {"bundle": "bank", "source": "name"},
            "공지": {"bundle": "other", "source": "name"},
        }
        items = [
            {"id": "tab:a", "tab": "판매 기록", "decision": "keep", "slot": "guild.source"},
            {"id": "in:a", "tab": "판매 기록", "decision": "keep", "slot": "guild.source"},
            {"id": "tab:b", "tab": "은행 입출금", "decision": "combine", "feature": "bank_ledger", "part": "result"},
            {"id": "tab:c", "tab": "공지", "decision": "keep", "slot": "memo"},
        ]
        out = final_bundles(first, items)
        self.assertEqual((out["판매 기록"]["final"], out["판매 기록"]["changed"]), ("members", True))
        self.assertEqual((out["은행 입출금"]["final"], out["공지"]["final"]), ("bank", "other"))  # tabs with a real vote stay
        # a tab with both an original-view block and a voting block follows the vote
        mixed = final_bundles({"판매 기록": {"bundle": "bank", "source": "name"}},
                              items[:2] + [{"id": "in:m", "tab": "판매 기록", "decision": "combine", "feature": "distribution", "part": "result"}])
        self.assertEqual(mixed["판매 기록"]["final"], "bank")


class IssueCatalogTest(unittest.TestCase):
    def test_every_kind_has_apply_message_retry(self):
        for kind, spec in CATALOG.items():
            self.assertIn(spec["severity"], {"block", "warn", "info"}, kind)
            self.assertIn(spec["guild_apply"], {"blocked", "tab_view_only", "applied", "pending"}, kind)
            self.assertIsInstance(spec["retry"], bool, kind)
            self.assertTrue(spec["message"].strip(), kind)

    def test_issue_with_tab_name_or_value_field_is_refused(self):
        from pipeline.issues import make_issue

        row = make_issue("wrong_cell", "findings", tab_index=2, cells=["B2", "합성!B3"], count=1)
        self.assertEqual(row["cells"], ["B2"])
        self.assertEqual(issue_reasons(row), [])
        bad = dict(row, tab="합성")
        self.assertIn("extra_field", issue_reasons(bad))
        bad = dict(row, message="다른 문장")
        self.assertIn("message", issue_reasons(bad))
        bad = dict(row, kind="made_up")
        self.assertIn("unknown_kind", issue_reasons(bad))

    def test_catalog_doc_matches_code(self):
        doc = (ROOT / "goals" / "streams" / "A-langgraph-ax-agent.md").read_text(encoding="utf-8")
        for kind, spec in CATALOG.items():
            self.assertIn(f"| `{kind}` | {spec['severity']} |", doc, kind)
            self.assertIn(spec["message"], doc, kind)

    def test_unknown_kind_stays_visible_as_unknown(self):
        from pipeline.issues import make_issue

        row = make_issue("made_up_kind", "structure")
        self.assertEqual(row["kind"], "unknown")
        self.assertEqual(row["code"], "made_up_kind")
        self.assertEqual(row["severity"], "block")


if __name__ == "__main__":
    unittest.main()
