"""044 a job runs only on the job server the face sent it to (G4), against a throwaway LOCAL Postgres only.

  GUILDOPS_V07_LIVE=1 GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:<port>/guildops \
    python3 -m unittest product.service.test_v07_job_runner_remote

Never runs against the linked remote project: without a localhost DSN the whole module is skipped. Synthetic seed users
only (003). The bytes are a tiny synthetic zip header, not a workbook. Each call runs as the role that uses it: the face
as guildops_app, the job server as guildops_worker.
Bad cases that must fail: a claim by the other runner, a requeue (or a fail after three tries) by the other runner, a
server with no runner (the 030 one-argument functions) taking a targeted job, an enqueue with a runner that is not a
runner name, a re-run queued for no runner by a server that has one, and grants wider than before.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import unittest

from product.service.store import local_dsn

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
DSN = local_dsn() if LIVE else None
if not DSN or shutil.which("psql") is None:
    raise unittest.SkipTest("needs GUILDOPS_V07_LIVE=1, a localhost GUILDOPS_V07_LOCAL_DSN with 001-044, and psql")

ZEUS_OPERATOR = "cccccccc-0001-4000-8000-000000000001"
ZIP = "504b030414000000"  # a zip local-file header, synthetic
GUILDS = "('g-zeus','g-lords')"


def psql(sql: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-d", DSN, "-f", "-"],
        input=sql, capture_output=True, text=True, check=False,
    )


def scalar(sql: str) -> str:
    done = psql(sql)
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    lines = done.stdout.strip().splitlines()
    return lines[-1] if lines else ""


def as_worker(call: str) -> str:
    """One job server call as guildops_worker (the role the job server logs in with)."""
    return scalar(f"begin; set local role guildops_worker; {call}; commit;")


def enqueue(runner_sql: str | None, guild: str = "g-zeus") -> subprocess.CompletedProcess:
    """The face's call as guildops_app: the 044 four-argument form, or the 038 three-argument form when runner_sql is None."""
    args = f"'{guild}', '{ZEUS_OPERATOR}'::uuid, decode('{ZIP}', 'hex')" + ("" if runner_sql is None else f", {runner_sql}")
    return psql(
        f"""
begin;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_OPERATOR}', true);
select guildops_v07.ingest_enqueue_upload({args})->>'job_id';
commit;
"""
    )


