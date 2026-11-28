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
from pipeline import models  # noqa: E402
from pipeline.synthetic_formats import PRIVATE, wrong_cache  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402
from pipeline.test_models import FakeClient  # noqa: E402
from pipeline.test_policy import rate_book, split_book  # noqa: E402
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

    def test_run_json_carries_the_job_id_the_platform_hangs_buttons_on(self):
        import json

        simple_book(self.uploads / "book.xlsx")
        job_id = self.put("book.xlsx")
        result = process_next(self.store, self.settings)
        saved = json.loads((self.dir / "work" / "synth-guild" / "runs" / result["run_id"] / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["origin"], saved["job_id"], saved["rerun_of"]), ("job", job_id, ""))
        self.assertTrue((self.dir / "work" / "synth-guild" / "runs" / result["run_id"] / "operator_guide.json").is_file())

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

    def api_settings(self):
        self.settings.model = "api"

    def failing_client(self):
        import anthropic, httpx
        from types import SimpleNamespace

        client = FakeClient()
        error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid"))

        def create(**kwargs):
            raise error

        client.messages = SimpleNamespace(create=create)
        client.beta = SimpleNamespace(messages=client.messages)
        return client

    def test_rerun_classify_after_total_model_failure(self):
        self.api_settings()
        self.addCleanup(lambda: models.CLIENT_OVERRIDE.update(client=None))
        simple_book(self.uploads / "book.xlsx")
        models.CLIENT_OVERRIDE["client"] = self.failing_client()
        first = self.put("book.xlsx")
        self.assertEqual(process_next(self.store, self.settings)["status"], "needs_review")
        job = self.client.get(f"/jobs/{first}", headers=self.headers).json()
        self.assertEqual(job["status"], "needs_review")  # not confirmed
        self.assertIn("classification_failed", {row["kind"] for row in job["issues"]})
        # a second job of the guild waits for the first (auto-retry) job: finish the queue before the person acts
        while process_next(self.store, self.settings):
            pass
        models.CLIENT_OVERRIDE["client"] = FakeClient()
        response = self.client.post(f"/jobs/{first}/rerun-classify", headers=self.headers, json={"actor": "operator-1"})
        self.assertEqual(response.status_code, 202, response.text)
        body = response.json()
        self.assertEqual((body["status"], body["rerun_of"]), ("queued", first))
        queued = self.client.get(f"/jobs/{body['job_id']}", headers=self.headers).json()
        self.assertTrue(queued["fresh_classify"])
        self.assertEqual(queued["rerun_of"], first)
        rerun_result = process_next(self.store, self.settings)
        self.assertEqual(rerun_result["status"], "confirmed")
        import json as _json

        saved = _json.loads((self.dir / "work" / "synth-guild" / "runs" / rerun_result["run_id"] / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["job_id"], saved["rerun_of"]), (body["job_id"], first))

    def test_rerun_that_fails_again_lands_in_review_again_without_an_automatic_retry(self):
        self.api_settings()
        self.addCleanup(lambda: models.CLIENT_OVERRIDE.update(client=None))
        simple_book(self.uploads / "book.xlsx")
        models.CLIENT_OVERRIDE["client"] = self.failing_client()
        first = self.put("book.xlsx", guild="synth-b")
        process_next(self.store, self.settings)
        while process_next(self.store, self.settings):
            pass
        again = self.client.post(f"/jobs/{first}/rerun-classify", headers=self.headers, json={"actor": "operator-1"}).json()["job_id"]
        self.assertEqual(process_next(self.store, self.settings)["status"], "needs_review")
        job = self.client.get(f"/jobs/{again}", headers=self.headers).json()
        self.assertEqual(job["status"], "needs_review")
        self.assertIn("classification_failed", {row["kind"] for row in job["issues"]})
        self.assertIsNone(process_next(self.store, self.settings))  # a person's re-run queues no automatic retry

    def test_rerun_classify_refusals(self):
        self.api_settings()
        simple_book(self.uploads / "book.xlsx")
        body = {"actor": "operator-1"}
        self.assertEqual(self.client.post("/jobs/x/rerun-classify", json=body).status_code, 401)
        self.assertEqual(self.client.post("/jobs/nope/rerun-classify", headers=self.headers, json=body).status_code, 404)
        models.CLIENT_OVERRIDE["client"] = FakeClient()
        self.addCleanup(lambda: models.CLIENT_OVERRIDE.update(client=None))
        done = self.put("book.xlsx")
        queued = self.client.post(f"/jobs/{done}/rerun-classify", headers=self.headers, json=body)
        self.assertEqual((queued.status_code, queued.json()["detail"]), (409, "not_waiting_for_review"))
        process_next(self.store, self.settings)
        confirmed = self.client.post(f"/jobs/{done}/rerun-classify", headers=self.headers, json=body)
        self.assertEqual((confirmed.status_code, confirmed.json()["detail"]), (409, "not_waiting_for_review"))
        # a job waiting for review, but another job of the guild is active
        self.store.finish(done, {"status": "needs_review", "issues": []})
        self.put("book.xlsx")
        busy = self.client.post(f"/jobs/{done}/rerun-classify", headers=self.headers, json=body)
        self.assertEqual((busy.status_code, busy.json()["detail"]), (409, "job_active"))
        # cache / none modes cannot call a model
        while process_next(self.store, self.settings):
            pass
        self.store.finish(done, {"status": "needs_review", "issues": []})
        self.settings.model = "none"
        off = self.client.post(f"/jobs/{done}/rerun-classify", headers=self.headers, json=body)
        self.assertEqual((off.status_code, off.json()["detail"]), (409, "model_off"))

    def test_policy_endpoints_read_and_adjust_the_guild_ratios(self):
        body = {"guild": "synth-guild", "ratios": [{"key": "w1", "pct": 70}, {"key": "w2", "pct": 30}], "actor": "operator-1"}
        self.assertEqual(self.client.post("/policy/apply", json=body).status_code, 401)
        self.assertEqual(self.client.get("/policy/synth-guild").status_code, 401)
        self.assertEqual(self.client.get("/policy/nobody", headers=self.headers).status_code, 404)
        self.assertEqual(self.client.post("/policy/apply", headers=self.headers, json=dict(body, guild="nobody")).status_code, 404)
        split_book(self.uploads / "split.xlsx")
        self.put("split.xlsx")
        self.assertEqual(process_next(self.store, self.settings)["status"], "confirmed")
        got = self.client.get("/policy/synth-guild", headers=self.headers).json()
        self.assertEqual((got["kind"], got["method"], got["params"]), ("distribution_policy", "sheet_formula", {"w_power": 0.5, "w_participation": 0.5}))
        bad = self.client.post("/policy/apply", headers=self.headers, json=dict(body, ratios=[{"key": "w1", "pct": 70}]))
        self.assertEqual((bad.status_code, bad.json()["detail"]), (400, "pct_not_100"))
        ok = self.client.post("/policy/apply", headers=self.headers, json=body)
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual((ok.json()["changed"], ok.json()["verify_pass"]), (["w1", "w2"], True))
        self.assertEqual(self.client.get("/policy/synth-guild", headers=self.headers).json()["params"], {"w_power": 0.7, "w_participation": 0.3})

    def test_policy_lift_endpoint_needs_a_different_approver_and_shows_the_proof_first(self):
        rate_book(self.uploads / "rate.xlsx")
        self.put("rate.xlsx", guild="synth-rate")
        self.assertEqual(process_next(self.store, self.settings)["status"], "confirmed")
        got = self.client.get("/policy/synth-rate", headers=self.headers).json()
        keys = [r["key"] for r in got["ratios"] if not r["adjustable"]]
        body = {"guild": "synth-rate", "keys": keys, "actor": "operator-1", "approved_by": "approver-1"}
        self.assertEqual(self.client.post("/policy/lift", json=body).status_code, 401)
        self_approved = self.client.post("/policy/lift", headers=self.headers, json=dict(body, approved_by="operator-1"))
        self.assertEqual((self_approved.status_code, self_approved.json()["detail"]), (400, "approver_must_differ"))
        unknown = self.client.post("/policy/lift", headers=self.headers, json=dict(body, keys=["w9"]))
        self.assertEqual((unknown.status_code, unknown.json()["detail"]), (400, "not_liftable"))
        self.assertEqual(self.client.post("/policy/lift", headers=self.headers, json=dict(body, guild="nobody")).status_code, 404)
        dry = self.client.post("/policy/lift", headers=self.headers, json=dict(body, dry_run=True))
        self.assertEqual((dry.status_code, dry.json()["proof"]["pass"]), (200, True))
        self.assertTrue(all(not r["adjustable"] for r in self.client.get("/policy/synth-rate", headers=self.headers).json()["ratios"]))
        done = self.client.post("/policy/lift", headers=self.headers, json=body)
        self.assertEqual(done.status_code, 200, done.text)
        after = self.client.get("/policy/synth-rate", headers=self.headers).json()
        self.assertTrue(all(r["adjustable"] and r["lifted_by"]["approved_by"] == "approver-1" for r in after["ratios"]))
        ok = self.client.post("/policy/apply", headers=self.headers, json={"guild": "synth-rate", "ratios": [{"key": keys[0], "pct": 250}], "actor": "operator-1"})
        self.assertEqual((ok.status_code, ok.json()["verify_pass"]), (200, True))

    def test_model_cache_and_review_store_can_be_pointed_elsewhere_by_environment(self):
        import os
        from unittest import mock

        from jobserver.app import settings_from_env

        env = {"GUILDOPS_JOB_TOKEN": "t", "GUILDOPS_PIPELINE_MODEL_CACHE": str(self.dir / "mc"), "GUILDOPS_PIPELINE_REVIEW_STORE": str(self.dir / "rs")}
        with mock.patch.dict(os.environ, env):
            got = settings_from_env()
        self.assertEqual((got.model_cache_dir, got.review_store), (self.dir / "mc", self.dir / "rs"))

    def test_bad_game_and_bad_guild_are_refused(self):
        bad_game = self.client.post("/jobs", headers=self.headers, json={"guild": "g", "game": "other", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(bad_game.status_code, 400)
        bad_guild = self.client.post("/jobs", headers=self.headers, json={"guild": "../x", "game": "zeus", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(bad_guild.status_code, 400)


if __name__ == "__main__":
    unittest.main()
