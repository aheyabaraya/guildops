"""046 sheet_combat_power run for real (H1, 2026-11-30). Synthetic seed only; each scenario rolls back.

A confirmed job's equipment-score column becomes each character's combat power (source sheet, tab/cell/header, job
id), and the 참여·전투력 비율 reward draft (043) reads it. Bad cases that must fail: a blank cell stored as 0, a power
landing on (or read for) another guild, a draft made while a member is missing power, a job that is not confirmed or
whose uploader is not staff, a job stored twice, a malformed row. Expected shares are worked out by hand from the inputs.
Needs product/db/v07 001-046 on a throwaway localhost Postgres (GUILDOPS_V07_LOCAL_DSN) or the linked ax-guildops.
The whole path from an upload (work server, real graph) is ax-agent/jobserver/test_power_store.py.
"""

from __future__ import annotations

import json
import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
GUILD = "bbbbbbbb-0001-4000-8000-000000000001"  # g-zeus
LORDS = "bbbbbbbb-0001-4000-8000-000000000002"  # g-lords
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
APPROVER = "cccccccc-0001-4000-8000-000000000002"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
LORDS_OPERATOR = "cccccccc-0001-4000-8000-000000000004"
ALPHA = "dddddddd-0001-4000-8000-000000000001"
BRAVO = "dddddddd-0001-4000-8000-000000000002"
CHARLIE = "dddddddd-0001-4000-8000-000000000003"
LORDS_ALPHA = "dddddddd-0001-4000-8000-000000000004"
JOB = "9a9a9a9a-0046-4000-8000-000000000001"
LORDS_JOB = "9a9a9a9a-0046-4000-8000-000000000002"
EVENT = "eeeeeeee-0f46-4000-8000-000000000001"


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


def _worker() -> str:
    return "reset role;\nset local role guildops_worker;\n"


def _su() -> str:
    return "reset role;\n"


def _expect(token: str, statement: str) -> str:
    return f"""
do $$
begin
  {statement};
  raise exception '{token}_accepted';
exception
  when others then
    if sqlerrm not like '%{token}%' then
      raise;
    end if;
end $$;
"""


def _scenario(body: str) -> list:
    payload = run_linked_sql("begin;\n" + body + "\nrollback;")
    return payload.get("rows", []) if isinstance(payload, dict) else payload


def _j(value):
    return json.loads(value) if isinstance(value, str) else value


def _rows(values: dict) -> list:
    """{name: value | reason} -> rows the work server sends (cells C2.. in order)."""
    out = []
    for row, (name, value) in enumerate(values.items(), start=2):
        if isinstance(value, str):
            out.append({"name": name, "cell": f"C{row}", "value": None, "reason": value})
        else:
            out.append({"name": name, "cell": f"C{row}", "value": value, "reason": None})
    return out


def _power(values: dict) -> str:
    doc = {"tab": "길드원", "column": "C", "header": "장비 점수", "rows": _rows(values)}
    return json.dumps(doc, ensure_ascii=False).replace("'", "''")


def _job(job: str = JOB, guild: str = GUILD, actor: str = OPERATOR, status: str = "confirmed") -> str:
    return (
        _su()
        + "insert into guildops_v07.ingest_jobs (id, guild_id, game, workbook_ref, actor, status)"
        f" values ('{job}', '{guild}', 'zeus', 'ingest_files:none', '{actor}', '{status}');\n"
    )


def _clean() -> str:
    return _su() + (
        f"delete from guildops_v07.distribution_policy_versions where guild_id = '{GUILD}';\n"
        f"delete from guildops_v07.guild_policies where guild_id = '{GUILD}';\n"
        f"delete from guildops_v07.combat_power_snapshots where guild_id in ('{GUILD}', '{LORDS}');\n"
        f"delete from guildops_v07.combat_power_sheet_gaps where guild_id in ('{GUILD}', '{LORDS}');\n"
    )


def _keep(name: str, select: str) -> str:
    """The local runner returns only the last SELECT: earlier answers are kept in temp tables and read at the end."""
    return f"create temp table {name} on commit drop as {select};\n"


def _store(values: dict, job: str = JOB, name: str = "h1_store") -> str:
    return _worker() + _keep(name, f"select guildops_v07.ingest_job_store_power('{job}', '{_power(values)}'::jsonb) as stored")


