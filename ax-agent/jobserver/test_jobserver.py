"""Job server skeleton: token gate, job put -> worker -> status and issue rows, recalc, ref sandbox."""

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
    from fastapi.testclient import TestClient
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.worker import Settings, process_next  # noqa: E402
from pipeline import models  # noqa: E402
from pipeline import ratio_cases  # noqa: E402
from pipeline.synthetic_formats import PRIVATE, wrong_cache  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402
from pipeline.test_models import FakeClient  # noqa: E402
from pipeline.test_policy import rate_book, split_book  # noqa: E402
from product.service.formula.values import parse_a1  # noqa: E402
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

    def test_showcase_reset_empties_only_the_showcase_folders_and_needs_the_token(self):
        # D107: the seed resets g-showcase's work folder and chat documents; other guilds' folders stay.
        from jobserver.chat import chat_dir_for

        chat_dir = chat_dir_for(self.settings, {})
        made = [
            Path(self.settings.work_dir) / "g-showcase" / "distribution_policy.json",
            Path(self.settings.work_dir) / "bbbbbbbb-0001-4000-8000-0000000000a1" / "calc.sqlite",
            chat_dir / "store" / "g-showcase" / "owner" / "c.json",
            chat_dir / "conversations" / "g-showcase" / "c.jsonl",
        ]
        kept = [Path(self.settings.work_dir) / "g-hit2" / "distribution_policy.json", chat_dir / "store" / "g-hit2" / "o" / "c.json"]
        for path in made + kept:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}", encoding="utf-8")
        self.assertEqual(self.client.post("/showcase/reset").status_code, 401)
        self.assertEqual(self.client.post("/showcase/reset", headers={"X-Job-Token": "wrong"}).status_code, 401)
        response = self.client.post("/showcase/reset", headers=self.headers, json={"guild": "g-hit2"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"ok": True, "folders": 4})
        for path in made:
            self.assertFalse(path.exists(), path)
        for path in kept:
            self.assertTrue(path.exists(), path)
        self.assertEqual(self.client.post("/showcase/reset", headers=self.headers).json(), {"ok": True, "folders": 0})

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

    def test_policy_lift_endpoint_lets_the_operator_alone_lift_then_apply_and_shows_the_proof_first(self):
        # D95 (min, 2026-12-01): no second approver for ratios. The old code refused actor == approved_by here.
        rate_book(self.uploads / "rate.xlsx")
        self.put("rate.xlsx", guild="synth-rate")
        self.assertEqual(process_next(self.store, self.settings)["status"], "confirmed")
        got = self.client.get("/policy/synth-rate", headers=self.headers).json()
        keys = [r["key"] for r in got["ratios"] if not r["adjustable"]]
        body = {"guild": "synth-rate", "keys": keys, "actor": "operator-1", "approved_by": "operator-1"}
        self.assertEqual(self.client.post("/policy/lift", json=body).status_code, 401)
        unknown = self.client.post("/policy/lift", headers=self.headers, json=dict(body, keys=["w9"]))
        self.assertEqual((unknown.status_code, unknown.json()["detail"]), (400, "not_liftable"))
        self.assertEqual(self.client.post("/policy/lift", headers=self.headers, json=dict(body, guild="nobody")).status_code, 404)
        dry = self.client.post("/policy/lift", headers=self.headers, json=dict(body, dry_run=True))
        self.assertEqual((dry.status_code, dry.json()["proof"]["pass"]), (200, True))
        self.assertTrue(all(not r["adjustable"] for r in self.client.get("/policy/synth-rate", headers=self.headers).json()["ratios"]))
        done = self.client.post("/policy/lift", headers=self.headers, json=body)
        self.assertEqual(done.status_code, 200, done.text)
        after = self.client.get("/policy/synth-rate", headers=self.headers).json()
        self.assertTrue(all(r["adjustable"] and r["lifted_by"] == {"actor": "operator-1", "approved_by": "operator-1"} for r in after["ratios"]))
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

    def records_client(self, shape: str):
        """A server over the work folder of one synthetic guild shape (ratio_cases), with its layout already written."""
        case = ratio_cases._Case(shape, self.dir / shape)
        settings = Settings(token=TOKEN, upload_roots=[self.uploads], work_dir=case.work, model_cache_dir=self.dir / "c", review_store=self.dir / "r", model="none")
        return case, TestClient(create_app(settings, SqliteJobStore(self.dir / f"{shape}.sqlite")))

    def test_records_calc_gives_the_sheets_shares_and_can_be_put_back(self):
        case, client = self.records_client("hit2_like")
        body = {"guild": case.guild, "record": {"group": "g1", "value:합성품목1": 40}, "roster": list(ratio_cases.ITEMS), "actor": "operator-1"}
        self.assertEqual(client.post("/records/calc", json=body).status_code, 401)
        got = client.post("/records/calc", headers=self.headers, json=body)
        self.assertEqual(got.status_code, 200, got.text)
        self.assertTrue(got.json()["ok"], got.json())
        layout = json.loads((case.work / case.guild / "record_layout.json").read_text(encoding="utf-8"))
        item = next(i for i in layout["groups"][0]["amounts"] if i["name"] == "합성품목1")
        col, row = parse_a1(item["amount_cell"])
        edits = {(layout["groups"][0]["tab"], *parse_a1(layout["groups"][0]["writes"][0]["cell"])): 40}
        want = float(case.independent(edits=edits)[(item["tab"], col, row)])
        self.assertEqual([(l["name"], round(float(l["amount"]), 3)) for l in got.json()["lines"]], [("합성품목1", round(want, 3))])
        back = client.post("/records/restore", headers=self.headers, json={"guild": case.guild, "restore": got.json()["restore"], "actor": "operator-1"})
        self.assertEqual((back.status_code, back.json()["ok"]), (200, True))
        self.assertEqual(client.post("/records/restore", headers=self.headers, json={"guild": "nobody", "restore": got.json()["restore"], "actor": "a"}).status_code, 404)

    def test_records_layout_lists_groups_without_cell_addresses(self):
        case, client = self.records_client("lordsnine_like")
        self.assertEqual(client.get(f"/records/layout/{case.guild}").status_code, 401)
        self.assertEqual(client.get("/records/layout/nobody", headers=self.headers).status_code, 404)
        got = client.get(f"/records/layout/{case.guild}", headers=self.headers).json()
        self.assertIsNone(got["default_group"])
        self.assertEqual([g["id"] for g in got["groups"]], ["g1", "g2", "g3", "g4", "g5", "g6"])
        self.assertTrue(all(g["shape"] == "rate_rows" and g["fields"][0].startswith("value:") for g in got["groups"]))
        self.assertNotIn("cell", json.dumps(got))

    def test_records_calc_unresolved_cases_write_nothing(self):
        case, client = self.records_client("lordsnine_like")
        base = {"guild": case.guild, "record": {"value:합성품목1": 40}, "roster": list(ratio_cases.ITEMS), "actor": "operator-1"}
        ambiguous = client.post("/records/calc", headers=self.headers, json=base).json()
        self.assertEqual((ambiguous["ok"], ambiguous["unresolved"]), (False, ["group_ambiguous"]))
        nobody = client.post("/records/calc", headers=self.headers, json=dict(base, guild="nobody")).json()
        self.assertEqual((nobody["ok"], nobody["unresolved"]), (False, ["no_calc_store"]))
        off = client.post("/records/calc", headers=self.headers, json=dict(base, record={"group": "g1", "value:합성품목1": 40}, roster=[])).json()
        self.assertEqual((off["ok"], off["unresolved"]), (False, ["name_not_on_roster"]))
        self.assertEqual(client.post("/records/calc", headers=self.headers, json={"guild": "../x", "record": {}, "roster": [], "actor": "a"}).status_code, 400)

    def test_records_calc_after_policy_apply_uses_the_new_ratios(self):
        case, client = self.records_client("zeus_like")
        members = [f"합성캐릭터{i}" for i in range(1, 7)]
        record = {"budget": 90000, **{f"mark:{n}": 1 if i < 4 else 0 for i, n in enumerate(members)}}
        body = {"guild": case.guild, "record": record, "roster": members, "actor": "operator-1"}
        before = client.post("/records/calc", headers=self.headers, json=body).json()
        self.assertTrue(before["ok"], before)
        client.post("/records/restore", headers=self.headers, json={"guild": case.guild, "restore": before["restore"], "actor": "operator-1"})
        applied = client.post("/policy/apply", headers=self.headers, json={"guild": case.guild, "ratios": [{"key": "w1", "pct": 70}, {"key": "w2", "pct": 30}], "actor": "approver-1"})
        self.assertEqual(applied.status_code, 200, applied.text)
        after = client.post("/records/calc", headers=self.headers, json=body).json()
        self.assertTrue(after["ok"], after)
        layout = json.loads((case.work / case.guild / "record_layout.json").read_text(encoding="utf-8"))
        edits = {}
        for write in layout["writes"]:
            if write["field"] in record:
                edits[(write["tab"], *parse_a1(write["cell"]))] = record[write["field"]]
        policy = json.loads((case.work / case.guild / "distribution_policy.json").read_text(encoding="utf-8"))
        for ratio in [r for r in policy["ratios"] if r["group"] == "weights"]:
            edits[(case.tabs[ratio["source"]["tab_index"] - 1], *parse_a1(ratio["source"]["cell"]))] = {"w1": 0.7, "w2": 0.3}[ratio["key"]]
        computed = case.independent(edits=edits)
        want = {i["name"]: float(computed[(i["tab"], *parse_a1(i["amount_cell"]))]) for i in layout["amounts"]}
        self.assertEqual({l["name"]: float(l["amount"]) for l in after["lines"]}, {k: v for k, v in want.items()})
        self.assertNotEqual(before["lines"], after["lines"])

    def test_records_total_is_worked_out_through_the_same_lift_and_apply_paths(self):
        case, client = self.records_client("lordsnine_total_like")
        names = list(ratio_cases.NAMES)
        layout = client.get(f"/records/layout/{case.guild}", headers=self.headers).json()
        self.assertEqual([(g["id"], g["accepts_total"], g["rate"], g["rate_reason"], g["people_rows"]) for g in layout["groups"]],
                         [("g1", True, "derived", None, True), ("g2", True, "derived", None, True), ("g3", False, "fixed", "rate_no_evidence", True)])
        self.assertNotIn("cell", json.dumps(layout))
        body = {"guild": case.guild, "roster": names, "actor": "operator-1",
                "record": {"group": "g1", "total": 1000, f"value:{names[0]}": 3, f"value:{names[1]}": 5}}
        calc = lambda b=body: client.post("/records/calc", headers=self.headers, json=b).json()  # noqa: E731
        self.assertEqual(calc()["unresolved"], ["rate_not_lifted"])  # nobody approved lifting the number into an input cell yet
        keys = [r["key"] for r in json.loads((case.work / case.guild / "distribution_policy.json").read_text(encoding="utf-8"))["ratios"] if r["group"] == "factors"]
        lift = client.post("/policy/lift", headers=self.headers, json={"guild": case.guild, "keys": keys, "actor": "operator-1", "approved_by": "approver-1"})
        self.assertEqual(lift.status_code, 200, lift.text)
        first = calc()
        self.assertTrue(first["ok"], first)
        self.assertEqual({l["name"]: l["amount"] for l in first["lines"]}, {names[0]: 300, names[1]: 500})
        self.assertEqual((first["remainder"], first["derived"]["rate"]), (0, 100.0))
        client.post("/records/restore", headers=self.headers, json={"guild": case.guild, "restore": first["restore"], "actor": "operator-1"})
        by_hand = client.post("/policy/apply", headers=self.headers, json={"guild": case.guild, "ratios": [{"key": "c1", "pct": 150}], "actor": "operator-1"})
        self.assertEqual((by_hand.status_code, by_hand.json()["detail"]), (400, "derived_rate"))
        applied = client.post("/policy/apply", headers=self.headers, json={"guild": case.guild, "ratios": [{"key": "r1", "pct": 30}], "actor": "approver-1"})
        self.assertEqual(applied.status_code, 200, applied.text)
        second = calc()
        self.assertEqual({l["name"]: l["amount"] for l in second["lines"]}, {names[0]: 262.5, names[1]: 437.5})
        unexplained = calc({**body, "record": {**body["record"], "group": "g3"}})
        self.assertEqual((unexplained["ok"], unexplained["unresolved"]), (False, ["rate_unexplained"]))

    def test_a_lift_names_only_its_own_guilds_numbers(self):
        """Another guild's formula number is refused by the lift (not_liftable), and that guild's policy does not change."""
        derived, client = self.records_client("lordsnine_total_like")
        other, _ = self.records_client("zeus_like")
        other_client = TestClient(create_app(Settings(token=TOKEN, upload_roots=[self.uploads], work_dir=other.work, model_cache_dir=self.dir / "c2", review_store=self.dir / "r2", model="none"), SqliteJobStore(self.dir / "other.sqlite")))
        their_keys = [r["key"] for r in json.loads((derived.work / derived.guild / "distribution_policy.json").read_text(encoding="utf-8"))["ratios"] if r["group"] == "factors"]
        before = (other.work / other.guild / "distribution_policy.json").read_text(encoding="utf-8")
        refused = other_client.post("/policy/lift", headers=self.headers, json={"guild": other.guild, "keys": their_keys[1:2], "actor": "operator-1", "approved_by": "approver-1"})
        self.assertEqual((refused.status_code, refused.json()["detail"]), (400, "not_liftable"), refused.text)
        self.assertEqual((other.work / other.guild / "distribution_policy.json").read_text(encoding="utf-8"), before)
        # D95: the guild's own operator alone lifts its own number
        alone = client.post("/policy/lift", headers=self.headers, json={"guild": derived.guild, "keys": their_keys[:1], "actor": "operator-1", "approved_by": "operator-1"})
        self.assertEqual(alone.status_code, 200, alone.text)

    def test_bad_game_and_bad_guild_are_refused(self):
        bad_game = self.client.post("/jobs", headers=self.headers, json={"guild": "g", "game": "other", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(bad_game.status_code, 400)
        bad_guild = self.client.post("/jobs", headers=self.headers, json={"guild": "../x", "game": "zeus", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(bad_guild.status_code, 400)


if __name__ == "__main__":
    unittest.main()


class WakeTest(unittest.TestCase):
    """POST /jobs/wake (plan 23): housekeeping, then the queue drains inside the request, one job at a time."""

    setUp = JobServerTest.setUp
    tearDown = JobServerTest.tearDown
    put = JobServerTest.put

    def test_wake_needs_token(self):
        simple_book(self.uploads / "book.xlsx")
        job_id = self.put("book.xlsx")
        self.assertEqual(self.client.post("/jobs/wake").status_code, 401)
        self.assertEqual(self.client.post("/jobs/wake", headers={"X-Job-Token": "wrong"}).status_code, 401)
        self.assertEqual(self.client.get(f"/jobs/{job_id}", headers=self.headers).json()["status"], "queued")

    def test_wake_drains_queue(self):
        simple_book(self.uploads / "book.xlsx")
        first = self.put("book.xlsx", guild="synth-a")
        second = self.put("book.xlsx", guild="synth-b")
        answer = self.client.post("/jobs/wake", headers=self.headers)
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual([row["status"] for row in answer.json()["ran"]], ["confirmed", "confirmed"])
        for job_id in (first, second):
            self.assertEqual(self.client.get(f"/jobs/{job_id}", headers=self.headers).json()["status"], "confirmed")

    def test_wake_stops_starting_jobs_after_deadline(self):
        simple_book(self.uploads / "book.xlsx")
        job_id = self.put("book.xlsx")
        self.settings.wake_drain_seconds = 0
        answer = self.client.post("/jobs/wake", headers=self.headers).json()
        self.assertEqual(answer["ran"], [])
        self.assertEqual(self.client.get(f"/jobs/{job_id}", headers=self.headers).json()["status"], "queued")

    def test_wake_waits_for_running_worker_job(self):
        import threading
        import time

        simple_book(self.uploads / "book.xlsx")
        job_id = self.put("book.xlsx")
        app = self.client.app
        app.state.job_lock.acquire()  # the background worker is mid-job
        out = {}
        caller = threading.Thread(target=lambda: out.setdefault("r", self.client.post("/jobs/wake", headers=self.headers)))
        caller.start()
        time.sleep(0.5)
        self.assertTrue(caller.is_alive(), "the wake must wait for the running job, not return and let the host stop")
        self.assertEqual(self.client.get(f"/jobs/{job_id}", headers=self.headers).json()["status"], "queued")
        app.state.job_lock.release()
        caller.join(timeout=120)
        self.assertEqual([row["status"] for row in out["r"].json()["ran"]], ["confirmed"])

    def test_a_second_wake_while_one_drains_returns_at_once(self):
        import threading
        import time

        simple_book(self.uploads / "book.xlsx")
        job_id = self.put("book.xlsx")
        app = self.client.app
        app.state.job_lock.acquire()  # a long job: the first wake waits on it
        first = {}
        caller = threading.Thread(target=lambda: first.setdefault("r", self.client.post("/jobs/wake", headers=self.headers)))
        caller.start()
        time.sleep(0.5)
        started = time.monotonic()
        second = self.client.post("/jobs/wake", headers=self.headers).json()
        self.assertLess(time.monotonic() - started, 5, "a second wake must not hold a request slot")
        self.assertEqual((second["draining"], second["ran"]), (True, []))
        app.state.job_lock.release()
        caller.join(timeout=120)
        self.assertEqual([row["status"] for row in first["r"].json()["ran"]], ["confirmed"])
        self.assertEqual(self.client.get(f"/jobs/{job_id}", headers=self.headers).json()["status"], "confirmed")

    def test_wake_requeues_a_job_stopped_mid_run(self):
        simple_book(self.uploads / "book.xlsx")
        job_id = self.put("book.xlsx")
        self.assertEqual(self.store.claim()["id"], job_id)  # the container stopped here: the job stays running
        with self.store._conn() as conn:
            conn.execute("UPDATE ingest_jobs SET updated_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (job_id,))
        answer = self.client.post("/jobs/wake", headers=self.headers).json()
        self.assertEqual(answer["requeued"], 1)
        self.assertEqual(self.client.get(f"/jobs/{job_id}", headers=self.headers).json()["status"], "confirmed")

    def test_wake_with_unreachable_store_is_503_and_runs_nothing(self):
        class Down(SqliteJobStore):
            def requeue_stale(self, minutes, runner=None):
                raise OSError("down")

        client = TestClient(create_app(self.settings, Down(self.dir / "down.sqlite")))
        self.assertEqual(client.post("/jobs/wake", headers=self.headers).status_code, 503)

