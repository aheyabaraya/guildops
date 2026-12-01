"""2026-12-01 (SQL 053, D97): a sheet name the operator excluded (제외) stays excluded on the next upload.

Before, 048 skipped a sheet name that was a character or pending, but not one the operator had excluded, so the next
confirmed upload of the same sheet proposed it again. Now it is left out (counted as skipped_excluded), the operator
sees it under 제외한 이름 and can put it back (다시 후보로 -> pending). Only the operator's approval creates a
character (D93 unchanged); a member or approver can neither see the list nor restore.

Same throwaway LOCAL Postgres (001-053) and synthetic g-zeus book as test_binding_store:
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54373/guildops product/bin/ax-pipeline test
Bad cases that must fail: an excluded name proposed again by a later confirmed upload, a restore that does not make it
pending (or that creates a character), a member or approver restoring or reading the list, a name excluded by hand on
명단 기록 kept out of the sheet's proposals, and a character or pending name counted differently than before.
"""

from __future__ import annotations

import dataclasses
import unittest

from jobserver import test_binding_store as base
from jobserver.pgstore import DbError
from jobserver.worker import store_binding

q, as_user, RUN = base.q, base.as_user, base.RUN
ALPHA, BRAVO, CHARLIE, ECHO = base.ALPHA, base.BRAVO, base.CHARLIE, base.ECHO


def has_053() -> bool:
    return bool(q("select 1 from pg_proc where proname = 'restore_roster_candidate'"))


