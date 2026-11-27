"""Job server skeleton: token gate, job put -> worker -> status and issue rows, recalc, ref sandbox."""

from __future__ import annotations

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
    from fastapi.testclient import TestClient
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.worker import Settings, process_next  # noqa: E402
from pipeline.synthetic_formats import PRIVATE, wrong_cache  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

TOKEN = "synthetic-test-token"


class JobServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.uploads = self.dir / "uploads"
        self.uploads.mkdir()
        self.settings = Settings(
            token=TOKEN,
            upload_roots=[self.uploads],
            work_dir=self.dir / "work",
            model_cache_dir=self.dir / "cache",
            review_store=self.dir / "reviews",
            model="none",
        )
        self.store = SqliteJobStore(self.dir / "work" / "jobs.sqlite")
        self.client = TestClient(create_app(self.settings, self.store))
        self.headers = {"X-Job-Token": TOKEN}

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, ref: str, guild: str = "synth-guild") -> str:
        response = self.client.post("/jobs", headers=self.headers, json={"guild": guild, "game": "zeus", "workbook_ref": ref, "actor": "operator-1"})
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()["job_id"]

    def test_health_is_open_and_jobs_need_the_token(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.post("/jobs", json={}).status_code, 401)
        bad = self.client.post("/jobs", headers={"X-Job-Token": "wrong"}, json={"guild": "g", "game": "zeus", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(bad.status_code, 401)
        unset = TestClient(create_app(Settings(token="", work_dir=self.dir / "w2"), SqliteJobStore(self.dir / "w2.sqlite")))
        self.assertEqual(unset.post("/jobs", headers={"X-Job-Token": ""}, json={}).status_code, 503)

    def test_job_runs_graph_and_stores_status_and_issue_rows(self):
        simple_book(self.uploads / "book.xlsx")
        job_id = self.put("book.xlsx")
        self.assertEqual(self.client.get(f"/jobs/{job_id}", headers=self.headers).json()["status"], "queued")
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed")
        job = self.client.get(f"/jobs/{job_id}", headers=self.headers).json()
        self.assertEqual(job["status"], "confirmed")
        self.assertEqual(job["step"], "handoff")
        self.assertTrue(job["confirmed_hash"])
        # contract (A handoff): the job summary carries the definition and packet hashes the caller compares
        self.assertTrue(job["summary"]["definition_hash"])
        self.assertEqual(job["summary"]["definition_hash"], result["definition_hash"])
        self.assertEqual(job["summary"]["packet_hash"], result["packet_hash"])
        self.assertNotIn("workbook_ref", job)
        self.assertIsNone(process_next(self.store, self.settings))

    def test_mismatch_job_keeps_issue_rows_without_values(self):
        write_xlsx(self.uploads / "wrong.xlsx", wrong_cache())
        job_id = self.put("wrong.xlsx")
        process_next(self.store, self.settings)
        job = self.client.get(f"/jobs/{job_id}", headers=self.headers).json()
        self.assertEqual(job["status"], "needs_review")
        kinds = {row["kind"] for row in job["issues"]}
        self.assertIn("wrong_cell", kinds)
        wrong = [row for row in job["issues"] if row["kind"] == "wrong_cell"][0]
        self.assertEqual(wrong["cells"], ["B2"])
        self.assertEqual(wrong["tab_index"], 1)
        self.assertNotIn(PRIVATE, str(job))

    def test_workbook_ref_outside_upload_root_fails_visibly(self):
        outside = self.dir / "outside.xlsx"
        simple_book(outside)
        job_id = self.put(str(outside))
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "failed")
        job = self.client.get(f"/jobs/{job_id}", headers=self.headers).json()
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["issues"][0]["kind"], "workbook_unreadable")
        self.assertEqual(job["issues"][0]["code"], "workbook_ref")
        traversal = self.put("../outside.xlsx")
        process_next(self.store, self.settings)
        self.assertEqual(self.client.get(f"/jobs/{traversal}", headers=self.headers).json()["status"], "failed")

    def test_symlink_in_upload_root_to_outside_file_fails_visibly(self):
        outside = self.dir / "elsewhere.xlsx"
        simple_book(outside)
        (self.uploads / "linked.xlsx").symlink_to(outside)
        job_id = self.put("linked.xlsx")
        self.assertEqual(process_next(self.store, self.settings)["status"], "failed")
        job = self.client.get(f"/jobs/{job_id}", headers=self.headers).json()
        self.assertEqual([row["kind"] for row in job["issues"]], ["workbook_unreadable"])

    def test_recalc_needs_the_token(self):
        body = {"guild": "synth-guild", "tab": "Synth분배", "cell": "A2", "value": "10", "actor": "operator-1"}
        self.assertEqual(self.client.post("/recalc", json=body).status_code, 401)
        self.assertEqual(self.client.post("/recalc", headers={"X-Job-Token": "wrong"}, json=body).status_code, 401)

    def test_recalc_changes_one_input_and_recomputes_dependents(self):
        simple_book(self.uploads / "book.xlsx")
        self.put("book.xlsx")
        process_next(self.store, self.settings)
        response = self.client.post("/recalc", headers=self.headers, json={"guild": "synth-guild", "tab": "Synth분배", "cell": "A2", "value": "10", "actor": "operator-1"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["recomputed"], 1)
        formula = self.client.post("/recalc", headers=self.headers, json={"guild": "synth-guild", "tab": "Synth분배", "cell": "B2", "value": "1", "actor": "operator-1"})
        self.assertEqual(formula.status_code, 400)
        self.assertEqual(formula.json()["detail"], "not_input")
        missing = self.client.post("/recalc", headers=self.headers, json={"guild": "nobody", "tab": "x", "cell": "A1", "value": "1", "actor": "a"})
        self.assertEqual(missing.status_code, 404)

    def test_bad_game_and_bad_guild_are_refused(self):
        bad_game = self.client.post("/jobs", headers=self.headers, json={"guild": "g", "game": "other", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(bad_game.status_code, 400)
        bad_guild = self.client.post("/jobs", headers=self.headers, json={"guild": "../x", "game": "zeus", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(bad_guild.status_code, 400)


if __name__ == "__main__":
    unittest.main()
