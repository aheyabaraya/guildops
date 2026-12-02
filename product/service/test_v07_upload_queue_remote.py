"""038 ingest_enqueue_upload against a throwaway LOCAL Postgres only (plan 23).

  GUILDOPS_V07_LIVE=1 GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:<port>/guildops \
    python3 -m unittest product.service.test_v07_upload_queue_remote

Never runs against the linked remote project: without a localhost DSN the whole module is skipped.
Synthetic seed users only (003). The bytes are a tiny synthetic zip header, not a workbook.
Bad cases that must fail: a member, the approver (063, D100), another guild's operator, an actor that is not the session user, a demo guild,
an empty / oversize / non-zip file, a second upload while a job is active, the app role reading ingest_files.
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
    raise unittest.SkipTest("needs GUILDOPS_V07_LIVE=1, a localhost GUILDOPS_V07_LOCAL_DSN with 001-038, and psql")

ZEUS_OPERATOR = "cccccccc-0001-4000-8000-000000000001"
ZEUS_APPROVER = "cccccccc-0001-4000-8000-000000000002"
ZEUS_MEMBER = "cccccccc-0001-4000-8000-000000000003"
LORDS_OPERATOR = "cccccccc-0001-4000-8000-000000000004"
ZIP = "504b030414000000"  # a zip local-file header, synthetic


def psql(sql: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-d", DSN, "-f", "-"],
        input=sql, capture_output=True, text=True, check=False,
    )


def scalar(sql: str) -> str:
    done = psql(sql)
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return done.stdout.strip().splitlines()[-1] if done.stdout.strip() else ""


def enqueue(user: str, guild: str = "g-zeus", actor: str | None = None, hex_bytes: str = ZIP) -> subprocess.CompletedProcess:
    return psql(
        f"""
begin;
set local role guildops_app;
select set_config('app.user_id', '{user}', true);
select guildops_v07.ingest_enqueue_upload('{guild}', '{actor or user}'::uuid, decode('{hex_bytes}', 'hex'));
commit;
"""
    )


class UploadQueueSqlTest(unittest.TestCase):
    def setUp(self):
        self.clean()

    def tearDown(self):
        self.clean()

    def clean(self):
        scalar(
            "delete from guildops_v07.ingest_issues where guild_id in (select id from guildops_v07.guilds where slug in ('g-zeus','g-lords'));"
            "delete from guildops_v07.ingest_jobs where guild_id in (select id from guildops_v07.guilds where slug in ('g-zeus','g-lords')) and rerun_of is not null;"
            "delete from guildops_v07.ingest_jobs where guild_id in (select id from guildops_v07.guilds where slug in ('g-zeus','g-lords'));"
            "delete from guildops_v07.ingest_files where guild_id in (select id from guildops_v07.guilds where slug in ('g-zeus','g-lords'));"
            "select 1;"
        )

    def counts(self, guild: str = "g-zeus") -> tuple[int, int]:
        files = int(scalar(f"select count(*) from guildops_v07.ingest_files where guild_id = guildops_v07.guild_uuid('{guild}');"))
        jobs = int(scalar(f"select count(*) from guildops_v07.ingest_jobs where guild_id = guildops_v07.guild_uuid('{guild}');"))
        return files, jobs

    def assertRefused(self, done: subprocess.CompletedProcess, code: str):
        self.assertNotEqual(done.returncode, 0, "the upload was accepted")
        self.assertIn(code, done.stderr)

    def test_operator_can_queue(self):
        done = enqueue(ZEUS_OPERATOR)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = scalar(
            "select j.status || '|' || j.game || '|' || (j.workbook_ref = 'ingest_files:' || f.id::text) || '|' || j.actor || '|' || f.size_bytes "
            "from guildops_v07.ingest_jobs j join guildops_v07.ingest_files f on f.guild_id = j.guild_id "
            "where j.guild_id = guildops_v07.guild_uuid('g-zeus');"
        )
        self.assertEqual(row, f"queued|zeus|true|{ZEUS_OPERATOR}|8")

    def test_approver_refused(self):
        # 063 (D100, min 2026-12-02 "승인자라는 건 제외합니다"): only the operator puts sheets in
        self.assertRefused(enqueue(ZEUS_APPROVER), "not_staff")
        self.assertEqual(self.counts(), (0, 0))

    def test_member_refused(self):
        self.assertRefused(enqueue(ZEUS_MEMBER), "not_staff")
        self.assertEqual(self.counts(), (0, 0))

    def test_other_guild_refused(self):
        self.assertRefused(enqueue(LORDS_OPERATOR, "g-zeus"), "not_staff")
        self.assertEqual(self.counts(), (0, 0))

    def test_actor_mismatch_refused(self):
        self.assertRefused(enqueue(ZEUS_MEMBER, actor=ZEUS_OPERATOR), "actor_mismatch")
        self.assertEqual(self.counts(), (0, 0))

    def test_demo_guild_refused(self):
        demo = scalar("select slug from guildops_v07.guilds where is_demo limit 1;")
        if not demo:
            self.skipTest("no demo guild in the seed")
        self.assertRefused(enqueue(ZEUS_OPERATOR, demo), "demo_guild")

    def test_oversize_and_non_zip_refused(self):
        self.assertRefused(enqueue(ZEUS_OPERATOR, hex_bytes=""), "file_empty")
        self.assertRefused(enqueue(ZEUS_OPERATOR, hex_bytes="0011223344"), "not_xlsx")
        big = psql(
            f"""
begin;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_OPERATOR}', true);
select guildops_v07.ingest_enqueue_upload('g-zeus', '{ZEUS_OPERATOR}'::uuid, decode('{ZIP}', 'hex') || decode(repeat('00', 10485760), 'hex'));
commit;
"""
        )
        self.assertRefused(big, "file_too_large")
        self.assertEqual(self.counts(), (0, 0))

    def test_second_upload_while_active_refused(self):
        self.assertEqual(enqueue(ZEUS_OPERATOR).returncode, 0)
        self.assertRefused(enqueue(ZEUS_OPERATOR), "job_active")
        self.assertEqual(self.counts(), (1, 1))

    def test_too_many_stored_files_refused(self):
        for _ in range(5):
            self.assertEqual(enqueue(ZEUS_OPERATOR).returncode, 0)
            scalar("update guildops_v07.ingest_jobs set status = 'failed' where guild_id = guildops_v07.guild_uuid('g-zeus'); select 1;")
        self.assertRefused(enqueue(ZEUS_OPERATOR), "too_many_files")
        self.assertEqual(self.counts(), (5, 5))

    def test_app_role_cannot_read_files(self):
        self.assertEqual(enqueue(ZEUS_OPERATOR).returncode, 0)
        done = psql(
            f"begin; set local role guildops_app; select set_config('app.user_id', '{ZEUS_OPERATOR}', true);"
            " select count(*) from guildops_v07.ingest_files; commit;"
        )
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("permission denied", done.stderr)


if __name__ == "__main__":
    unittest.main()
