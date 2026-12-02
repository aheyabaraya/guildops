"""2026-12-01: a confirmed web upload fills a FRESH guild's screens and roster candidates (work server -> SQL 048).

A real-sheet walkthrough on two fresh guilds showed every screen empty after confirm: nothing loaded the confirmed
binding into the database, and the guild had no character. Now the worker stores the run's binding right after the
job row says confirmed (`ingest_job_store_binding`), the sheet's member names become roster candidates (source
'sheet'), and only the operator's approval creates a character, with the sheet's combat power attached (D93).

Runs the real graph (model none) on the synthetic g-zeus book (examples/ax-agent/workbooks/zeus_power.py) through the
Postgres job store against a throwaway LOCAL Postgres with 001-048 (product/db/v07/README.md):
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54373/guildops product/bin/ax-pipeline test
Bad cases that must fail: a confirmed job leaving the screens empty, a job that is not confirmed (or unknown, or a
different binding) being stored, a sheet name becoming a character without approval, an existing character or a
pending name proposed again, a member or approver approving in bulk, a blank power cell stored as 0, and a store
failure changing the job's outcome. Synthetic data only; the throwaway guild and its rows are removed.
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
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent), str(ROOT / "examples" / "ax-agent" / "workbooks")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

DSN = os.environ.get("GUILDOPS_V07_LOCAL_DSN", "")
if not DSN or shutil.which("psql") is None:
    raise unittest.SkipTest("needs GUILDOPS_V07_LOCAL_DSN (local Postgres with 001-048) and psql")
try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

import power_shapes  # noqa: E402
import zeus_power  # noqa: E402

from jobserver import joblog  # noqa: E402
from jobserver.pg_cleanup import remove_job_rows  # noqa: E402
from jobserver.pgstore import DbError, PostgresJobStore, PsqlRunner  # noqa: E402
from jobserver import worker as worker_mod  # noqa: E402
from jobserver.worker import Settings, binding_payload, process_next, store_binding  # noqa: E402

RUN = PsqlRunner(DSN, local_only=True)
ZEUS_GAME = "aaaaaaaa-0001-4000-8000-000000000001"
ALPHA, BRAVO, CHARLIE, ECHO = (m[0] for m in zeus_power.MEMBERS)


def q(sql: str, **params):
    return RUN.rows(f"select coalesce(jsonb_agg(t), '[]') from ({sql}) t", **params)


def has_048() -> bool:
    return bool(q("select 1 from pg_proc where proname = 'ingest_job_store_binding'"))


def as_user(user: str, select: str, **params):
    """One call as the face makes it: role guildops_app, app.user_id = the session user. Returns the value."""
    rows = RUN.rows(
        "begin; set local role guildops_app; select set_config('app.user_id', :'u', true);"
        f" select coalesce(jsonb_agg(t.v), '[]') from (select {select} as v) t; commit;",
        u=user, **params,
    )
    return rows[0] if rows else None


@unittest.skipUnless(DSN and has_048(), "needs SQL 048 on the local Postgres")
class BindingStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.jobs: list[str] = []
        self.slug = f"g-fresh-{uuid.uuid4().hex[:8]}"
        RUN.execute("insert into guildops_v07.guilds (game_id, name, is_demo, slug) values (:'game'::uuid, :'s', false, :'s');",
                    game=ZEUS_GAME, s=self.slug)
        self.guild = q("select id from guildops_v07.guilds where slug = :'s'", s=self.slug)[0]["id"]
        self.users = {}
        for role in ("operator", "approver", "member"):
            uid = str(uuid.uuid4())
            RUN.execute("insert into guildops_v07.users (id, display_name) values (:'u'::uuid, :'n');"
                        " insert into guildops_v07.memberships (user_id, guild_id, role) values (:'u'::uuid, :'g'::uuid, :'r');",
                        u=uid, n=f"synthetic-{role}", g=self.guild, r=role)
            self.users[role] = uid
        self.op = self.users["operator"]
        # The guild already has one character (alpha) and one pending candidate (bravo, typed in by hand).
        RUN.execute("insert into guildops_v07.characters (game_id, guild_id, name) values (:'game'::uuid, :'g'::uuid, :'n');",
                    game=ZEUS_GAME, g=self.guild, n=ALPHA)
        RUN.execute("insert into guildops_v07.roster_candidates (guild_id, name, source, proposed_by) values (:'g'::uuid, :'n', 'manual', :'u'::uuid);",
                    g=self.guild, n=BRAVO, u=self.op)
        self.store = PostgresJobStore(RUN, "test-worker")
        self.settings = Settings(token="t", work_dir=self.dir / "work", model_cache_dir=self.dir / "c", review_store=self.dir / "r", model="none")

    def tearDown(self):
        for job in self.jobs:
            remove_job_rows(RUN, job)
        RUN.execute(
            "delete from guildops_v07.combat_power_snapshots where guild_id = :'g'::uuid;"
            " delete from guildops_v07.combat_power_sheet_gaps where guild_id = :'g'::uuid;"
            " delete from guildops_v07.roster_candidates where guild_id = :'g'::uuid;"
            " delete from guildops_v07.characters where guild_id = :'g'::uuid;"
            " delete from guildops_v07.service_bindings where guild_id = :'g'::uuid;"
            " delete from guildops_v07.calc_results where guild_id = :'g'::uuid;"
            " delete from guildops_v07.calc_inputs where guild_id = :'g'::uuid;"
            " delete from guildops_v07.calc_definitions where guild_id = :'g'::uuid;"
            " delete from guildops_v07.audit_events where guild_id = :'g'::uuid;"
            " delete from guildops_v07.ingest_issues where guild_id = :'g'::uuid;"
            " delete from guildops_v07.ingest_jobs where guild_id = :'g'::uuid;"
            " delete from guildops_v07.ingest_files where guild_id = :'g'::uuid;"
            " delete from guildops_v07.memberships where guild_id = :'g'::uuid;"
            " delete from guildops_v07.users where id = any (string_to_array(:'us', ',')::uuid[]);"
            " delete from guildops_v07.rm_guild_version where guild_id = :'g'::uuid;"
            " delete from guildops_v07.rm_guild_day where guild_id = :'g'::uuid;"
            " delete from guildops_v07.guilds where id = :'g'::uuid;",
            g=self.guild, us=",".join(self.users.values()),
        )
        self.tmp.cleanup()

    def queue(self, data: bytes | None = None, **book) -> str:
        data = data or zeus_power.write(self.dir / f"zeus-{len(self.jobs)}.xlsx", **book).read_bytes()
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

    def run_job(self, **book) -> tuple[str, dict]:
        job = self.queue(**book)
        with redirect_stderr(io.StringIO()):
            result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed", result.get("issue_summary"))
        return job, result

    def candidates(self) -> dict:
        rows = q("select name, source, status, proposed_by, job_id, sheet_tab, sheet_cell, character_id from guildops_v07.roster_candidates"
                 " where guild_id = :'g'::uuid", g=self.guild)
        return {r["name"]: r for r in rows}

    def characters(self) -> set:
        return {r["name"] for r in q("select name from guildops_v07.characters where guild_id = :'g'::uuid", g=self.guild)}

    def screens(self, user: str) -> dict:
        return as_user(user, "guildops_v07.binding_screen_read(:'s', :'u'::uuid)", s=self.slug)

    # -- the store ------------------------------------------------------------------------------------------------

    def test_a_confirmed_upload_fills_the_fresh_guilds_screens(self):
        self.assertEqual(self.screens(self.op)["blocks"], [])  # the bug: nothing behind the screens
        job, result = self.run_job()
        payload = binding_payload(self.settings, {"id": job, "guild": self.slug}, result)
        bound = self.screens(self.op)
        self.assertTrue(bound["blocks"], "a confirmed job must give the operator sheet blocks")
        self.assertEqual(bound["binding"]["items"], payload["item_count"])
        self.assertIn("bank/split", {b["screen"] for b in bound["blocks"]})  # the distribution result
        # D96 (051): a member with no character of their own gets no sheet table, only the note's scope
        member = self.screens(self.users["member"])
        self.assertEqual(member["blocks"], [])
        self.assertEqual(member["member_scope"]["character"], False)
        counts = q("select (select count(*) from guildops_v07.calc_results where guild_id = :'g'::uuid) r,"
                   " (select count(*) from guildops_v07.calc_inputs where guild_id = :'g'::uuid) i,"
                   " (select count(*) from guildops_v07.service_binding_items where guild_id = :'g'::uuid) it", g=self.guild)[0]
        self.assertEqual((counts["r"], counts["i"], counts["it"]), (len(payload["results"]), len(payload["inputs"]), len(payload["items"])))
        summary = q("select summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]["summary"]
        self.assertEqual(summary["binding_store"]["status"], "stored")
        self.assertEqual(summary["roster"]["source"], "power_column")  # no roster slot in this book: the power column's names
        self.assertEqual(q("select status from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]["status"], "confirmed")

    def test_a_member_who_owns_a_character_gets_their_own_rows(self):
        """Hosted walkthrough 2026-12-01: the store kept no text cells (calc_inputs/calc_results hold the formulas'
        numbers), so 051 found no name column and kept every table from every member. 056 stores the text of the shown
        rows (binding_labels): the member gets their own rows, also of a result column whose names sit beside it."""
        job, _result = self.run_job()
        summary = q("select summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]["summary"]["binding_store"]
        self.assertGreater(summary["labels"], 0)
        self.assertEqual(summary["skipped_label"], 0)
        RUN.execute("update guildops_v07.characters set owner_user_id = :'u'::uuid where guild_id = :'g'::uuid and name = :'n';",
                    u=self.users["member"], g=self.guild, n=ALPHA)
        member = self.screens(self.users["member"])
        self.assertTrue(member["blocks"], member.get("member_scope"))
        self.assertTrue(all(b["decision"] == "keep" or b["part"] == "result" for b in member["blocks"]))  # results only
        shown = json.dumps(member["blocks"], ensure_ascii=False)
        self.assertIn(ALPHA, shown)
        for other in (BRAVO, CHARLIE, ECHO):
            self.assertNotIn(other, shown)
        # the distribution result columns (분배 B2:B5, C2:C5) hold numbers only: one row each, alpha's (row 2); the
        # 근거 (058) is alpha's own cell of each, never the item's whole range
        results = {b["cells"]: b["rows"] for b in member["blocks"] if b["part"] == "result"}
        self.assertEqual(set(results), {"B2", "C2"})
        self.assertTrue(all(b.get("own") is True for b in member["blocks"]))
        staff = {b["id"]: b for b in self.screens(self.op)["blocks"]}
        self.assertEqual({b["cells"] for b in staff.values() if b["part"] == "result"}, {"B2:B5", "C2:C5"})
        self.assertFalse(any("own" in b for b in staff.values()))
        for block in member["blocks"]:
            if block["part"] == "result":
                self.assertEqual(block["rows"], [staff[block["id"]]["rows"][0]])  # alpha is the first member row
        # staff tables now carry the names (056 labels); staff still see every row
        self.assertIn(CHARLIE, json.dumps(list(staff.values()), ensure_ascii=False))

    def test_a_member_without_a_character_still_gets_only_the_note(self):
        self.run_job()
        member = self.screens(self.users["member"])
        self.assertEqual(member["blocks"], [])
        self.assertEqual(member["member_scope"]["character"], False)

    # -- 056: a Zeus-shaped week sheet (power_shapes.zeus_weekly), stored as the worker stores it -----------------------

    def store_week(self, members, definition_hash: str = "") -> tuple[str, dict]:
        """The weekly distribution tab of power_shapes, bound as a settlement table (A10:J18, keep) with its share column
        (G11:G18, combine result) and a participation input (I11:I18, combine input), stored through
        ingest_job_store_binding with the labels sheet_labels.collect reads from the book."""
        tab = power_shapes.WEEKLY_TAB
        items = [
            {"id": "keep-week", "type": "input_range", "decision": "keep", "tab": tab, "cells": "A10:J18", "slot": "bank.settlements"},
            {"id": "fam-share", "type": "family", "decision": "combine", "tab": tab, "cells": "G11:G18", "feature": "distribution", "part": "result"},
            {"id": "in-part", "type": "input_range", "decision": "combine", "tab": tab, "cells": "I11:I18", "feature": "distribution", "part": "input"},
        ]
        definition_hash = definition_hash or hashlib.sha256(json.dumps(members, ensure_ascii=False).encode()).hexdigest()
        return self.store_sheet(power_shapes.zeus_weekly(members), items, definition_hash)

    def store_sheet(self, book: list[dict], items: list[dict], definition_hash: str) -> tuple[str, dict]:
        """A synthetic book bound by `items` (each may carry its own `screen`, default bank/split), stored through
        ingest_job_store_binding as the worker stores it: numbers as results (formulas) or inputs, text as labels."""
        from pipeline import sheet_labels
        from product.service import binding_load
        from product.service.formula.workbook import load_prepared
        from product.service.test_sheet_inventory import write_xlsx

        path = self.dir / f"book-{definition_hash[:8]}.xlsx"
        write_xlsx(path, book)
        _raw, prepared = load_prepared(path)
        binding = {"definition_hash": definition_hash, "items": items}
        bound_tabs = {i["tab"] for i in items}
        results, inputs = [], []
        for tab in prepared:
            if tab["name"] not in bound_tabs:
                continue
            for cell in tab["cells"].values():
                if cell.get("cache_kind") != "number":
                    continue
                row = [tab["name"], int(cell["row"]), int(cell["col"]), "number", float(cell["cache"]), None]
                (results if cell.get("has_formula") else inputs).append(row + ["match"] if cell.get("has_formula") else row)
        stored = {(t, r, c) for t, r, c, *_ in results + inputs}

        def geometry(item: dict) -> tuple:
            return (None,) * 4 if item.get("type") == "tab" else binding_load.bv.parse_range(item["cells"])

        payload = {
            "binding_hash": definition_hash, "definition_hash": definition_hash, "item_count": len(items), "unplaced": 0,
            "results": results, "inputs": inputs,
            "items": [{**i, "r1": r1, "c1": c1, "r2": r2, "c2": c2, "screen": i.get("screen", "bank/split"),
                       "slot": i.get("slot"), "feature": i.get("feature"), "part": i.get("part")}
                      for i in items for r1, c1, r2, c2 in [geometry(i)]],
            "labels": binding_load.label_rows(sheet_labels.collect(binding, prepared), definition_hash, stored),
            "roster": None,
        }
        job = self.queue()
        RUN.execute("update guildops_v07.ingest_jobs set status = 'confirmed', confirmed_hash = :'h' where id = :'j'::uuid;",
                    h=definition_hash, j=job)
        return job, self.store.store_binding(job, payload)

    def own(self, user: str, name: str) -> None:
        RUN.execute("update guildops_v07.characters set owner_user_id = :'u'::uuid where guild_id = :'g'::uuid and name = :'n';",
                    u=user, g=self.guild, n=name)

    def test_a_week_sheet_member_gets_exactly_their_row_and_never_another(self):
        members = power_shapes.ZEUS_MEMBERS
        names = [m[0] for m in members]
        echo, alpha = "synthetic-week-echo", "synthetic-week-alpha"
        for name in names:
            RUN.execute("insert into guildops_v07.characters (game_id, guild_id, name) values (:'game'::uuid, :'g'::uuid, :'n');",
                        game=ZEUS_GAME, g=self.guild, n=name)
        other = str(uuid.uuid4())
        RUN.execute("insert into guildops_v07.users (id, display_name) values (:'u'::uuid, 'synthetic-member-2');"
                    " insert into guildops_v07.memberships (user_id, guild_id, role) values (:'u'::uuid, :'g'::uuid, 'member');",
                    u=other, g=self.guild)
        self.users["member2"] = other
        _job, out = self.store_week(members)
        self.assertGreater(out["labels"], 0)
        self.own(self.users["member"], echo)
        self.own(other, alpha)
        staff = {b["id"]: b for b in self.screens(self.op)["blocks"]}
        week_rows = staff["keep-week"]["rows"]
        echo_row = next(r for r in week_rows if r[0] == echo)  # 056: the staff table shows the names
        mine = {b["id"]: b for b in self.screens(self.users["member"])["blocks"]}
        self.assertEqual(set(mine), {"keep-week", "fam-share"})  # the participation input stays staff only
        self.assertEqual(mine["keep-week"]["rows"], [echo_row])
        self.assertEqual(mine["keep-week"]["header"], staff["keep-week"]["header"])
        echo_sheet_row = power_shapes.ZEUS_FIRST + names.index(echo)
        self.assertEqual(mine["keep-week"]["cells"], f"A{echo_sheet_row}:J{echo_sheet_row}")  # 058: own 근거
        self.assertEqual(staff["keep-week"]["cells"], "A10:J18")
        share_row = names.index(echo)
        self.assertEqual(mine["fam-share"]["rows"], [staff["fam-share"]["rows"][share_row]])  # beside its name (056)
        shown = json.dumps(list(mine.values()), ensure_ascii=False)
        for name in names:
            if name != echo:
                self.assertNotIn(name, shown)
        theirs = {b["id"]: b for b in self.screens(other)["blocks"]}
        self.assertEqual([r[0] for r in theirs["keep-week"]["rows"]], [alpha])
        self.assertNotIn(echo, json.dumps(list(theirs.values()), ensure_ascii=False))

    # -- 058: side-by-side groups (power_shapes.hit2_parties) and the 근거 -------------------------------------------------

    def add_characters(self, names) -> None:
        for name in names:
            RUN.execute("insert into guildops_v07.characters (game_id, guild_id, name) values (:'game'::uuid, :'g'::uuid, :'n');",
                        game=ZEUS_GAME, g=self.guild, n=name)

    def store_parties(self, book=None) -> tuple[str, dict]:
        """The party tab as the hosted preview bound it (2026-12-01): the whole tab on 명단, its party range on 명단 too,
        party 2's 스펙 column as a result, and the boss log on 참여 기록."""
        party, records = power_shapes.PARTY_TAB, power_shapes.RECORDS_TAB
        items = [
            {"id": "tab-party", "type": "tab", "decision": "keep", "tab": party, "cells": "", "slot": "guild.roster", "screen": "guild/roster"},
            {"id": "keep-party", "type": "input_range", "decision": "keep", "tab": party, "cells": "C6:N13", "slot": "guild.roster", "screen": "guild/roster"},
            {"id": "spec-2", "type": "family", "decision": "combine", "tab": party, "cells": "G6:G13", "feature": "distribution", "part": "result"},
            {"id": "keep-records", "type": "input_range", "decision": "keep", "tab": records, "cells": "A1:D25", "slot": "guild.participation", "screen": "guild/raids"},
        ]
        book = book or power_shapes.hit2_parties(filled=True)
        return self.store_sheet(book, items, hashlib.sha256(json.dumps(book, ensure_ascii=False).encode()).hexdigest())

    def test_a_side_by_side_party_member_gets_only_their_group_cells(self):
        """Hosted preview 2026-12-01: one sheet row holds four parties' members; the member's row also showed the other
        three. Party 1 are characters (모두 추가), parties 2-4 are not yet: a known-name test alone cannot see them."""
        parties = power_shapes.party_members()
        everyone = [name for members in parties for name, _spec in members]
        self.add_characters(name for name, _spec in parties[0])
        _job, out = self.store_parties()
        self.assertGreater(out["labels"], 0)
        me, my_spec = parties[0][5]  # synthetic-party1-f, sheet row 11
        self.own(self.users["member"], me)
        member = self.screens(self.users["member"])
        mine = {b["id"]: b for b in member["blocks"]}
        self.assertEqual(set(mine), {"tab-party", "keep-party", "keep-records"})
        for block_id in ("tab-party", "keep-party"):
            self.assertEqual(mine[block_id]["header"], [power_shapes.PARTY_NAME_HEADER, power_shapes.HIT2_HEADER])
            self.assertEqual(mine[block_id]["rows"], [[me, my_spec]])
        self.assertEqual([r[2] for r in mine["keep-records"]["rows"]], [me] * 4)  # the boss log: own rows (single name column)
        # party 2's 스펙 column is another group's cells: kept from party 1's member, counted
        self.assertIn("bank/split", member["member_scope"]["hidden_screens"])
        shown = json.dumps(member["blocks"], ensure_ascii=False)
        for name in everyone:
            if name != me:
                self.assertNotIn(name, shown)
        row11 = {spec for members in parties[1:] for name, spec in members if name.endswith("-f")}
        for value in row11:  # the other parties' 스펙 on the same sheet row
            self.assertNotIn(value, [cell for b in member["blocks"] for row in b["rows"] for cell in row])
        # staff unchanged: every party, every row
        staff = {b["id"]: b for b in self.screens(self.op)["blocks"]}
        staff_text = json.dumps(list(staff.values()), ensure_ascii=False)
        for name in everyone:
            self.assertIn(name, staff_text)
        self.assertEqual(len(staff["keep-party"]["rows"]), 8)
        self.assertEqual(staff["spec-2"]["cells"], "G6:G13")

    def test_a_member_of_another_party_gets_their_own_party_cells_when_everyone_is_known(self):
        parties = power_shapes.party_members()
        self.add_characters(name for members in parties for name, _spec in members)
        self.store_parties()
        me, my_spec = parties[1][2]  # synthetic-party2-c, row 8, columns F/G
        self.own(self.users["member"], me)
        mine = {b["id"]: b for b in self.screens(self.users["member"])["blocks"]}
        self.assertEqual(mine["keep-party"]["rows"], [[me, my_spec]])
        self.assertEqual(mine["keep-party"]["cells"], "F8:G8")
        self.assertEqual(mine["spec-2"]["rows"], [[my_spec]])  # their own party's 스펙 result: only their cell
        self.assertEqual(mine["spec-2"]["cells"], "G8")
        self.assertNotIn("keep-records", mine)  # party 2 is not in the boss log

    def test_the_evidence_of_a_member_names_no_one_else(self):
        parties = power_shapes.party_members()
        everyone = [name for members in parties for name, _spec in members]
        self.add_characters(name for name, _spec in parties[0])
        self.store_parties()
        me = parties[0][5][0]
        self.own(self.users["member"], me)
        blocks = {b["id"]: b for b in self.screens(self.users["member"])["blocks"]}
        self.assertEqual({k: b["cells"] for k, b in blocks.items()},
                         {"tab-party": "C11:D11", "keep-party": "C11:D11", "keep-records": "A7:D7, A13:D13, A19:D19, A25:D25"})
        self.assertTrue(all(b["own"] is True for b in blocks.values()))
        evidence = " ".join(b["cells"] for b in blocks.values())
        for name in everyone:
            self.assertNotIn(name, evidence)
        self.assertRegex(evidence, r"^[A-Z0-9:, ]+$")  # cell references only, never stored text

    def test_a_table_whose_groups_cannot_be_told_apart_is_kept_from_members(self):
        parties = power_shapes.party_members()
        self.add_characters(name for members in parties for name, _spec in members)
        # party 1's name header differs from the other three: the header repeats, the name groups cannot be paired
        book = power_shapes.hit2_parties(filled=True)
        party = next(t for t in book if t["name"] == power_shapes.PARTY_TAB)
        party["cells"] = [{**c, "v": "이름"} if c["r"] == f"C{power_shapes.PARTY_HEADER_ROW}" else c for c in party["cells"]]
        # a seller and a buyer on one row, no repeated label: two name columns, no groups
        trades = [{"r": "A1", "t": "str", "v": "판매자"}, {"r": "B1", "t": "str", "v": "구매자"}, {"r": "C1", "t": "str", "v": "금액"},
                  {"r": "A2", "t": "str", "v": parties[0][5][0]}, {"r": "B2", "t": "str", "v": parties[1][0][0]}, {"r": "C2", "v": "500"}]
        book.append({"name": "합성 거래", "cells": trades})
        items = [
            {"id": "keep-party", "type": "input_range", "decision": "keep", "tab": power_shapes.PARTY_TAB, "cells": "C6:N13", "slot": "guild.roster", "screen": "guild/roster"},
            {"id": "keep-trades", "type": "input_range", "decision": "keep", "tab": "합성 거래", "cells": "A1:C2", "slot": "bank.guild_balance", "screen": "bank/ledger"},
        ]
        self.store_sheet(book, items, "a" * 64)
        self.own(self.users["member"], parties[0][5][0])
        member = self.screens(self.users["member"])
        self.assertEqual(member["blocks"], [])
        self.assertEqual(sorted(member["member_scope"]["hidden_screens"]), ["bank/ledger", "guild/roster"])
        self.assertNotIn(parties[1][0][0], json.dumps(member, ensure_ascii=False))
        staff = {b["id"] for b in self.screens(self.op)["blocks"]}
        self.assertEqual(staff, {"keep-party", "keep-trades"})  # staff unchanged

    def test_names_match_after_trimming_and_never_by_similarity(self):
        members = tuple((f"  {n}  " if n == "synthetic-week-echo" else n, p, c) for n, p, c in power_shapes.ZEUS_MEMBERS)
        for name in ("synthetic-week-alpha", "synthetic-week-echo", "synthetic-week-ech"):
            RUN.execute("insert into guildops_v07.characters (game_id, guild_id, name) values (:'game'::uuid, :'g'::uuid, :'n');",
                        game=ZEUS_GAME, g=self.guild, n=name)
        self.store_week(members)
        self.own(self.users["member"], "synthetic-week-echo")
        mine = {b["id"]: b for b in self.screens(self.users["member"])["blocks"]}
        self.assertEqual([r[0].strip() for r in mine["keep-week"]["rows"]], ["synthetic-week-echo"])  # the padded cell
        RUN.execute("update guildops_v07.characters set owner_user_id = null where guild_id = :'g'::uuid;", g=self.guild)
        self.own(self.users["member"], "synthetic-week-ech")  # a prefix of a sheet name is not that name
        near = self.screens(self.users["member"])
        self.assertEqual(near["blocks"], [])
        self.assertIn("bank/split", near["member_scope"]["hidden_screens"])

    def test_a_second_upload_replaces_the_names_of_the_same_rows(self):
        """Another upload of the same structure with other members on the same rows: the old names never stay (else a
        member could see the numbers of whoever now sits on their old row)."""
        names = [m[0] for m in power_shapes.ZEUS_MEMBERS]
        for name in names + ["synthetic-week-golf"]:
            RUN.execute("insert into guildops_v07.characters (game_id, guild_id, name) values (:'game'::uuid, :'g'::uuid, :'n');",
                        game=ZEUS_GAME, g=self.guild, n=name)
        first, _ = self.store_week(power_shapes.ZEUS_MEMBERS)
        swapped = tuple(("synthetic-week-golf" if n == "synthetic-week-echo" else n, p, c) for n, p, c in power_shapes.ZEUS_MEMBERS)
        RUN.execute("update guildops_v07.ingest_jobs set status = 'failed' where id = :'j'::uuid;", j=first)
        # the same definition on purpose (same formulas, other names): the store replaces the rows of that definition
        original = hashlib.sha256(json.dumps(power_shapes.ZEUS_MEMBERS, ensure_ascii=False).encode()).hexdigest()
        _job, out = self.store_week(swapped, definition_hash=original)
        self.assertGreater(out["labels"], 0)
        self.assertEqual(q("select count(*) n from guildops_v07.calc_definitions where guild_id = :'g'::uuid and definition_hash = :'h'",
                           g=self.guild, h=original)[0]["n"], 1)
        self.own(self.users["member"], "synthetic-week-echo")
        mine = self.screens(self.users["member"])
        self.assertEqual(mine["blocks"], [])  # echo is no longer in the sheet: nothing, not golf's row
        self.assertNotIn("synthetic-week-golf", json.dumps(mine, ensure_ascii=False))

    def test_a_malformed_label_is_skipped_and_counted(self):
        job, result = self.run_job()
        payload = binding_payload(self.settings, {"id": job, "guild": self.slug}, result)
        good = len(payload["labels"])
        payload["labels"] = payload["labels"] + [["T", 0, 1, "x"], ["T", 1, 1, ""], ["T", 1, 1, "x" * 201], "bad"]
        out = self.store.store_binding(job, payload)
        self.assertEqual((out["labels"], out["skipped_label"]), (good, 4))

    def test_the_same_binding_stored_twice_replaces_its_rows(self):
        job, result = self.run_job()
        before = q("select count(*) n from guildops_v07.service_binding_items where guild_id = :'g'::uuid", g=self.guild)[0]["n"]
        again = store_binding(self.store, self.settings, {"id": job, "guild": self.slug}, result)
        self.assertEqual(again["candidates"], 0)
        self.assertEqual(again["skipped_pending"], 3)  # bravo (by hand), charlie and echo (the first store) are pending
        self.assertEqual(q("select count(*) n from guildops_v07.service_bindings where guild_id = :'g'::uuid", g=self.guild)[0]["n"], 1)
        self.assertEqual(q("select count(*) n from guildops_v07.service_binding_items where guild_id = :'g'::uuid", g=self.guild)[0]["n"], before)

    def test_a_review_that_changed_items_still_fills_the_screens(self):
        """The real layout (2026-12-01, every real-sheet store was refused): CURRENT names the proposal packet and the
        confirmed packet has another hash. Here the run is wrapped so CURRENT names a proposal packet afterwards, as
        a review that changed an item leaves it; the worker must still store the job's own confirmed binding."""
        original = worker_mod.run_pipeline
        seen = {}

        def run_like_a_real_review(request, on_step=None):
            result = original(request, on_step=on_step)
            packet_dir = Path(request["work_dir"]) / request["guild"] / "packets" / request["guild"]
            proposal = "1" * 64
            (packet_dir / f"{proposal}.json").write_text("{}", encoding="utf-8")
            (packet_dir / "CURRENT").write_text(proposal + "\n", encoding="utf-8")
            seen["confirmed"] = result.get("confirmed_hash")
            return result

        job = self.queue()
        with mock.patch.object(worker_mod, "run_pipeline", run_like_a_real_review), redirect_stderr(io.StringIO()):
            result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed")
        self.assertNotEqual(seen["confirmed"], "1" * 64)
        summary = q("select summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]["summary"]
        self.assertEqual(summary["binding_store"]["status"], "stored", summary.get("binding_store"))
        self.assertTrue(self.screens(self.op)["blocks"])
        self.assertEqual(q("select binding_hash from guildops_v07.service_bindings where guild_id = :'g'::uuid", g=self.guild),
                         [{"binding_hash": seen["confirmed"]}])

    def test_a_job_that_is_not_confirmed_or_not_this_binding_is_refused(self):
        job, result = self.run_job()
        payload = binding_payload(self.settings, {"id": job, "guild": self.slug}, result)
        with self.assertRaises(DbError) as unknown:
            self.store.store_binding(str(uuid.uuid4()), payload)
        self.assertEqual(unknown.exception.message, "unknown_job")
        with self.assertRaises(DbError) as other:
            self.store.store_binding(job, {**payload, "binding_hash": "f" * 64})
        self.assertEqual(other.exception.message, "hash_mismatch")
        RUN.execute("update guildops_v07.ingest_jobs set status = 'needs_review' where id = :'j'::uuid;", j=job)
        with self.assertRaises(DbError) as waiting:
            self.store.store_binding(job, payload)
        self.assertEqual(waiting.exception.message, "job_not_confirmed")

    def test_a_failed_store_leaves_the_job_confirmed_and_says_so(self):
        job, result = self.run_job()
        RUN.execute("delete from guildops_v07.service_bindings where guild_id = :'g'::uuid;", g=self.guild)
        stream = io.StringIO()
        joblog.set_stream(stream)
        try:
            out = store_binding(self.store, self.settings, {"id": job, "guild": self.slug}, {**result, "confirmed_hash": "e" * 64})
        finally:
            joblog.set_stream(None)
        self.assertIsNone(out)
        self.assertIn('"where": "binding"', stream.getvalue())
        self.assertIn("binding_missing", stream.getvalue())
        row = q("select status, summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]
        self.assertEqual(row["status"], "confirmed")
        self.assertEqual(row["summary"]["binding_store"], {"status": "failed", "code": "binding_missing"})

    # -- 060: a guild's later uploads (preview 2026-12-02, g-syn-web3: the third upload's store failed) ----------------

    def newest_binding(self) -> dict:
        return q("select binding_hash, definition_hash from guildops_v07.service_bindings where guild_id = :'g'::uuid"
                 " order by confirmed_at desc, id desc limit 1", g=self.guild)[0]

    def job_summary(self, job: str) -> dict:
        return q("select summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]["summary"]

    def test_three_different_workbooks_in_a_row_all_store_and_the_screens_read_the_newest(self):
        """The bug: the work folder's calc.sqlite keeps every definition it ran, and the payload read all of them. The
        second upload already carried the first one's cells; once two definitions shared a tab, one payload held the same
        cell twice and calc_results' key refused the store (binding_store failed, panel still 확정됨)."""
        five = zeus_power.MEMBERS + (("synthetic-zeus-foxtrot", "합성직업B", 4000),)
        three = zeus_power.MEMBERS[:3]
        jobs = [self.run_job()[0], self.run_job(members=five)[0], self.run_job(members=three)[0]]
        for job in jobs:
            self.assertEqual(self.job_summary(job)["binding_store"]["status"], "stored", self.job_summary(job)["binding_store"])
        defs = {self.job_summary(job)["definition_hash"] for job in jobs}
        self.assertEqual(len(defs), 3)  # three definitions on the same three tabs
        newest = self.newest_binding()
        self.assertEqual(newest["binding_hash"], q("select confirmed_hash from guildops_v07.ingest_jobs where id = :'j'::uuid", j=jobs[-1])[0]["confirmed_hash"])
        # the newest binding's calc rows are the third book's only: 분배 rows 2..4, never the five-member book's row 6
        rows = q("select r.tab, r.row from guildops_v07.calc_results r join guildops_v07.calc_definitions d on d.id = r.definition_id"
                 " where d.guild_id = :'g'::uuid and d.definition_hash = :'h'", g=self.guild, h=newest["definition_hash"])
        self.assertEqual(max(r["row"] for r in rows), 4)
        staff = self.screens(self.op)
        split = next(b for b in staff["blocks"] if b["screen"] == "bank/split" and b["part"] == "result")
        self.assertEqual(len(split["rows"]), 3)
        shown = json.dumps(staff["blocks"], ensure_ascii=False)
        self.assertNotIn("synthetic-zeus-foxtrot", shown)  # the second book's name is not in the newest screens
        self.assertNotIn(ECHO, shown)
        # nothing of the guild's identity was lost on the way: the hand-typed candidate, the character, the history
        self.assertEqual(self.characters(), {ALPHA})
        self.assertIn(BRAVO, self.candidates())
        self.assertEqual(self.candidates()["synthetic-zeus-foxtrot"]["job_id"], jobs[1])
        self.assertEqual(q("select count(*) n from guildops_v07.service_bindings where guild_id = :'g'::uuid", g=self.guild)[0]["n"], 3)

    def test_the_same_workbook_twice_is_unchanged_without_an_error(self):
        first, _ = self.run_job()
        same = q("select encode(f.bytes, 'base64') b from guildops_v07.ingest_files f join guildops_v07.ingest_jobs j"
                 " on j.workbook_ref = 'ingest_files:' || f.id where j.id = :'j'::uuid", j=first)[0]["b"]
        job = self.queue(base64.b64decode(same))  # the very same bytes (two writes of the book may differ in zip times)
        stream = io.StringIO()
        joblog.set_stream(stream)
        try:
            with redirect_stderr(io.StringIO()):
                result = process_next(self.store, self.settings)
        finally:
            joblog.set_stream(None)
        self.assertEqual(result["status"], "unchanged")
        self.assertNotIn("worker_error", stream.getvalue())
        self.assertNotIn("binding_store", self.job_summary(job))  # nothing to store: the first job's binding stays
        self.assertEqual(self.job_summary(first)["binding_store"]["status"], "stored")
        self.assertTrue(self.screens(self.op)["blocks"])

    # -- 064: the same file again after a failed store (NEXT 3) -------------------------------------------------------

    def same_file_again(self, first: str) -> tuple[str, dict, str]:
        same = q("select encode(f.bytes, 'base64') b from guildops_v07.ingest_files f join guildops_v07.ingest_jobs j"
                 " on j.workbook_ref = 'ingest_files:' || f.id where j.id = :'j'::uuid", j=first)[0]["b"]
        job = self.queue(base64.b64decode(same))
        stream = io.StringIO()
        joblog.set_stream(stream)
        try:
            with redirect_stderr(io.StringIO()):
                result = process_next(self.store, self.settings)
        finally:
            joblog.set_stream(None)
        return job, result, stream.getvalue()

    def test_the_same_file_after_a_failed_store_stores_the_binding_without_re_analysis(self):
        """The bug: a guild whose store failed got `unchanged` for the same file and its screens stayed empty until the
        sheet itself changed. Now the unchanged job stores the last confirmed run's binding (no node runs again)."""
        with mock.patch.object(worker_mod, "binding_payload", side_effect=ValueError("binding_missing")):
            first, _ = self.run_job()
        self.assertEqual(self.job_summary(first)["binding_store"], {"status": "failed", "code": "binding_missing"})
        self.assertEqual(self.screens(self.op)["blocks"], [])
        self.assertTrue(self.store.binding_missing(first))
        job, result, log = self.same_file_again(first)
        self.assertEqual(result["status"], "unchanged")
        self.assertEqual(self.job_summary(job)["binding_store"]["status"], "stored", self.job_summary(job))
        self.assertIn('"retry": true', log)
        self.assertNotIn("worker_error", log)
        skipped = {row["node"] for row in result["node_log"] if row.get("skipped")}
        self.assertTrue({"evidence", "findings", "structure", "implement"} <= skipped, result["node_log"])  # no re-analysis
        self.assertEqual(int((result.get("cost") or {}).get("calls") or 0), 0)
        self.assertEqual(self.newest_binding()["binding_hash"], result["confirmed_hash"])
        self.assertIn("bank/split", {b["screen"] for b in self.screens(self.op)["blocks"]})
        got = self.candidates()  # the last confirmed run's names: the unchanged run folder has none of its own
        self.assertEqual((got[CHARLIE]["source"], got[ECHO]["source"]), ("sheet", "sheet"))
        self.assertFalse(self.store.binding_missing(job))
        # a third upload of the same file finds the binding stored and leaves it alone
        third, again, log3 = self.same_file_again(first)
        self.assertEqual(again["status"], "unchanged")
        self.assertNotIn("binding_store", self.job_summary(third))
        self.assertNotIn("binding_stored", log3)
        self.assertEqual(q("select count(*) n from guildops_v07.service_bindings where guild_id = :'g'::uuid", g=self.guild)[0]["n"], 1)

    def test_an_unchanged_job_is_stored_only_while_its_binding_is_missing(self):
        first, result = self.run_job()
        job, _again, _log = self.same_file_again(first)
        payload = binding_payload(self.settings, {"id": first, "guild": self.slug}, result)
        with self.assertRaises(DbError) as present:  # already stored: an unchanged job never stores it twice
            self.store.store_binding(job, payload)
        self.assertEqual(present.exception.message, "binding_present")
        RUN.execute("delete from guildops_v07.service_bindings where guild_id = :'g'::uuid;", g=self.guild)
        self.assertTrue(self.store.binding_missing(job))
        self.assertEqual(self.store.store_binding(job, payload)["status"], "stored")
        RUN.execute("update guildops_v07.ingest_jobs set status = 'failed' where id = :'j'::uuid;", j=first)
        self.assertFalse(self.store.binding_missing(first))  # a failed job has nothing to store
        self.assertFalse(self.store.binding_missing(str(uuid.uuid4())))
        # a failed retry is noted on the unchanged job too, and the job stays unchanged
        self.store.binding_failed(job, "db_sql:synthetic_refusal", "")
        row = q("select status, summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]
        self.assertEqual((row["status"], row["summary"]["binding_store"]), ("unchanged", {"status": "failed", "code": "db_sql:synthetic_refusal"}))

    def test_the_guild_job_mark_says_running_and_changes_when_a_job_is_claimed_or_finished(self):
        empty = self.store.guild_job_mark(self.slug, runner="local")
        self.assertEqual(empty, {"running": False, "mark": "0:-"})
        job = self.queue()
        self.assertEqual(self.store.guild_job_mark(self.slug, runner="local"), empty)  # queued is not running yet
        self.assertEqual(self.store.claim(runner="local")["id"], job)
        running = self.store.guild_job_mark(self.slug, runner="local")
        self.assertTrue(running["running"])
        self.assertNotEqual(running["mark"], empty["mark"])
        self.store.finish(job, {"status": "failed", "issues": []})
        done = self.store.guild_job_mark(self.slug, runner="local")
        self.assertFalse(done["running"])
        self.assertNotEqual(done["mark"], running["mark"])
        # another server's job (044 runner) works on another folder: it does not hold this server's writes
        other = self.queue()
        RUN.execute("update guildops_v07.ingest_jobs set runner = 'modal', status = 'running' where id = :'j'::uuid;", j=other)
        self.assertEqual(self.store.guild_job_mark(self.slug, runner="local"), done)
        self.assertTrue(self.store.guild_job_mark(self.slug, runner="modal")["running"])
        self.assertEqual(self.store.guild_job_mark("g-no-such-guild", runner="local"), {"running": False, "mark": "none"})
        with self.assertRaises(DbError):
            self.store.guild_job_mark(self.slug, runner="Bad Runner")

    def test_a_changed_version_after_the_same_book_stores_and_replaces_the_screens(self):
        self.run_job()
        self.run_job(blank=(ECHO,))  # the same structure, one power cell emptied: the same definition, other values
        job, _ = self.run_job(members=zeus_power.MEMBERS + (("synthetic-zeus-golf", "합성직업C", 500),))
        self.assertEqual(self.job_summary(job)["binding_store"]["status"], "stored")
        self.assertIn("synthetic-zeus-golf", json.dumps(self.screens(self.op)["blocks"], ensure_ascii=False))

    def test_a_payload_with_one_cell_twice_is_refused_by_name_and_writes_nothing(self):
        """060 guard: a work server older than the fix sends two definitions mixed; the store refuses with
        duplicate_cell before touching any row, and the job summary says so (never a bare unique violation)."""
        job, result = self.run_job()
        before = q("select (select count(*) from guildops_v07.service_bindings where guild_id = :'g'::uuid) b,"
                   " (select count(*) from guildops_v07.calc_results where guild_id = :'g'::uuid) r", g=self.guild)[0]
        payload = binding_payload(self.settings, {"id": job, "guild": self.slug}, result)
        mixed = {**payload, "results": payload["results"] + [payload["results"][0]]}
        with self.assertRaises(DbError) as refused:
            self.store.store_binding(job, mixed)
        self.assertEqual(refused.exception.message, "duplicate_cell")
        twice = {**payload, "items": payload["items"] + [payload["items"][0]]}
        with self.assertRaises(DbError) as items:
            self.store.store_binding(job, twice)
        self.assertEqual(items.exception.message, "duplicate_item")
        after = q("select (select count(*) from guildops_v07.service_bindings where guild_id = :'g'::uuid) b,"
                  " (select count(*) from guildops_v07.calc_results where guild_id = :'g'::uuid) r", g=self.guild)[0]
        self.assertEqual(after, before)
        with mock.patch.object(worker_mod, "binding_payload", return_value=mixed):
            self.assertIsNone(store_binding(self.store, self.settings, {"id": job, "guild": self.slug}, result))
        self.assertEqual(self.job_summary(job)["binding_store"], {"status": "failed", "code": "duplicate_cell"})

    def test_a_database_refusal_keeps_its_whole_code_and_constraint_in_the_log_and_summary(self):
        """Preview 2026-12-02: the summary said `error__duplicate_key_value_violates_uniq` and the log line dropped its
        code. Now both keep db_sql:<the words> and the constraint's name (an identifier, never a value)."""
        with self.assertRaises(DbError) as raw:
            RUN.execute("create temp table synthetic_dup (x int constraint synthetic_dup_x_key unique);"
                        " insert into synthetic_dup values (1), (1);")
        self.assertEqual(raw.exception.constraint, "synthetic_dup_x_key")
        job, result = self.run_job()
        stream = io.StringIO()
        joblog.set_stream(stream)
        try:
            with mock.patch.object(self.store, "store_binding", side_effect=raw.exception):
                self.assertIsNone(store_binding(self.store, self.settings, {"id": job, "guild": self.slug}, result))
        finally:
            joblog.set_stream(None)
        line = json.loads(next(row for row in stream.getvalue().splitlines() if '"worker_error"' in row))
        self.assertEqual((line["where"], line["code"], line["constraint"]),
                         ("binding", "db_sql:duplicate_key_value_violates_unique_constraint", "synthetic_dup_x_key"))
        self.assertNotIn("dropped", line)
        self.assertEqual(self.job_summary(job)["binding_store"], {
            "status": "failed", "code": "db_sql:duplicate_key_value_violates_unique_constraint", "constraint": "synthetic_dup_x_key",
        })

    # -- sheet names -> candidates -> characters ---------------------------------------------------------------------

    def test_sheet_names_become_candidates_and_never_characters(self):
        job, _result = self.run_job()
        got = self.candidates()
        self.assertEqual(self.characters(), {ALPHA})  # the AI never creates a character (D93)
        self.assertNotIn(ALPHA, {n for n, r in got.items() if r["source"] == "sheet"})  # already a character: skipped
        self.assertEqual(got[BRAVO]["source"], "manual")  # already pending: not proposed again
        for name in (CHARLIE, ECHO):
            row = got[name]
            self.assertEqual((row["source"], row["status"], row["proposed_by"], row["job_id"], row["sheet_tab"]),
                             ("sheet", "pending", self.op, job, "길드원"))
            self.assertRegex(row["sheet_cell"], r"^A[2-9]$")  # the name's own cell, not the power cell
        summary = q("select summary from guildops_v07.ingest_jobs where id = :'j'::uuid", j=job)[0]["summary"]["binding_store"]
        self.assertEqual((summary["candidates"], summary["skipped_member"], summary["skipped_pending"]), (2, 1, 1))

    def test_the_operator_adds_all_sheet_names_and_their_power_comes_along(self):
        job, _result = self.run_job()
        out = as_user(self.op, "guildops_v07.approve_sheet_candidates(:'s', :'u'::uuid)", s=self.slug)
        self.assertEqual(out, {"approved": 2, "skipped_member": 0, "power_attached": 2})
        self.assertEqual(self.characters(), {ALPHA, CHARLIE, ECHO})  # bravo was typed in by hand: not a sheet name
        got = self.candidates()
        self.assertEqual((got[CHARLIE]["status"], got[ECHO]["status"], got[BRAVO]["status"]), ("approved", "approved", "pending"))
        power = as_user(self.op, "guildops_v07.combat_power_roster(:'s', :'u'::uuid)", s=self.slug)
        by_name = {}
        for row in q("select id, name from guildops_v07.characters where guild_id = :'g'::uuid", g=self.guild):
            by_name[row["name"]] = next(c for c in power["characters"] if c["character_id"] == row["id"])
        self.assertEqual({n: by_name[n]["value"] for n in (ALPHA, CHARLIE, ECHO)}, {ALPHA: 1000, CHARLIE: 6000, ECHO: 2000})
        self.assertEqual((by_name[ECHO]["source"], by_name[ECHO]["job_id"]), ("sheet", job))
        # the names that matched nothing are now characters; bravo, still a candidate, is still open
        self.assertEqual([row["sheet_name"] for row in power["unmatched"]], [BRAVO])
        audit = q("select detail from guildops_v07.audit_events where guild_id = :'g'::uuid and action = 'candidate_approve_all'", g=self.guild)
        self.assertEqual(audit, [{"detail": "approved 2 skipped 0 power 2"}])

    def test_one_approval_also_attaches_the_power_and_a_blank_cell_stays_open(self):
        # A sheet row with no number for the member is not proposed as a candidate (D94, pipeline/roster_names.py,
        # 2026-12-01): a blank power cell is tried on bravo, the name the operator typed in by hand (a pending manual
        # candidate). Before, this blanked echo and expected echo's sheet candidate, which D94 no longer makes.
        self.run_job(blank=(BRAVO,))
        ids = {r["name"]: r["id"] for r in q("select id, name from guildops_v07.roster_candidates where guild_id = :'g'::uuid", g=self.guild)}
        self.assertNotIn(BRAVO, {n for n, r in self.candidates().items() if r["source"] == "sheet"})
        char = as_user(self.op, "guildops_v07.decide_roster_candidate(:'s', :'u'::uuid, :'c'::bigint, true)", s=self.slug, c=str(ids[BRAVO]))
        snaps = q("select value from guildops_v07.combat_power_snapshots where character_id = :'c'::uuid", c=char)
        self.assertEqual(snaps, [])  # never 0
        gaps = q("select reason from guildops_v07.combat_power_sheet_gaps where character_id = :'c'::uuid", c=char)
        self.assertEqual(gaps, [{"reason": "blank"}])
        char2 = as_user(self.op, "guildops_v07.decide_roster_candidate(:'s', :'u'::uuid, :'c'::bigint, true)", s=self.slug, c=str(ids[CHARLIE]))
        self.assertEqual(q("select value from guildops_v07.combat_power_snapshots where character_id = :'c'::uuid", c=char2), [{"value": 6000}])

    def test_a_member_or_an_approver_cannot_add_all(self):
        self.run_job()
        for role in ("member", "approver"):
            with self.assertRaises(DbError) as refused:
                as_user(self.users[role], "guildops_v07.approve_sheet_candidates(:'s', :'u'::uuid)", s=self.slug)
            self.assertIn("not_operator", refused.exception.message)
        with self.assertRaises(DbError) as mismatch:  # the session user must be the actor
            RUN.rows("begin; set local role guildops_app; select set_config('app.user_id', :'m', true);"
                     " select guildops_v07.approve_sheet_candidates(:'s', :'u'::uuid); commit;",
                     m=self.users["member"], s=self.slug, u=self.op)
        self.assertIn("actor_mismatch", mismatch.exception.message)
        self.assertEqual(self.characters(), {ALPHA})
        self.assertEqual({r["status"] for n, r in self.candidates().items() if r["source"] == "sheet"}, {"pending"})

    def test_a_large_binding_goes_through_in_one_call(self):
        job, result = self.run_job()
        payload = binding_payload(self.settings, {"id": job, "guild": self.slug}, result)
        tab = "합성큰탭"
        payload["inputs"] = payload["inputs"] + [[tab, r, c, "number", float(r * c), None] for r in range(1, 2501) for c in range(1, 11)]
        self.assertGreater(len(json.dumps(payload)), 128 * 1024)  # over Linux's one-argument limit
        out = self.store.store_binding(job, payload)
        self.assertEqual(out["inputs"], len(payload["inputs"]))


if __name__ == "__main__":
    unittest.main()