@unittest.skipUnless(has_053(), "needs SQL 053 on the local Postgres")
class ExcludedNamesTest(unittest.TestCase):
    setUp = base.BindingStoreTest.setUp
    tearDown = base.BindingStoreTest.tearDown
    queue = base.BindingStoreTest.queue
    run_job = base.BindingStoreTest.run_job
    candidates = base.BindingStoreTest.candidates
    characters = base.BindingStoreTest.characters

    def ids(self, status: str = "pending", source: str = "sheet") -> dict:
        rows = q("select id, name from guildops_v07.roster_candidates where guild_id = :'g'::uuid and status = :'st' and source = :'so'",
                 g=self.guild, st=status, so=source)
        return {r["name"]: r["id"] for r in rows}

    def exclude(self, name: str, source: str = "sheet") -> int:
        cand = self.ids(source=source)[name]
        as_user(self.op, "guildops_v07.decide_roster_candidate(:'s', :'u'::uuid, :'c'::bigint, false)", s=self.slug, c=str(cand))
        return cand

    def excluded(self, user: str | None = None) -> list:
        return as_user(user or self.op, "guildops_v07.excluded_sheet_names(:'s', :'u'::uuid)", s=self.slug)

    def restore(self, cand: int, user: str | None = None):
        return as_user(user or self.op, "guildops_v07.restore_roster_candidate(:'s', :'u'::uuid, :'c'::bigint)", s=self.slug, c=str(cand))

    def store_summary(self, job: str) -> dict:
        return q("select summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]["summary"]["binding_store"]

    def sheet_rows(self, name: str) -> list:
        return q("select status from guildops_v07.roster_candidates where guild_id = :'g'::uuid and name = :'n' and source = 'sheet' order by id",
                 g=self.guild, n=name)

    # -- the bug -----------------------------------------------------------------------------------------------------

    def test_an_excluded_name_is_not_proposed_by_the_next_upload(self):
        self.run_job()
        self.exclude(CHARLIE)
        # A second confirmed upload of the same sheet, on a fresh work folder as the hosted work server has (a local
        # folder that already ran this guild keeps the first run's calc rows; that store fails on its own, see
        # wiki/findings.md 2026-12-01).
        self.settings = dataclasses.replace(self.settings, work_dir=self.dir / "work-2")
        job2, _ = self.run_job()
        self.assertEqual(self.sheet_rows(CHARLIE), [{"status": "rejected"}])  # not a new pending candidate
        got = self.store_summary(job2)
        # alpha is a character, bravo (by hand) and echo (first upload) are pending: as before; charlie is excluded
        self.assertEqual((got["candidates"], got["skipped_member"], got["skipped_pending"], got["skipped_excluded"]), (0, 1, 2, 1))
        self.assertEqual(self.characters(), {ALPHA})
        audit = q("select detail from guildops_v07.audit_events where guild_id = :'g'::uuid and action = 'sheet_binding' and target = :'j'",
                  g=self.guild, j=job2)
        self.assertRegex(audit[0]["detail"], r" candidates 0 excluded 1$")

    def test_the_operator_sees_the_excluded_name_and_brings_it_back(self):
        job, result = self.run_job()
        cand = self.exclude(CHARLIE)
        listed = self.excluded()
        self.assertEqual([(r["candidate_id"], r["name"], r["sheet_tab"]) for r in listed], [(cand, CHARLIE, "길드원")])
        self.assertRegex(listed[0]["sheet_cell"], r"^A[2-9]$")
        self.assertEqual(self.restore(cand), cand)
        row = self.candidates()[CHARLIE]
        self.assertEqual((row["status"], row["source"], row["job_id"], row["character_id"]), ("pending", "sheet", job, None))
        self.assertEqual(self.characters(), {ALPHA})  # restoring never creates a character (D93)
        self.assertEqual(self.excluded(), [])
        audit = q("select actor_id, target, detail from guildops_v07.audit_events where guild_id = :'g'::uuid and action = 'candidate_restore'", g=self.guild)
        self.assertEqual(audit, [{"actor_id": self.op, "target": str(cand), "detail": "pending"}])
        again = store_binding(self.store, self.settings, {"id": job, "guild": self.slug}, result)
        self.assertEqual((again["candidates"], again["skipped_pending"], again["skipped_excluded"]), (0, 3, 0))
        # and the operator's approval still makes it a member
        char = as_user(self.op, "guildops_v07.decide_roster_candidate(:'s', :'u'::uuid, :'c'::bigint, true)", s=self.slug, c=str(cand))
        self.assertTrue(char)
        self.assertEqual(self.characters(), {ALPHA, CHARLIE})

    def test_excluded_again_after_a_restore_stays_out(self):
        job, result = self.run_job()
        cand = self.exclude(CHARLIE)
        self.restore(cand)
        self.exclude(CHARLIE)
        out = store_binding(self.store, self.settings, {"id": job, "guild": self.slug}, result)
        self.assertEqual(out["skipped_excluded"], 1)
        self.assertEqual(self.sheet_rows(CHARLIE), [{"status": "rejected"}])
        actions = [r["action"] for r in q("select action from guildops_v07.audit_events where guild_id = :'g'::uuid"
                                          " and action like 'candidate_%' order by id", g=self.guild)]
        self.assertEqual(actions, ["candidate_reject", "candidate_restore", "candidate_reject"])

    def test_an_excluded_name_leaves_the_power_columns_unmatched_list(self):
        """2026-12-01 walkthrough #6 (SQL 055): an excluded name stayed in 명단's "시트의 전투력 열에 있지만 명단에 없는
        이름". It leaves that list while excluded and comes back with 다시 후보로."""
        self.run_job()

        def unmatched(user=None):
            return {r["sheet_name"] for r in as_user(user or self.op, "guildops_v07.combat_power_roster(:'s', :'u'::uuid)", s=self.slug)["unmatched"]}

        before = unmatched()
        self.assertIn(CHARLIE, before)
        cand = self.exclude(CHARLIE)
        self.assertNotIn(CHARLIE, unmatched())
        self.assertNotIn(CHARLIE, unmatched(self.users["approver"]))
        self.assertEqual(unmatched(), before - {CHARLIE}, "the other names stay")
        self.restore(cand)
        self.assertIn(CHARLIE, unmatched())

    # -- who may ------------------------------------------------------------------------------------------------------

    def test_a_member_or_an_approver_cannot_restore_or_read_the_list(self):
        self.run_job()
        cand = self.exclude(CHARLIE)
        for role in ("member", "approver"):
            with self.assertRaises(DbError) as refused:
                self.restore(cand, self.users[role])
            self.assertIn("not_operator", refused.exception.message)
            with self.assertRaises(DbError) as hidden:
                self.excluded(self.users[role])
            self.assertIn("not_operator", hidden.exception.message)
        with self.assertRaises(DbError) as mismatch:  # the session user must be the actor
            RUN.rows("begin; set local role guildops_app; select set_config('app.user_id', :'m', true);"
                     " select guildops_v07.restore_roster_candidate(:'s', :'u'::uuid, :'c'::bigint); commit;",
                     m=self.users["member"], s=self.slug, u=self.op, c=str(cand))
        self.assertIn("actor_mismatch", mismatch.exception.message)
        self.assertEqual(self.sheet_rows(CHARLIE), [{"status": "rejected"}])
        self.assertEqual(q("select count(*) n from guildops_v07.audit_events where guild_id = :'g'::uuid and action = 'candidate_restore'",
                           g=self.guild)[0]["n"], 0)

    def test_only_an_excluded_sheet_name_can_be_restored(self):
        self.run_job()
        pending = self.ids()[ECHO]
        with self.assertRaises(DbError) as not_excluded:
            self.restore(pending)
        self.assertIn("candidate_not_excluded", not_excluded.exception.message)
        manual = self.exclude(BRAVO, source="manual")  # 명단 기록 빼기: not a sheet exclusion
        with self.assertRaises(DbError) as manual_refused:
            self.restore(manual)
        self.assertIn("candidate_not_excluded", manual_refused.exception.message)
        cand = self.exclude(CHARLIE)
        # the name became pending again by hand meanwhile: the list drops it and a restore is refused
        RUN.execute("insert into guildops_v07.roster_candidates (guild_id, name, source, proposed_by) values (:'g'::uuid, :'n', 'manual', :'u'::uuid);",
                    g=self.guild, n=CHARLIE, u=self.op)
        self.assertEqual(self.excluded(), [])
        with self.assertRaises(DbError) as pending_refused:
            self.restore(cand)
        self.assertIn("candidate_already_pending", pending_refused.exception.message)
        # ... or became a character: the same
        manual_charlie = self.ids(source="manual")[CHARLIE]
        as_user(self.op, "guildops_v07.decide_roster_candidate(:'s', :'u'::uuid, :'c'::bigint, true)", s=self.slug, c=str(manual_charlie))
        with self.assertRaises(DbError) as member_refused:
            self.restore(cand)
        self.assertIn("candidate_already_member", member_refused.exception.message)

    def test_a_name_left_out_by_hand_on_the_raid_log_is_still_proposed_by_the_sheet(self):
        job, result = self.run_job()
        self.exclude(BRAVO, source="manual")
        out = store_binding(self.store, self.settings, {"id": job, "guild": self.slug}, result)
        self.assertEqual((out["candidates"], out["skipped_excluded"]), (1, 0))
        self.assertEqual(self.sheet_rows(BRAVO), [{"status": "pending"}])


if __name__ == "__main__":
    unittest.main()
