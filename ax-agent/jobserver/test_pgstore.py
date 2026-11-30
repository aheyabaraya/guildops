"""Work server on Postgres (030): claim, read the upload from the DB, write the result, rerun, expire.

Runs against a throwaway LOCAL Postgres that already has 001-030 applied (see product/db/v07/README.md):
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54339/guildops python3 -m unittest ...
Synthetic data only. Skipped when the variable or psql is missing.
Bad cases that must fail: a tampered upload, an unknown issue kind, a second running job for one guild, a rerun of a
job that is not waiting for review, with another job active, or whose file is gone.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

DSN = os.environ.get("GUILDOPS_V07_LOCAL_DSN", "")
if not DSN or shutil.which("psql") is None:
    raise unittest.SkipTest("needs GUILDOPS_V07_LOCAL_DSN (local Postgres with 001-030) and psql")
try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver.pgstore import DbError, PostgresJobStore, PsqlRunner  # noqa: E402
from jobserver.worker import RerunRefused, Settings, process_next, rerun_classify  # noqa: E402
from pipeline.issues import CATALOG  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402

RUN = PsqlRunner(DSN, local_only=True)


def q(sql: str, **params):
    return RUN.rows(f"select coalesce(json_agg(t), '[]') from ({sql}) t", **params)


class PgStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.slug = f"pg-{uuid.uuid4().hex[:10]}"
        self.guild = q("select id from guildops_v07.games limit 1")[0]["id"]
        RUN.execute("insert into guildops_v07.guilds (id, game_id, name, is_demo, slug) values (gen_random_uuid(), :'g'::uuid, :'n', false, :'s');",
                    g=self.guild, n=self.slug, s=self.slug)
        self.guild_id = q("select id from guildops_v07.guilds where slug = :'s'", s=self.slug)[0]["id"]
        self.store = PostgresJobStore(RUN, "test-worker")
        self.settings = Settings(token="t", work_dir=self.dir / "work", model_cache_dir=self.dir / "c", review_store=self.dir / "r", model="none")

    def tearDown(self):
        RUN.execute("delete from guildops_v07.ingest_issues where guild_id = :'g'::uuid; delete from guildops_v07.ingest_jobs where guild_id = :'g'::uuid "
                    "and rerun_of is not null; delete from guildops_v07.ingest_jobs where guild_id = :'g'::uuid; "
                    "delete from guildops_v07.ingest_files where guild_id = :'g'::uuid; delete from guildops_v07.guilds where id = :'g'::uuid;", g=self.guild_id)
        self.tmp.cleanup()

    def upload(self, data: bytes | None = None, *, sha: str | None = None) -> str:
        data = data if data is not None else self._book()
        digest = sha or hashlib.sha256(data).hexdigest()
        RUN.execute("insert into guildops_v07.ingest_files (guild_id, sha256, size_bytes, bytes, uploaded_by) values (:'g'::uuid, :'sha', :'n'::int, decode(:'b', 'base64'), 'test');",
                    g=self.guild_id, sha=digest, n=str(len(data)), b=__import__("base64").b64encode(data).decode())
        return q("select id from guildops_v07.ingest_files where guild_id = :'g'::uuid order by uploaded_at desc limit 1", g=self.guild_id)[0]["id"]

    def _book(self) -> bytes:
        path = simple_book(self.dir / "b.xlsx")
        return path.read_bytes()

    def queue(self, file_id: str | None, **extra) -> str:
        ref = f"ingest_files:{file_id}" if file_id else "none"
        RUN.execute("insert into guildops_v07.ingest_jobs (guild_id, game, workbook_ref, actor, status, fresh_classify) values (:'g'::uuid, 'zeus', :'ref', 'operator-1', 'queued', false);",
                    g=self.guild_id, ref=ref)
        return q("select id from guildops_v07.ingest_jobs where guild_id = :'g'::uuid order by created_at desc, id limit 1", g=self.guild_id)[0]["id"]

    def job(self, job_id: str) -> dict:
        return q("select status, step, run_id, confirmed_hash, workbook_sha256, summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job_id)[0]

    def test_claim_reads_the_upload_runs_the_graph_and_writes_the_result(self):
        job_id = self.queue(self.upload())
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed")
        row = self.job(job_id)
        self.assertEqual((row["status"], row["step"]), ("confirmed", None))
        self.assertTrue(row["confirmed_hash"] and row["run_id"] == result["run_id"])
        self.assertEqual(row["summary"]["policy"]["method"], result["policy"]["method"])
        left = q("select (delete_after - now()) < interval '25 hours' as soon from guildops_v07.ingest_files where guild_id = :'g'::uuid", g=self.guild_id)
        self.assertTrue(left[0]["soon"])  # deleted 24 hours after its job ended
        self.assertFalse((self.dir / "work" / "_incoming" / job_id).exists())  # no workbook copy is left behind
        self.assertIsNone(process_next(self.store, self.settings))

    def run_folder(self, row: dict) -> Path:
        return self.dir / "work" / self.slug / "runs" / row["run_id"]

    def test_the_job_row_carries_the_operator_guide_of_its_run(self):
        # The 2026-11-30 walkthrough: the run folder had a headline and two next steps, the panel said there was no guide.
        job_id = self.queue(self.upload())
        process_next(self.store, self.settings)
        row = self.job(job_id)
        written = json.loads((self.run_folder(row) / "operator_guide.json").read_text(encoding="utf-8"))
        guide = row["summary"]["guide"]
        self.assertTrue(written["headline"] and written["next_steps"])
        self.assertEqual((guide["headline"], guide["next_steps"]), (written["headline"], written["next_steps"]))
        decisions = row["summary"]["decisions"]
        self.assertEqual(sum(decisions["proposed"].values()), sum(decisions["confirmed"].values()))
        self.assertTrue(all(isinstance(node["model_calls"], int) for node in row["summary"]["node_log"]))

    def test_a_reupload_with_a_changed_tab_is_confirmed_with_a_guided_issue(self):
        first = self.queue(self.upload())
        process_next(self.store, self.settings)
        self.assertEqual(self.job(first)["status"], "confirmed")
        from pipeline.test_graph import write_xlsx

        changed = self.dir / "changed.xlsx"
        write_xlsx(changed, [{"name": "Synth분배", "cells": [
            {"r": "A1", "t": "str", "v": "분배"}, {"r": "B1", "t": "str", "v": "합계"}, {"r": "C1", "t": "str", "v": "비고"},
            {"r": "A2", "v": "1"}, {"r": "A3", "v": "2"}, {"r": "B2", "f": "A2+A3", "v": "3"}]}])
        second = self.queue(self.upload(changed.read_bytes()))
        process_next(self.store, self.settings)
        row = self.job(second)
        issues = RUN.rows("select coalesce(jsonb_agg(t), '[]') from (select kind, guild_apply, tab_index from guildops_v07.ingest_issues "
                          "where job_id = :'j'::uuid) t", j=second)  # jsonb_agg: one line however many rows
        self.assertEqual(row["status"], "confirmed")
        self.assertIn({"kind": "reupload_changed_tab", "guild_apply": "pending", "tab_index": 1}, issues)
        prompts = [item for item in row["summary"]["guide"]["issues"] if item["kind"] == "reupload_changed_tab"]
        self.assertEqual(prompts[0]["tab_index"], 1)
        self.assertIn("Synth분배", prompts[0]["fix_prompt"])

    def test_a_job_drained_by_the_wake_endpoint_logs_every_line_and_says_where_it_ran(self):
        # 2026-11-30 remote run: job.log had only server_start and wake. The wake path on the database store must log the
        # claimed -> node -> finished lines, and the job row must name the server that ran it.
        import io

        from fastapi.testclient import TestClient

        from jobserver import joblog
        from jobserver.app import create_app
        from pipeline.graph import graph_order

        job_id = self.queue(self.upload())
        stream = io.StringIO()
        joblog.set_stream(stream)
        try:
            self.settings.runner = "local"
            client = TestClient(create_app(self.settings, self.store))
            answer = client.post("/jobs/wake", headers={"X-Job-Token": "t"})
        finally:
            joblog.set_stream(None)
        self.assertEqual(answer.status_code, 200, answer.text)
        rows = [json.loads(line) for line in stream.getvalue().splitlines()]
        mine = [row for row in rows if row.get("job") == job_id]
        self.assertEqual([mine[0]["event"], mine[-1]["event"]], ["job_claimed", "job_finished"])
        self.assertEqual([row["node"] for row in mine if row["event"] == "node_end"], graph_order())
        self.assertTrue(all(isinstance(row["model_calls"], int) for row in mine if row["event"] == "node_end"))
        self.assertEqual((rows[-1]["event"], rows[-1]["ran"]), ("wake_done", 1))
        self.assertEqual(self.job(job_id)["summary"]["ran_on"], "local")
        self.assertNotIn("postgres", stream.getvalue())

    def test_a_tampered_upload_fails_visibly_and_the_job_is_not_confirmed(self):
        job_id = self.queue(self.upload(sha="0" * 64))
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.job(job_id)["status"], "failed")
        self.assertEqual(q("select kind from guildops_v07.ingest_issues where job_id = :'j'::uuid", j=job_id)[0]["kind"], "workbook_unreadable")

    def test_a_job_without_a_file_fails_visibly(self):
        job_id = self.queue(None)
        self.assertEqual(process_next(self.store, self.settings)["status"], "failed")
        self.assertEqual(self.job(job_id)["status"], "failed")

    def test_one_running_job_per_guild(self):
        first, second = self.queue(self.upload()), self.queue(self.upload())
        claimed = self.store.claim()
        self.assertEqual(claimed["id"], first)
        self.assertIsNone(self.store.claim())  # the second waits while the first runs
        self.store.finish(first, {"status": "confirmed", "run_id": "r1", "issues": []})
        self.assertEqual(self.store.claim()["id"], second)

    def test_unknown_issue_kind_is_refused_by_the_database(self):
        job_id = self.queue(self.upload())
        self.store.claim()
        bad = {"kind": "made_up", "node": "x", "severity": "warn", "guild_apply": "applied", "retry": False, "message": "m", "code": "c", "tab_index": None, "cells": [], "count": 1}
        with self.assertRaises(DbError):
            self.store.finish(job_id, {"status": "needs_review", "run_id": "r", "issues": [bad]})
        self.assertEqual(self.job(job_id)["status"], "running")  # nothing half-written

    def test_every_graph_issue_kind_is_accepted_by_the_check(self):
        job_id = self.queue(self.upload())
        self.store.claim()
        rows = [{"kind": k, "node": "n", "severity": v["severity"], "guild_apply": v["guild_apply"], "retry": bool(v["retry"]), "message": v["message"],
                 "code": "c", "tab_index": None, "cells": [], "count": 1} for k, v in CATALOG.items()]
        self.store.finish(job_id, {"status": "needs_review", "run_id": "r", "issues": rows})
        self.assertEqual(q("select count(*)::int as n from guildops_v07.ingest_issues where job_id = :'j'::uuid", j=job_id)[0]["n"], len(CATALOG))

    def test_rerun_goes_through_the_database_checks(self):
        job_id = self.queue(self.upload())
        self.store.claim()
        self.store.finish(job_id, {"status": "needs_review", "run_id": "r", "issues": []})
        model = Settings(token="t", work_dir=self.dir / "w2", model="api")
        with self.assertRaises(RerunRefused) as off:
            rerun_classify(self.store, self.settings, job_id, "operator-1")
        self.assertEqual(off.exception.code, "model_off")
        new_id = rerun_classify(self.store, model, job_id, "operator-1")
        row = q("select status, fresh_classify, rerun_of from guildops_v07.ingest_jobs where id = :'j'::uuid", j=new_id)[0]
        self.assertEqual((row["status"], row["fresh_classify"], row["rerun_of"]), ("queued", True, job_id))
        with self.assertRaises(RerunRefused) as busy:
            rerun_classify(self.store, model, job_id, "operator-1")
        self.assertEqual(busy.exception.code, "job_active")
        with self.assertRaises(RerunRefused) as unknown:
            rerun_classify(self.store, model, str(uuid.uuid4()), "operator-1")
        self.assertEqual((unknown.exception.code, unknown.exception.status_code), ("unknown_job", 404))

    def test_rerun_refuses_a_confirmed_job_and_a_deleted_file(self):
        model = Settings(token="t", work_dir=self.dir / "w2", model="api")
        done = self.queue(self.upload())
        self.store.claim()
        self.store.finish(done, {"status": "confirmed", "run_id": "r", "issues": []})
        with self.assertRaises(RerunRefused) as confirmed:
            rerun_classify(self.store, model, done, "operator-1")
        self.assertEqual(confirmed.exception.code, "not_waiting_for_review")
        RUN.execute("update guildops_v07.ingest_jobs set status = 'needs_review' where id = :'j'::uuid; update guildops_v07.ingest_files set delete_after = now() - interval '1 hour' where guild_id = :'g'::uuid; select guildops_v07.ingest_files_expire();", j=done, g=self.guild_id)
        with self.assertRaises(RerunRefused) as gone:
            rerun_classify(self.store, model, done, "operator-1")
        self.assertEqual(gone.exception.code, "file_expired")

    def test_expire_keeps_files_of_queued_jobs_and_stale_running_jobs_are_requeued_twice_then_failed(self):
        file_id = self.upload()
        queued = self.queue(file_id)
        RUN.execute("update guildops_v07.ingest_files set delete_after = now() - interval '1 hour' where guild_id = :'g'::uuid; select guildops_v07.ingest_files_expire();", g=self.guild_id)
        self.assertEqual(q("select count(*)::int as n from guildops_v07.ingest_files where guild_id = :'g'::uuid", g=self.guild_id)[0]["n"], 1)
        for attempt in (1, 2, 3):
            self.assertEqual(self.store.claim()["id"], queued)
            RUN.execute("update guildops_v07.ingest_jobs set updated_at = now() - interval '2 hours' where id = :'j'::uuid; select guildops_v07.ingest_requeue_stale(30);", j=queued)
            expected = "queued" if attempt < 3 else "failed"
            self.assertEqual(self.job(queued)["status"], expected, attempt)

    def test_the_http_surface_on_the_database_store(self):
        from fastapi.testclient import TestClient

        from jobserver.app import create_app

        settings = Settings(token="tok", work_dir=self.dir / "w3", model="api")
        client = TestClient(create_app(settings, self.store))
        head = {"X-Job-Token": "tok"}
        queued = client.post("/jobs", headers=head, json={"guild": self.slug, "game": "zeus", "workbook_ref": "x.xlsx", "actor": "a"})
        self.assertEqual((queued.status_code, queued.json()["detail"]), (501, "jobs_are_queued_by_the_platform"))
        job_id = self.queue(self.upload())
        self.store.claim()
        issue = {"kind": "policy_unresolved", "node": "implement", "severity": "warn", "guild_apply": "applied", "retry": False, "message": "m", "code": "weight_roles", "tab_index": 3, "cells": ["B2"], "count": 1}
        self.store.finish(job_id, {"status": "needs_review", "run_id": "r1", "issues": [issue]})
        got = client.get(f"/jobs/{job_id}", headers=head).json()
        self.assertEqual((got["status"], got["issues"][0]["kind"], got["issues"][0]["cells"]), ("needs_review", "policy_unresolved", ["B2"]))
        self.assertNotIn("workbook_ref", got)
        self.assertEqual(client.get(f"/jobs/{uuid.uuid4()}", headers=head).status_code, 404)
        new = client.post(f"/jobs/{job_id}/rerun-classify", headers=head, json={"actor": "operator-1"})
        self.assertEqual((new.status_code, new.json()["rerun_of"]), (202, job_id))
        busy = client.post(f"/jobs/{job_id}/rerun-classify", headers=head, json={"actor": "operator-1"})
        self.assertEqual((busy.status_code, busy.json()["detail"]), (409, "job_active"))

    def test_the_worker_role_has_no_table_access(self):
        import subprocess

        out = subprocess.run(["psql", "-X", "-A", "-t", "-d", DSN, "-c",
                              "select has_table_privilege('guildops_worker', 'guildops_v07.ingest_files', 'select'), "
                              "has_table_privilege('guildops_worker', 'guildops_v07.ingest_jobs', 'select'), "
                              "has_function_privilege('guildops_worker', 'guildops_v07.ingest_claim_job(text)', 'execute'), "
                              "has_function_privilege('public', 'guildops_v07.ingest_claim_job(text)', 'execute')"], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "f|f|t|f")



class WakeRecoveryTest(unittest.TestCase):
    """POST /jobs/wake on the database store (plan 23): a container stopped mid-run leaves a job `running`; the next wake
    requeues it and runs it. Expired uploads are deleted and their job cannot run again."""

    setUp = PgStoreTest.setUp
    tearDown = PgStoreTest.tearDown
    upload = PgStoreTest.upload
    _book = PgStoreTest._book
    queue = PgStoreTest.queue
    job = PgStoreTest.job

    def wake(self, model: str = "none"):
        from fastapi.testclient import TestClient

        from jobserver.app import create_app

        settings = Settings(token="tok", work_dir=self.dir / "work", model_cache_dir=self.dir / "c", review_store=self.dir / "r", model=model)
        self.client = TestClient(create_app(settings, self.store))
        answer = self.client.post("/jobs/wake", headers={"X-Job-Token": "tok"})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def stop_mid_run(self, job_id: str, minutes: int) -> None:
        self.assertEqual(self.store.claim()["id"], job_id)  # claimed, then the container stopped: no finish
        self.store.step(job_id, "frame")
        RUN.execute("update guildops_v07.ingest_jobs set updated_at = now() - make_interval(mins => :'m'::int) where id = :'j'::uuid;", j=job_id, m=str(minutes))

    def test_stale_running_job_is_requeued_and_run(self):
        job_id = self.queue(self.upload())
        self.stop_mid_run(job_id, 11)
        answer = self.wake()
        self.assertEqual(answer["requeued"], 1)
        self.assertEqual([row["status"] for row in answer["ran"]], ["confirmed"])
        self.assertEqual(self.job(job_id)["status"], "confirmed")

    def test_third_stale_attempt_fails_visibly(self):
        job_id = self.queue(self.upload())
        self.stop_mid_run(job_id, 11)
        RUN.execute("update guildops_v07.ingest_jobs set attempts = 3 where id = :'j'::uuid;", j=job_id)
        answer = self.wake()
        self.assertEqual((answer["requeued"], answer["ran"]), (0, []))
        self.assertEqual(self.job(job_id)["status"], "failed")

    def test_fresh_running_job_is_left_alone(self):
        job_id = self.queue(self.upload())
        self.stop_mid_run(job_id, 1)
        answer = self.wake()
        self.assertEqual((answer["requeued"], answer["ran"]), (0, []))
        self.assertEqual(self.job(job_id)["status"], "running")  # still inside the 10 minute window

    def test_expired_file_removed_and_rerun_refused(self):
        job_id = self.queue(self.upload())
        self.store.claim()
        self.store.finish(job_id, {"status": "needs_review", "run_id": "r", "issues": []})
        RUN.execute("update guildops_v07.ingest_files set delete_after = now() - interval '1 minute' where guild_id = :'g'::uuid;", g=self.guild_id)
        answer = self.wake(model="api")
        self.assertEqual(answer["expired"], 1)
        self.assertEqual(q("select count(*)::int as n from guildops_v07.ingest_files where guild_id = :'g'::uuid", g=self.guild_id)[0]["n"], 0)
        refused = self.client.post(f"/jobs/{job_id}/rerun-classify", headers={"X-Job-Token": "tok"}, json={"actor": "operator-1"})
        self.assertEqual((refused.status_code, refused.json()["detail"]), (409, "file_expired"))

    def test_queued_job_without_file_fails(self):
        job_id = self.queue(str(uuid.uuid4()))  # its file row is gone
        answer = self.wake()
        self.assertEqual([(row["status"], row["fail_code"]) for row in answer["ran"]], [("failed", "file_missing")])
        row = self.job(job_id)
        self.assertEqual(row["status"], "failed")
        self.assertIsNone(row["confirmed_hash"])


if __name__ == "__main__":
    unittest.main()
