"""B4 staff view: newest run's status, gates and issue lines; rerun only when waiting for review. Synthetic."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from product.service import jobs_view as jv


def _run(root: Path, name: str, run: dict) -> None:
    folder = root / "g-test" / "runs" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "run.json").write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")


BASE = {
    "run_id": "r1", "status": "needs_review", "origin": "job", "job_id": "job-1", "confirmed_ok": False, "strict_pass": True,
    "verify_pass": True, "issue_summary": {"total": 2},
    "node_log": [{"node": "load"}, {"node": "classify"}],
    "issues": [
        {"kind": "classification_failed", "severity": "block", "guild_apply": "pending", "retry": True,
         "message": "분류를 끝내지 못했습니다.", "code": "model_timeout", "tab_index": 3, "cells": ["A1", "B2"], "count": 1, "value": "must-not-leak"},
        {"kind": "missing_tab_ref", "severity": "warn", "guild_apply": "applied", "retry": False,
         "message": "없는 탭을 참조합니다.", "code": "x", "tab_index": None, "cells": [], "count": 2},
    ],
}


class JobsViewTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_no_runs_is_null_not_an_error(self):
        self.assertEqual(jv.build("g-test", self.root), {"run": None})

    def test_newest_run_wins_by_folder_name(self):
        _run(self.root, "20261126T000000Z-old", {**BASE, "run_id": "old", "status": "confirmed"})
        _run(self.root, "20261127T000000Z-new", BASE)
        self.assertEqual(jv.build("g-test", self.root)["run"]["run_id"], "r1")

    def test_only_listed_fields_leave_the_file_and_values_do_not(self):
        _run(self.root, "20261127T000000Z-a", BASE)
        text = json.dumps(jv.build("g-test", self.root), ensure_ascii=False)
        self.assertNotIn("must-not-leak", text)
        issue = jv.build("g-test", self.root)["run"]["issues"][0]
        self.assertEqual(set(issue), set(jv.ISSUE_KEYS) | {"cells"})

    def test_a_cli_run_never_gets_the_button_even_when_it_waits_for_review(self):
        _run(self.root, "20261127T000000Z-cli", {**BASE, "origin": "cli", "job_id": None})
        self.assertFalse(jv.build("g-test", self.root)["run"]["can_rerun"])

    def test_the_classify_failure_may_be_only_in_the_summary_counts(self):
        _run(self.root, "20261127T000000Z-s", {**BASE, "issues": [], "issue_summary": {"total": 1, "by_kind": {"model_failed": 1}}})
        self.assertTrue(jv.build("g-test", self.root)["run"]["can_rerun"])

    def test_rerun_only_when_waiting_for_review_with_a_classify_failure_and_a_job(self):
        _run(self.root, "20261127T000000Z-a", BASE)
        self.assertTrue(jv.build("g-test", self.root)["run"]["can_rerun"])
        _run(self.root, "20261128T000000Z-b", {**BASE, "status": "confirmed"})
        self.assertFalse(jv.build("g-test", self.root)["run"]["can_rerun"])
        _run(self.root, "20261128T000001Z-c", {**BASE, "job_id": None})
        self.assertFalse(jv.build("g-test", self.root)["run"]["can_rerun"])
        _run(self.root, "20261128T000002Z-d", {**BASE, "issues": [BASE["issues"][1]]})
        self.assertFalse(jv.build("g-test", self.root)["run"]["can_rerun"])

    def test_operator_guide_is_shown_when_stream_a_wrote_one_and_absent_otherwise(self):
        _run(self.root, "20261127T000000Z-a", BASE)
        self.assertIsNone(jv.build("g-test", self.root)["run"]["guide"])
        folder = self.root / "g-test" / "runs" / "20261127T000000Z-a"
        (folder / "operator_guide.json").write_text(
            json.dumps({"kind": "operator_guide", "headline": "합성 안내", "bundles": [{"label": "합성 묶음"}],
                        "next_steps": ["합성 다음 1", "합성 다음 2"],
                        "issues": [{"kind": "reupload_changed_tab", "tab_index": 1, "tab_name": "합성탭", "fix_prompt": "합성 문장"}]},
                       ensure_ascii=False),
            encoding="utf-8",
        )
        guide = jv.build("g-test", self.root)["run"]["guide"]
        # an older run folder (no guide in run.json): the file's headline AND its next steps reach the panel
        self.assertEqual(guide["headline"], "합성 안내")
        self.assertEqual(guide["next_steps"], ["합성 다음 1", "합성 다음 2"])
        self.assertEqual(guide["issues"][0], {"kind": "reupload_changed_tab", "tab_index": 1, "tab_name": "합성탭", "fix_prompt": "합성 문장"})
        (folder / "operator_guide.json").write_text("{not json", encoding="utf-8")
        self.assertIsNone(jv.build("g-test", self.root)["run"]["guide"])

    def test_the_guide_in_run_json_is_shown_with_its_next_steps(self):
        guide = {"status": "confirmed", "headline": "합성 확정 안내", "next_steps": ["합성 다음"], "issues": []}
        _run(self.root, "20261130T000000Z-g", {**BASE, "guide": guide})
        shown = jv.build("g-test", self.root)["run"]["guide"]
        self.assertEqual((shown["headline"], shown["next_steps"]), ("합성 확정 안내", ["합성 다음"]))

    def test_decisions_are_counts_only(self):
        decisions = {"proposed": {"keep": 2, "value": "must-not-leak"}, "review_changes": 2, "review_decisions": {"combine": 2},
                     "confirmed": {"combine": 2}}
        _run(self.root, "20261130T000000Z-d", {**BASE, "decisions": decisions})
        shown = jv.build("g-test", self.root)["run"]["decisions"]
        self.assertEqual(shown, {"proposed": {"keep": 2}, "review_changes": 2, "confirmed": {"combine": 2}})

    def test_cli_rejects_a_bad_guild(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(jv.main(["--guild", "x/../y"]), 2)
        self.assertIn("bad_guild", buf.getvalue())


if __name__ == "__main__":
    sys.exit(unittest.main())
