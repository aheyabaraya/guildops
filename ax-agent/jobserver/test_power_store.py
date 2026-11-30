"""H1: an uploaded sheet's equipment-score column becomes each character's combat power (work server -> SQL 046).

Runs the real graph (model none) on the synthetic g-zeus book (examples/ax-agent/workbooks/zeus_power.py) through the
Postgres job store against a throwaway LOCAL Postgres with 001-046 (product/db/v07/README.md):
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54373/guildops product/bin/ax-pipeline test
Bad cases that must fail: the column not stored after a confirmed job, a blank cell stored as 0, a power stored for a
job that is not confirmed, and a store refusal that changes the job's outcome. Synthetic data only; rows are removed.
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent), str(ROOT / "examples" / "ax-agent" / "workbooks")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

DSN = os.environ.get("GUILDOPS_V07_LOCAL_DSN", "")
if not DSN or shutil.which("psql") is None:
    raise unittest.SkipTest("needs GUILDOPS_V07_LOCAL_DSN (local Postgres with 001-046) and psql")
try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

import zeus_power  # noqa: E402

from jobserver import joblog  # noqa: E402
from jobserver.pgstore import PostgresJobStore, PsqlRunner  # noqa: E402
from jobserver.worker import Settings, process_next, store_power  # noqa: E402

RUN = PsqlRunner(DSN, local_only=True)
GUILD = "bbbbbbbb-0001-4000-8000-000000000001"  # g-zeus (003 seed)
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
ALPHA = "dddddddd-0001-4000-8000-000000000001"
BRAVO = "dddddddd-0001-4000-8000-000000000002"
CHARLIE = "dddddddd-0001-4000-8000-000000000003"


def q(sql: str, **params):
    return RUN.rows(f"select coalesce(jsonb_agg(t), '[]') from ({sql}) t", **params)  # jsonb: one line however many rows


def has_046() -> bool:
    return bool(q("select 1 from pg_proc where proname = 'ingest_job_store_power'"))


@unittest.skipUnless(DSN and has_046(), "needs SQL 046 on the local Postgres")
class PowerStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.jobs: list[str] = []
        self.store = PostgresJobStore(RUN, "test-worker")
        self.settings = Settings(token="t", work_dir=self.dir / "work", model_cache_dir=self.dir / "c", review_store=self.dir / "r", model="none")
        if q("select 1 from guildops_v07.ingest_jobs where guild_id = :'g'::uuid and status in ('queued', 'running')", g=GUILD):
            self.skipTest("g-zeus has an active job on this database")

    def tearDown(self):
        for job in self.jobs:
            RUN.execute(
                "delete from guildops_v07.combat_power_snapshots where job_id = :'j'::uuid;"
                " delete from guildops_v07.combat_power_sheet_gaps where job_id = :'j'::uuid;"
                " delete from guildops_v07.audit_events where action = 'sheet_power' and target = :'j';"
                " delete from guildops_v07.ingest_issues where job_id = :'j'::uuid;"
                " delete from guildops_v07.ingest_files where id = (select nullif(substring(workbook_ref from 14), '')::uuid"
                "   from guildops_v07.ingest_jobs where id = :'j'::uuid);"
                " delete from guildops_v07.ingest_jobs where id = :'j'::uuid;",
                j=job,
            )
        self.tmp.cleanup()

    def queue(self, **book) -> str:
        data = zeus_power.write(self.dir / f"zeus-{len(self.jobs)}.xlsx", **book).read_bytes()
        RUN.execute(
            "insert into guildops_v07.ingest_files (guild_id, sha256, size_bytes, bytes, uploaded_by)"
            " values (:'g'::uuid, :'sha', :'n'::int, decode(:'b', 'base64'), :'a');",
            g=GUILD, sha=hashlib.sha256(data).hexdigest(), n=str(len(data)), b=base64.b64encode(data).decode(), a=OPERATOR,
        )
        file_id = q("select id from guildops_v07.ingest_files where guild_id = :'g'::uuid order by uploaded_at desc limit 1", g=GUILD)[0]["id"]
        RUN.execute(
            "insert into guildops_v07.ingest_jobs (guild_id, game, workbook_ref, actor, status) values (:'g'::uuid, 'zeus', :'ref', :'a', 'queued');",
            g=GUILD, ref=f"ingest_files:{file_id}", a=OPERATOR,
        )
        job = q("select id from guildops_v07.ingest_jobs where workbook_ref = :'ref'", ref=f"ingest_files:{file_id}")[0]["id"]
        self.jobs.append(job)
        return job

    def snapshots(self, job: str) -> dict:
        rows = q("select character_id, value, source, sheet_tab, sheet_cell, sheet_column, confirmed_by from guildops_v07.combat_power_snapshots"
                 " where job_id = :'j'::uuid", j=job)
        return {r["character_id"]: r for r in rows}

    def test_an_uploaded_sheet_stores_each_character_power_after_the_job_is_confirmed(self):
        job = self.queue()
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed", result.get("issue_summary"))
        self.assertEqual((result["power"]["status"], result["power"]["column"]), ("found", "C"))
        row = q("select status, summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]
        self.assertEqual(row["status"], "confirmed")
        self.assertEqual(row["summary"]["power"], result["power"])  # counts only on the job row
        got = self.snapshots(job)
        self.assertEqual({cid: r["value"] for cid, r in got.items()}, {ALPHA: 1000, BRAVO: 3000, CHARLIE: 6000})
        alpha = got[ALPHA]
        self.assertEqual((alpha["source"], alpha["sheet_tab"], alpha["sheet_cell"], alpha["sheet_column"], alpha["confirmed_by"]),
                         ("sheet", "길드원", "C2", "장비 점수", OPERATOR))
        gaps = q("select sheet_name, reason from guildops_v07.combat_power_sheet_gaps where job_id = :'j'::uuid", j=job)
        self.assertEqual(gaps, [{"sheet_name": "synthetic-zeus-echo", "reason": "unknown_character"}])  # not in the local seed

    def test_a_blank_cell_is_never_stored_as_zero(self):
        job = self.queue(blank=("synthetic-zeus-bravo",))
        process_next(self.store, self.settings)
        got = self.snapshots(job)
        self.assertNotIn(BRAVO, got)
        self.assertNotIn(0, [r["value"] for r in got.values()])
        gaps = q("select character_id, reason, sheet_cell from guildops_v07.combat_power_sheet_gaps where job_id = :'j'::uuid and character_id is not null", j=job)
        self.assertEqual(gaps, [{"character_id": BRAVO, "reason": "blank", "sheet_cell": "C3"}])

    def test_a_refused_store_leaves_the_job_confirmed_and_says_so_in_the_log(self):
        job = self.queue()
        result = process_next(self.store, self.settings)
        stream = io.StringIO()
        joblog.set_stream(stream)
        try:
            again = store_power(self.store, self.settings, {"id": job, "guild": "g-zeus"}, result)  # the same job twice
        finally:
            joblog.set_stream(None)
        self.assertIsNone(again)
        self.assertIn('"where": "power"', stream.getvalue())
        self.assertIn("already_stored", stream.getvalue())
        self.assertEqual(q("select status from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]["status"], "confirmed")
        self.assertEqual(len(self.snapshots(job)), 3)

    def test_nothing_is_stored_unless_the_run_is_confirmed(self):
        job = self.queue()
        result = process_next(self.store, self.settings)
        RUN.execute("delete from guildops_v07.combat_power_snapshots where job_id = :'j'::uuid;"
                    " delete from guildops_v07.combat_power_sheet_gaps where job_id = :'j'::uuid;"
                    " update guildops_v07.ingest_jobs set status = 'needs_review' where id = :'j'::uuid;", j=job)
        with redirect_stderr(io.StringIO()):
            self.assertIsNone(store_power(self.store, self.settings, {"id": job, "guild": "g-zeus"}, {**result, "status": "needs_review"}))
            # even when the worker is wrong about the status, the database refuses a job that is not confirmed
            self.assertIsNone(store_power(self.store, self.settings, {"id": job, "guild": "g-zeus"}, result))
        self.assertEqual(self.snapshots(job), {})


if __name__ == "__main__":
    unittest.main()