class JobRunnerSqlTest(unittest.TestCase):
    def setUp(self):
        self.clean()

    def tearDown(self):
        self.clean()

    def clean(self):
        scalar(
            f"delete from guildops_v07.ingest_issues where guild_id in (select id from guildops_v07.guilds where slug in {GUILDS});"
            f"delete from guildops_v07.ingest_jobs where guild_id in (select id from guildops_v07.guilds where slug in {GUILDS}) and rerun_of is not null;"
            f"delete from guildops_v07.ingest_jobs where guild_id in (select id from guildops_v07.guilds where slug in {GUILDS});"
            f"delete from guildops_v07.ingest_files where guild_id in (select id from guildops_v07.guilds where slug in {GUILDS});"
            "select 1;"
        )
        # the claim takes the oldest queued job of any guild: no other queued job may sit in this throwaway database
        left = scalar("select count(*) from guildops_v07.ingest_jobs where status in ('queued', 'running');")
        if left != "0":
            raise unittest.SkipTest(f"{left} queued or running jobs of other guilds in this database")

    def queued(self, runner: str) -> str:
        done = enqueue(f"'{runner}'")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip().splitlines()[-1]

    def row(self, job_id: str) -> tuple[str, str]:
        return tuple(scalar(f"select status || '|' || coalesce(runner, '-') from guildops_v07.ingest_jobs where id = '{job_id}'").split("|"))

    def claim(self, runner_sql: str | None) -> str:
        args = "'w'" if runner_sql is None else f"'w', {runner_sql}"
        return as_worker(f"select coalesce((select job_id::text from guildops_v07.ingest_claim_job({args})), '')")

    def go_stale(self, job_id: str, attempts: int | None = None) -> None:
        extra = "" if attempts is None else f", attempts = {attempts}"
        scalar(f"update guildops_v07.ingest_jobs set updated_at = now() - interval '2 hours'{extra} where id = '{job_id}'; select 1;")

    def test_the_face_records_the_runner_and_only_that_runner_claims_it(self):
        job = self.queued("local")
        self.assertEqual(self.row(job), ("queued", "local"))
        self.assertEqual(self.claim("'modal'"), "")
        self.assertEqual(self.row(job), ("queued", "local"))
        self.assertEqual(self.claim("'local'"), job)
        self.assertEqual(self.row(job), ("running", "local"))

    def test_and_the_other_way_round(self):
        job = self.queued("modal")
        self.assertEqual(self.claim("'local'"), "")
        self.assertEqual(self.claim("'modal'"), job)

    def test_a_server_with_no_runner_takes_only_jobs_with_no_runner(self):
        targeted = self.queued("local")
        self.assertEqual(self.claim(None), "")  # 030 signature: a server not yet redeployed
        self.assertEqual(self.claim("null"), "")
        self.assertEqual(self.row(targeted), ("queued", "local"))

    def test_a_legacy_job_with_no_runner_is_claimable_by_any_server(self):
        for who in ("'modal'", "'local'", None):
            done = enqueue(None)  # the 038 three-argument call of a face not yet redeployed
            self.assertEqual(done.returncode, 0, done.stderr)
            job = done.stdout.strip().splitlines()[-1]
            self.assertEqual(self.row(job), ("queued", "-"))
            self.assertEqual(self.claim(who), job)
            scalar(f"update guildops_v07.ingest_jobs set status = 'confirmed' where id = '{job}'; select 1;")
            self.clean()

    def test_one_running_job_per_guild_holds_across_runners(self):
        job = self.queued("local")
        self.assertEqual(self.claim("'local'"), job)
        scalar(f"""insert into guildops_v07.ingest_jobs (guild_id, game, workbook_ref, actor, status, runner)
                   values (guildops_v07.guild_uuid('g-zeus'), 'zeus', 'none', 'operator-1', 'queued', 'modal'); select 1;""")
        self.assertEqual(self.claim("'modal'"), "")  # the guild's local job is running

    def test_a_stale_job_is_requeued_only_by_its_own_runner(self):
        job = self.queued("local")
        self.claim("'local'")
        self.go_stale(job)
        self.assertEqual(as_worker("select guildops_v07.ingest_requeue_stale(30, 'modal')"), "0")
        self.assertEqual(as_worker("select guildops_v07.ingest_requeue_stale(30)"), "0")  # 030 signature
        self.assertEqual(self.row(job), ("running", "local"))
        self.assertEqual(as_worker("select guildops_v07.ingest_requeue_stale(30, 'local')"), "1")
        self.assertEqual(self.row(job), ("queued", "local"))

    def test_a_stale_job_out_of_tries_is_failed_only_by_its_own_runner(self):
        job = self.queued("modal")
        self.claim("'modal'")
        self.go_stale(job, attempts=3)
        as_worker("select guildops_v07.ingest_requeue_stale(30, 'local')")
        self.assertEqual(self.row(job), ("running", "modal"))
        as_worker("select guildops_v07.ingest_requeue_stale(30, 'modal')")
        self.assertEqual(self.row(job), ("failed", "modal"))

    def test_a_stale_legacy_job_is_requeued_by_any_server(self):
        done = enqueue(None)
        job = done.stdout.strip().splitlines()[-1]
        self.claim("'local'")
        self.go_stale(job)
        self.assertEqual(as_worker("select guildops_v07.ingest_requeue_stale(30, 'modal')"), "1")

    def test_a_rerun_is_for_the_runner_of_the_server_that_queues_it(self):
        job = self.queued("local")
        self.claim("'local'")
        scalar(f"update guildops_v07.ingest_jobs set status = 'needs_review' where id = '{job}'; select 1;")
        new = as_worker(f"select guildops_v07.ingest_job_rerun('{job}'::uuid, 'operator-1', 'local')")
        self.assertEqual(self.row(new), ("queued", "local"))
        self.assertEqual(self.claim("'modal'"), "")
        read = as_worker(f"select guildops_v07.ingest_job_read('{new}'::uuid)->>'runner'")
        self.assertEqual(read, "local")  # GET /jobs/{id} says which server the job is for

    def test_bad_runner_names_are_refused_and_nothing_is_queued(self):
        for bad in ("'Modal'", "'local server'", "''", f"'{'x' * 21}'"):
            done = enqueue(bad)
            self.assertNotEqual(done.returncode, 0, bad)
            self.assertIn("bad_runner", done.stderr, bad)
        self.assertEqual(scalar("select count(*) from guildops_v07.ingest_jobs where guild_id = guildops_v07.guild_uuid('g-zeus')"), "0")
        for call in ("select * from guildops_v07.ingest_claim_job('w', 'Modal')", "select guildops_v07.ingest_requeue_stale(30, 'a b')"):
            done = psql(f"begin; set local role guildops_worker; {call}; commit;")
            self.assertIn("bad_runner", done.stderr, call)
        done = psql("insert into guildops_v07.ingest_jobs (guild_id, game, workbook_ref, actor, status, runner) "
                    "values (guildops_v07.guild_uuid('g-zeus'), 'zeus', 'none', 'a', 'queued', 'Local');")
        self.assertIn("ingest_jobs_runner_check", done.stderr)

    def test_grants_stay_as_they_were(self):
        rows = scalar(
            "select string_agg(format('%s:%s%s%s%s', p.oid::regprocedure, "
            "has_function_privilege('guildops_worker', p.oid, 'execute')::int, has_function_privilege('guildops_app', p.oid, 'execute')::int, "
            "has_function_privilege('anon', p.oid, 'execute')::int, has_function_privilege('authenticated', p.oid, 'execute')::int), ' ' order by p.oid::regprocedure::text) "
            "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
            "where n.nspname = 'guildops_v07' and p.proname in ('ingest_enqueue_upload', 'ingest_claim_job', 'ingest_requeue_stale', 'ingest_job_rerun')"
        )
        self.assertEqual(sorted(rows.split()), sorted([
            "guildops_v07.ingest_claim_job(text):1000", "guildops_v07.ingest_claim_job(text,text):1000",
            "guildops_v07.ingest_enqueue_upload(text,uuid,bytea):0100", "guildops_v07.ingest_enqueue_upload(text,uuid,bytea,text):0100",
            "guildops_v07.ingest_job_rerun(uuid,text):1000", "guildops_v07.ingest_job_rerun(uuid,text,text):1000",
            "guildops_v07.ingest_requeue_stale(integer):1000", "guildops_v07.ingest_requeue_stale(integer,text):1000",
        ]))


if __name__ == "__main__":
    unittest.main()
