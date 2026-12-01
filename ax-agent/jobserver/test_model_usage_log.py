"""D64 (SQL 057, 2026-12-01): every model call of a sheet analysis goes to model_usage_logs.

The hosted preview had only `operator_chat` rows: the graph's calls were summed in the job row's summary.cost and
nowhere else. Now the worker collects each call of a job's run (pipeline/call_log.py, fed by every runner's meter) and
writes one row per call through `ingest_job_record_model_calls` (057): feature mapping, backend, model, tokens, cost,
latency, ok, the job's guild, the graph node.

Bad cases that must fail: a confirmed job with model calls and no usage rows (the bug), rows that do not match the calls
(count, tokens, backend), a second write logging twice, a malformed row stored, a usage write failure failing the job,
a failed `claude -p` call left out, and any prompt or tab text reaching a row.

The unit tests need only the agent .venv; the Postgres tests need a throwaway LOCAL Postgres with 001-057:
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54373/guildops product/bin/ax-pipeline test
Synthetic data only; the throwaway guild and its rows are removed. No key, no network (fake model clients).
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)
try:
    import langgraph  # noqa: F401
    import anthropic  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver import joblog  # noqa: E402
from pipeline import call_log, models  # noqa: E402
from pipeline import test_models as fakes  # noqa: E402  (FakeClient: the Anthropic API stand-in)
from pipeline.models import UsageMeter, guarded_local_runner  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402
from product.service.triage_model import PROMPT_SEPARATOR, ModelTriageError  # noqa: E402

DSN = os.environ.get("GUILDOPS_V07_LOCAL_DSN", "")
ZEUS_GAME = "aaaaaaaa-0001-4000-8000-000000000001"
TAB = "SynthXYZ"


class CallLogTest(unittest.TestCase):
    """No database: what one run's collection keeps."""

    def test_every_metered_call_is_kept_with_its_node_and_nothing_outside_a_collection(self):
        meter = UsageMeter()
        meter.add({"ok": True, "backend": "anthropic_api", "model": "claude-sonnet-5-5", "input_tokens": 5})
        with call_log.collect() as calls:
            call_log.set_node("structure")
            meter.add({"ok": True, "backend": "anthropic_api", "model": "claude-sonnet-5-5", "input_tokens": 1200,
                       "output_tokens": 80, "cache_read_tokens": 7, "cache_write_tokens": 3, "cost_usd": 0.0032,
                       "latency_ms": 40, "error_kind": None, "prompt": "SECRET " + TAB})
            call_log.set_node("power_column")
            meter.add({"ok": False, "backend": "grok_cli", "model": "grok-4.6"})  # not a pipeline backend: left out
        meter.add({"ok": True, "backend": "claude_cli", "model": "claude-haiku-5-5"})
        self.assertEqual(meter.calls, 4)  # the meter counts every call; the log keeps the pipeline backends
        self.assertEqual(calls, [{
            "node": "structure", "backend": "anthropic_api", "model": "claude-sonnet-5-5", "input_tokens": 1200,
            "output_tokens": 80, "cache_read_tokens": 7, "cache_write_tokens": 3, "cost_usd": 0.0032, "latency_ms": 40,
            "ok": True, "error_kind": None,
        }])
        self.assertNotIn("SECRET", json.dumps(calls))

    def test_a_failed_claude_cli_call_is_a_logged_call_with_its_code_only(self):
        def broken(_prompt):
            raise ModelTriageError("runner", "timeout")

        def noisy(_prompt):
            raise ModelTriageError("runner", "Error: " + TAB + " could not be read")

        with call_log.collect() as calls:
            call_log.set_node("structure")
            for cli in (broken, noisy):
                runner = guarded_local_runner(UsageMeter(), model="claude-haiku-5-5", cli=cli)
                with self.assertRaises(ModelTriageError):
                    runner(f"context{PROMPT_SEPARATOR}[]")
        self.assertEqual([(c["backend"], c["model"], c["ok"], c["error_kind"]) for c in calls],
                         [("claude_cli", "claude-haiku-5-5", False, "timeout"), ("claude_cli", "claude-haiku-5-5", False, "runner")])
        self.assertNotIn(TAB, json.dumps(calls, ensure_ascii=False))


if DSN and shutil.which("psql"):
    from jobserver.pg_cleanup import remove_job_rows  # noqa: E402
    from jobserver.pgstore import DbError, PostgresJobStore, PsqlRunner  # noqa: E402
    from jobserver.worker import Settings, process_next  # noqa: E402

    RUN = PsqlRunner(DSN, local_only=True)

    def q(sql: str, **params):
        return RUN.rows(f"select coalesce(jsonb_agg(t), '[]') from ({sql}) t", **params)

    def has_057() -> bool:
        return bool(q("select 1 from pg_proc where proname = 'ingest_job_record_model_calls'"))