def _snapshots(guild: str = GUILD) -> str:
    return _su() + (
        "select (select stored from h1_store) as stored, coalesce(jsonb_agg(jsonb_build_array(s.character_id, s.value, s.source, s.sheet_tab, s.sheet_cell, s.sheet_column,"
        " s.job_id, s.confirmed_by) order by s.character_id), '[]'::jsonb) as snaps,"
        " (select coalesce(jsonb_agg(jsonb_build_array(g.character_id, g.sheet_name, g.sheet_cell, g.reason) order by g.sheet_cell), '[]'::jsonb)"
        f"   from guildops_v07.combat_power_sheet_gaps g where g.guild_id = '{guild}') as gaps"
        f" from guildops_v07.combat_power_snapshots s where s.guild_id = '{guild}';\n"
    )


def _event_and_ratio() -> str:
    sql = _su() + (
        f"insert into guildops_v07.events (id, guild_id, boss, content_kind, happened_at) values ('{EVENT}', '{GUILD}', 'synthetic-sheet-power', 'boss', now());\n"
    )
    for cid in (ALPHA, BRAVO, CHARLIE):
        sql += f"insert into guildops_v07.participations (guild_id, event_id, character_id, status) values ('{GUILD}', '{EVENT}', '{cid}', 'present');\n"
    return sql + (
        _as(OPERATOR)
        + f"select guildops_v07.propose_ratio_draft('g-zeus', '{OPERATOR}', '', 'sheet_formula', "
        "'[{\"key\":\"w1\",\"pct\":60},{\"key\":\"w2\",\"pct\":40}]'::jsonb, null);\n"
        + _as(APPROVER)
        + f"select guildops_v07.approve_distribution_version('g-zeus', '{APPROVER}', "
        f"(guildops_v07.distribution_policy_read('g-zeus', '{APPROVER}') -> 'draft' ->> 'id')::bigint);\n"
    )


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07SheetPowerRemoteTest(unittest.TestCase):
    def test_a_confirmed_job_stores_each_character_power_with_its_sheet_reference(self):
        rows = _scenario(
            _clean() + _job()
            + _store({"synthetic-zeus-alpha": 1000, "synthetic-zeus-bravo": 3000, "synthetic-zeus-charlie": 6000, "synthetic-zeus-echo": 2000})
            + _snapshots()
        )
        last = rows[-1]
        self.assertEqual(_j(last["stored"]), {"stored": 3, "gaps": 1, "unknown": 1})
        self.assertEqual(_j(last["snaps"]), [
            [ALPHA, 1000, "sheet", "길드원", "C2", "장비 점수", JOB, OPERATOR],
            [BRAVO, 3000, "sheet", "길드원", "C3", "장비 점수", JOB, OPERATOR],
            [CHARLIE, 6000, "sheet", "길드원", "C4", "장비 점수", JOB, OPERATOR],
        ])
        # echo is not a character of the local g-zeus seed: an open row with the sheet's name, never a new character
        self.assertEqual(_j(last["gaps"]), [[None, "synthetic-zeus-echo", "C5", "unknown_character"]])

    def test_a_blank_or_zero_cell_is_an_open_gap_never_a_zero_power(self):
        rows = _scenario(
            _clean() + _job()
            + _store({"synthetic-zeus-alpha": 1000, "synthetic-zeus-bravo": "blank", "synthetic-zeus-charlie": 0})
            + _su() + _keep("h1_zero", f"select count(*) as zeros from guildops_v07.combat_power_snapshots where guild_id = '{GUILD}' and value = 0")
            + _snapshots().replace(" as stored,", " as stored, (select zeros from h1_zero) as zeros,")
        )
        snaps_gaps = zeros = rows[-1]
        self.assertEqual([s[:2] for s in _j(snaps_gaps["snaps"])], [[ALPHA, 1000]])
        self.assertEqual(_j(snaps_gaps["gaps"]), [[BRAVO, None, "C3", "blank"], [CHARLIE, None, "C4", "zero"]])
        self.assertEqual(int(zeros["zeros"]), 0)

    def test_a_draft_waits_while_a_member_is_missing_power_from_the_sheet(self):
        rows = _scenario(
            _clean() + _job()
            + _store({"synthetic-zeus-alpha": 1000, "synthetic-zeus-bravo": "blank", "synthetic-zeus-charlie": 6000})
            + _event_and_ratio()
            + _as(OPERATOR)
            + _keep("h1_r", f"select guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}') as r")
            + _su() + f"select (select r from h1_r) as r, count(*) as runs from guildops_v07.settlement_runs where event_id = '{EVENT}';\n"
        )
        answer = _j(rows[-1]["r"])
        self.assertEqual((answer["status"], answer["reason"]), ("unresolved", "missing_power"))
        self.assertEqual([m["character_id"] for m in answer["missing"]], [BRAVO])
        self.assertEqual(int(rows[-1]["runs"]), 0)

    def test_sheet_power_drives_the_60_40_draft_through_approval_to_the_member_share(self):
        rows = _scenario(
            _clean() + _job()
            + _store({"synthetic-zeus-alpha": 1000, "synthetic-zeus-bravo": 3000, "synthetic-zeus-charlie": 6000})
            + _event_and_ratio()
            + _as(OPERATOR)
            + _keep("h1_r", f"select guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}') as r")
            + f"select guildops_v07.confirm_roster('g-zeus', '{OPERATOR}', '{EVENT}');\n"
            + _as(APPROVER)
            + f"select guildops_v07.approve_settlement((select id from guildops_v07.settlement_runs where event_id = '{EVENT}'), '{APPROVER}');\n"
            + f"select guildops_v07.post_settlement((select id from guildops_v07.settlement_runs where event_id = '{EVENT}'), 'h1-{EVENT}');\n"
            + _as(MEMBER)
            + _keep("h1_member", "select coalesce(sum(le.amount_minor), 0) as alpha_share from guildops_v07.ledger_entries le"
                    f" join guildops_v07.settlement_runs r on r.id = le.run_id where r.event_id = '{EVENT}' and le.character_id = '{ALPHA}'")
            + _su()
            + "select (select r from h1_r) as r, (select alpha_share from h1_member) as alpha_share,"
            " (select coalesce(jsonb_agg(jsonb_build_array(l.character_id, l.amount_minor) order by l.character_id), '[]'::jsonb)"
            f"   from guildops_v07.ledger_entries l join guildops_v07.settlement_runs r on r.id = l.run_id where r.event_id = '{EVENT}') as ledger,"
            f" (select to_jsonb(sr.power_snapshot_ids) from guildops_v07.settlement_runs sr where sr.event_id = '{EVENT}') as snap_ids,"
            f" (select to_jsonb(array_agg(s.id order by s.character_id)) from guildops_v07.combat_power_snapshots s where s.job_id = '{JOB}') as sheet_ids;\n"
        )
        last = rows[-1]
        # By hand: 60% of 1000 = 600 shared equally by 3 -> 200 each. 40% = 400 by power 1000:3000:6000 of 10000
        # -> 40, 120, 240. Shares 240, 320, 440 (sum 1000, nothing left for the guild line).
        self.assertEqual(_j(last["r"])["status"], "ok")
        ledger = _j(last["ledger"])
        credits = sorted([c, int(a)] for c, a in ledger if c is not None)
        self.assertEqual(credits, [[ALPHA, 240], [BRAVO, 320], [CHARLIE, 440]])
        self.assertEqual(sorted(_j(last["snap_ids"])), sorted(_j(last["sheet_ids"])), "the draft names the sheet snapshots it used")
        self.assertEqual(int(last["alpha_share"]), 240)

    def test_a_later_screenshot_reading_wins_and_the_history_keeps_both(self):
        rows = _scenario(
            _clean() + _job()
            + _store({"synthetic-zeus-alpha": 1000})
            + _as(OPERATOR)
            + "insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)"
            f" values ('{GUILD}', '{ALPHA}', 1500, now() + interval '1 minute', 'screenshot_read', '{OPERATOR}');\n"
            + _keep("h1_roster", f"select guildops_v07.combat_power_roster('g-zeus', '{OPERATOR}') as roster")
            + _su()
            + "select (select roster from h1_roster) as roster,"
            f" to_jsonb(array_agg(source order by measured_at)) as history from guildops_v07.combat_power_snapshots where character_id = '{ALPHA}';\n"
        )
        roster = _j(rows[-1]["roster"])
        alpha = next(c for c in roster["characters"] if c["character_id"] == ALPHA)
        self.assertEqual((alpha["value"], alpha["source"], alpha["sheet_cell"]), (1500, "screenshot_read", None))
        self.assertEqual(_j(rows[-1]["history"]), ["sheet", "screenshot_read"])
        # a screenshot row can not pretend to come from a sheet
        bad = _su() + (
            "insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by, sheet_cell)"
            f" values ('{GUILD}', '{ALPHA}', 5, now(), 'screenshot_read', '{OPERATOR}', 'C2')"
        )
        _scenario(_clean() + _expect("combat_power_snapshots_sheet_ref", bad.replace("reset role;\n", "")))

    def test_power_never_crosses_guilds(self):
        rows = _scenario(
            _clean() + _job()
            + _store({"synthetic-zeus-alpha": 1000})
            # a g-lords upload that lists g-zeus names: nothing lands on g-zeus characters, the names stay open in g-lords
            + _job(job=LORDS_JOB, guild=LORDS, actor=LORDS_OPERATOR)
            + _store({"synthetic-zeus-alpha": 9999, "synthetic-lordsnine-alpha": 777}, job=LORDS_JOB, name="h1_store_lords")
            + _as(LORDS_OPERATOR)
            + _keep("h1_roster", f"select guildops_v07.combat_power_roster('g-lords', '{LORDS_OPERATOR}') as roster")
            + _su() + _keep("h1_zeus", _snapshots(GUILD).replace("reset role;\n", "").rstrip(";\n"))
            + _snapshots(LORDS).replace("(select stored from h1_store) as stored,", "(select roster from h1_roster) as roster, (select to_jsonb(z) from h1_zeus z) as zeus,")
        )
        lords = rows[-1]
        zeus, roster = _j(lords["zeus"]), _j(lords["roster"])
        self.assertEqual([s[:2] for s in _j(zeus["snaps"])], [[ALPHA, 1000]])
        self.assertEqual([s[:2] for s in _j(lords["snaps"])], [[LORDS_ALPHA, 777]])
        self.assertEqual(_j(lords["gaps"]), [[None, "synthetic-zeus-alpha", "C2", "unknown_character"]])
        self.assertNotIn(ALPHA, [c["character_id"] for c in roster["characters"]])
        self.assertEqual({c["value"] for c in roster["characters"] if c["value"] is not None}, {777})
        # a g-zeus member can not read g-lords' roster power
        _scenario(_clean() + _as(MEMBER) + _expect("not_member", f"perform guildops_v07.combat_power_roster('g-lords', '{MEMBER}')"))
        _scenario(_clean() + _as(MEMBER) + _expect("actor_mismatch", f"perform guildops_v07.combat_power_roster('g-zeus', '{OPERATOR}')"))

    def test_refusals(self):
        alpha = {"synthetic-zeus-alpha": 1000}
        cases = [
            ("job_not_confirmed", _job(status="needs_review") + _worker() + f"select guildops_v07.ingest_job_store_power('{JOB}', '{_power(alpha)}'::jsonb)"),
            ("actor_not_staff", _job(actor="operator-1") + _worker() + f"select guildops_v07.ingest_job_store_power('{JOB}', '{_power(alpha)}'::jsonb)"),
            ("actor_not_staff", _job(actor=MEMBER) + _worker() + f"select guildops_v07.ingest_job_store_power('{JOB}', '{_power(alpha)}'::jsonb)"),
            ("already_stored", _job() + _store(alpha) + _worker() + f"select guildops_v07.ingest_job_store_power('{JOB}', '{_power(alpha)}'::jsonb)"),
            ("unknown_job", _worker() + f"select guildops_v07.ingest_job_store_power('{JOB}', '{_power(alpha)}'::jsonb)"),
        ]
        for token, body in cases:
            head, _sep, call = body.rpartition("select guildops_v07.ingest_job_store_power")
            _scenario(_clean() + head + _expect(token, "perform guildops_v07.ingest_job_store_power" + call))
        bad_rows = [
            {"name": "synthetic-zeus-alpha", "cell": "C2", "value": 0.5, "reason": None},
            {"name": "synthetic-zeus-alpha", "cell": "D2", "value": 5, "reason": None},  # not the named column
            {"name": "synthetic-zeus-alpha", "cell": "C2", "value": None, "reason": "made_up"},
            {"name": "", "cell": "C2", "value": 5, "reason": None},
        ]
        for row in bad_rows:
            doc = json.dumps({"tab": "길드원", "column": "C", "header": "장비 점수", "rows": [row]}, ensure_ascii=False)
            _scenario(_clean() + _job() + _worker() + _expect("bad_row", f"perform guildops_v07.ingest_job_store_power('{JOB}', '{doc}'::jsonb)"))
        # the app role can not call the store; the worker role can not read the roster
        _scenario(_clean() + _job() + _as(OPERATOR) + _expect("permission denied", f"perform guildops_v07.ingest_job_store_power('{JOB}', '{_power(alpha)}'::jsonb)"))


if __name__ == "__main__":
    unittest.main()