else:
    RUN = None

    def has_057() -> bool:
        return False


@unittest.skipUnless(RUN is not None and has_057(), "needs GUILDOPS_V07_LOCAL_DSN (local Postgres with 001-057) and psql")
class UsageLogStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.jobs: list[str] = []
        self.slug = f"g-usage-{uuid.uuid4().hex[:8]}"
        RUN.execute("insert into guildops_v07.guilds (game_id, name, is_demo, slug) values (:'game'::uuid, :'s', false, :'s');",
                    game=ZEUS_GAME, s=self.slug)
        self.guild = q("select id from guildops_v07.guilds where slug = :'s'", s=self.slug)[0]["id"]
        self.op = str(uuid.uuid4())
        RUN.execute("insert into guildops_v07.users (id, display_name) values (:'u'::uuid, 'synthetic-operator');"
                    " insert into guildops_v07.memberships (user_id, guild_id, role) values (:'u'::uuid, :'g'::uuid, 'operator');",
                    u=self.op, g=self.guild)
        self.store = PostgresJobStore(RUN, "test-worker")
        self.client = fakes.FakeClient()
        models.CLIENT_OVERRIDE["client"] = self.client
        self.settings = Settings(token="t", work_dir=self.dir / "work", model_cache_dir=self.dir / "c",
                                 review_store=self.dir / "r", model="api")

    def tearDown(self):
        models.CLIENT_OVERRIDE["client"] = None
        models.CLI_OVERRIDE["cli"] = None
        for job in self.jobs:
            remove_job_rows(RUN, job)
        RUN.execute(
            "delete from guildops_v07.model_usage_logs where guild_id = :'g'::uuid;"
            " delete from guildops_v07.roster_candidates where guild_id = :'g'::uuid;"
            " delete from guildops_v07.service_bindings where guild_id = :'g'::uuid;"
            " delete from guildops_v07.calc_results where guild_id = :'g'::uuid;"
            " delete from guildops_v07.calc_inputs where guild_id = :'g'::uuid;"
            " delete from guildops_v07.calc_definitions where guild_id = :'g'::uuid;"
            " delete from guildops_v07.audit_events where guild_id = :'g'::uuid;"
            " delete from guildops_v07.ingest_issues where guild_id = :'g'::uuid;"
            " delete from guildops_v07.ingest_jobs where guild_id = :'g'::uuid;"
            " delete from guildops_v07.ingest_files where guild_id = :'g'::uuid;"
            " delete from guildops_v07.memberships where guild_id = :'g'::uuid;"
            " delete from guildops_v07.users where id = :'u'::uuid;"
            " delete from guildops_v07.rm_guild_version where guild_id = :'g'::uuid;"
            " delete from guildops_v07.rm_guild_day where guild_id = :'g'::uuid;"
            " delete from guildops_v07.guilds where id = :'g'::uuid;",
            g=self.guild, u=self.op,
        )
        self.tmp.cleanup()

    def queue(self) -> str:
        data = simple_book(self.dir / f"b-{len(self.jobs)}.xlsx", tab=TAB).read_bytes()
        RUN.execute(
            "insert into guildops_v07.ingest_files (guild_id, sha256, size_bytes, bytes, uploaded_by)"
            " values (:'g'::uuid, :'sha', :'n'::int, decode(:'b', 'base64'), :'a');",
            g=self.guild, sha=hashlib.sha256(data).hexdigest(), n=str(len(data)), b=base64.b64encode(data).decode(), a=self.op,
        )
        file_id = q("select id from guildops_v07.ingest_files where guild_id = :'g'::uuid order by uploaded_at desc limit 1", g=self.guild)[0]["id"]
        RUN.execute(
            "insert into guildops_v07.ingest_jobs (guild_id, game, workbook_ref, actor, status) values (:'g'::uuid, 'zeus', :'ref', :'a', 'queued');",
            g=self.guild, ref=f"ingest_files:{file_id}", a=self.op,
        )
        job = q("select id from guildops_v07.ingest_jobs where workbook_ref = :'ref'", ref=f"ingest_files:{file_id}")[0]["id"]
        self.jobs.append(job)
        return job

    def run_job(self) -> tuple[str, dict, str]:
        job = self.queue()
        stream = io.StringIO()
        joblog.set_stream(stream)
        try:
            with redirect_stderr(io.StringIO()):
                result = process_next(self.store, self.settings)
        finally:
            joblog.set_stream(None)
        return job, result, stream.getvalue()

    def rows(self, job: str) -> list[dict]:
        return q("select * from guildops_v07.model_usage_logs where job_id = :'j'::uuid order by call_index", j=job)

    def test_a_confirmed_job_writes_one_row_per_model_call(self):
        job, result, log = self.run_job()
        self.assertEqual(result["status"], "confirmed", result.get("issue_summary"))
        rows = self.rows(job)
        self.assertEqual(len(self.client.calls), 2)  # classification, review
        self.assertEqual(len(rows), len(self.client.calls))
        self.assertEqual(len(rows), result["cost"]["calls"])
        self.assertEqual([r["call_index"] for r in rows], [0, 1])
        for row in rows:
            self.assertEqual((row["feature"], row["backend"], row["model"]), ("mapping", "anthropic_api", models.profile(None)[0]))
            self.assertEqual((row["input_tokens"], row["output_tokens"], row["cache_read_tokens"], row["cache_write_tokens"]), (1200, 80, 0, 0))
            self.assertEqual((row["guild_id"], row["user_id"], row["ok"], row["error_kind"]), (self.guild, self.op, True, None))
            self.assertGreater(float(row["cost_usd"]), 0)
            self.assertIsNotNone(row["latency_ms"])
        self.assertEqual(sum(float(r["cost_usd"]) for r in rows), result["cost"]["cost_usd"])
        self.assertTrue(all(r["node"] for r in rows), rows)
        self.assertNotIn(TAB, json.dumps(rows, ensure_ascii=False))
        self.assertIn('"event": "model_calls_logged"', log)

    def test_claude_cli_calls_are_logged_with_their_backend_and_cache_tokens(self):
        def fake_cli(_prompt):
            return json.dumps({"structured_output": {"items": []}, "total_cost_usd": 0.0021,
                               "usage": {"input_tokens": 10, "output_tokens": 2, "cache_read_input_tokens": 300,
                                         "cache_creation_input_tokens": 40},
                               "modelUsage": {"claude-haiku-5-5": {}}})

        models.CLI_OVERRIDE["cli"] = fake_cli
        self.settings.model = "local"
        job, result, _log = self.run_job()
        rows = self.rows(job)
        self.assertGreater(len(rows), 0)
        self.assertEqual(len(rows), result["cost"]["calls"])  # not confirmed (the review asks again): still logged
        self.assertEqual({(r["backend"], r["model"], r["input_tokens"], r["output_tokens"], r["cache_read_tokens"],
                           r["cache_write_tokens"], float(r["cost_usd"])) for r in rows},
                         {("claude_cli", "claude-haiku-5-5", 10, 2, 300, 40, 0.0021)})

    def test_the_same_job_logged_again_writes_nothing_twice(self):
        job, _result, _log = self.run_job()
        before = len(self.rows(job))
        again = self.store.record_model_calls(job, [
            {"node": "structure", "backend": "anthropic_api", "model": "claude-sonnet-5-5", "input_tokens": 1,
             "output_tokens": 1, "ok": True}] * before)
        self.assertEqual((again["logged"], again["skipped"]), (0, before))
        self.assertEqual(len(self.rows(job)), before)

    def test_malformed_rows_are_skipped_and_other_jobs_are_refused(self):
        job, _result, _log = self.run_job()
        RUN.execute("delete from guildops_v07.model_usage_logs where job_id = :'j'::uuid;", j=job)
        good = {"node": "structure", "backend": "anthropic_api", "model": "claude-sonnet-5-5", "input_tokens": 3,
                "output_tokens": 4, "cost_usd": 1.2e-05, "latency_ms": 9, "ok": True, "error_kind": None}
        out = self.store.record_model_calls(job, [
            good,
            {**good, "model": "a model with words " + TAB},  # text where a model id goes
            {**good, "backend": "grok_cli"},
            {**good, "input_tokens": -1},
            {**good, "error_kind": "Traceback: " + TAB},
            {**good, "ok": "yes"},
            "not a row",
        ])
        self.assertEqual((out["logged"], out["skipped"]), (1, 6))
        self.assertEqual([(r["input_tokens"], float(r["cost_usd"])) for r in self.rows(job)], [(3, 0.000012)])
        with self.assertRaises(DbError) as unknown:
            self.store.record_model_calls(str(uuid.uuid4()), [good])
        self.assertEqual(unknown.exception.message, "unknown_job")
        queued = self.queue()
        with self.assertRaises(DbError) as waiting:
            self.store.record_model_calls(queued, [good])
        self.assertEqual(waiting.exception.message, "job_not_finished")
        with self.assertRaises(DbError) as too_many:
            self.store.record_model_calls(job, [good] * 501)
        self.assertEqual(too_many.exception.message, "bad_calls")

    def test_a_failed_usage_write_never_fails_the_job(self):
        with mock.patch.object(PostgresJobStore, "record_model_calls", side_effect=DbError("db_sql:42883")):
            job, result, log = self.run_job()
        self.assertEqual(result["status"], "confirmed")
        row = q("select status, summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]
        self.assertEqual(row["status"], "confirmed")
        self.assertEqual(row["summary"]["binding_store"]["status"], "stored")
        self.assertIn('"where": "usage"', log)
        self.assertEqual(self.rows(job), [])


if __name__ == "__main__":
    unittest.main()
