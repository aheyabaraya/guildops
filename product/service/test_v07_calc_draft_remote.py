"""create_calc_draft (031) runs for real against the local scratch database. Synthetic seed only.

Each scenario seeds one event with two present members as the superuser, then rolls back.
Happy path: two whole amounts that add up to the budget make a sheet_formula draft with a zero remainder.
Bad cases: a sum over the budget, a line for someone who is not a present member, a duplicate line,
a negative amount, and an author that is not the session user.
"""

from __future__ import annotations

import json
import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
EVENT = "eeeeeeee-0031-4000-8000-000000000001"
NOBODY = "99999999-0031-4000-8000-000000000009"


def _seed() -> str:
    return (
        "reset role;\n"
        "insert into guildops_v07.events (id, guild_id, boss, content_kind, happened_at)"
        f" values ('{EVENT}', guildops_v07.guild_uuid('g-zeus'), '합성 보스', 'boss', now());\n"
        "insert into guildops_v07.participations (guild_id, event_id, character_id, status)"
        f" select guildops_v07.guild_uuid('g-zeus'), '{EVENT}', c.id, 'present'"
        " from guildops_v07.characters c where c.guild_id = guildops_v07.guild_uuid('g-zeus')"
        " order by c.name limit 2;\n"
    )


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


def _members() -> str:
    return (
        "reset role;\n"
        f"create temp table if not exists _m as select id, row_number() over (order by name) as n"
        f" from guildops_v07.characters c where c.guild_id = guildops_v07.guild_uuid('g-zeus') order by name limit 2;\n"
        "grant select on _m to public;\n"
    )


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
    payload = run_linked_sql("begin;\n" + body + "\nselect 'ok' as probe;\nrollback;")
    return payload.get("rows", []) if isinstance(payload, dict) else payload


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07CalcDraftRemoteTest(unittest.TestCase):
    def test_whole_amounts_make_a_sheet_formula_draft_with_the_remainder_line(self):
        payload = run_linked_sql(
            "begin;\n"
            + _seed()
            + _members()
            + _as(OPERATOR)
            + "create temp table _run (id uuid);\n"
            + "insert into _run select guildops_v07.create_calc_draft("
            f"'{EVENT}', 240, '{OPERATOR}', "
            "(select jsonb_agg(jsonb_build_object('character_id', id, 'amount', 120)) from _m));\n"
            + "reset role;\n"
            + "select json_build_object('method', r.method, 'remainder', r.remainder_minor,"
            " 'credit', (select json_agg(l.amount_minor order by l.amount_minor) from guildops_v07.settlement_lines l where l.run_id = r.id and l.kind = 'credit'),"
            " 'remainder_lines', (select count(*) from guildops_v07.settlement_lines l where l.run_id = r.id and l.kind = 'remainder'))::text as probe"
            " from guildops_v07.settlement_runs r join _run on r.id = _run.id;\n"
            + "rollback;"
        )
        result = json.loads(payload["rows"][0]["probe"])
        self.assertEqual(result["method"], "sheet_formula")
        self.assertEqual(result["remainder"], 0)
        self.assertEqual(result["credit"], [120, 120])
        self.assertEqual(result["remainder_lines"], 1)

    def test_a_sum_over_the_budget_is_refused(self):
        rows = _scenario(
            _seed()
            + _members()
            + _as(OPERATOR)
            + _expect(
                "amount_over_budget",
                f"perform guildops_v07.create_calc_draft('{EVENT}', 100, '{OPERATOR}',"
                " (select jsonb_agg(jsonb_build_object('character_id', id, 'amount', 120)) from _m))",
            )
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_a_line_for_someone_who_is_not_present_is_refused(self):
        rows = _scenario(
            _seed()
            + _as(OPERATOR)
            + _expect(
                "line_not_participant",
                f"perform guildops_v07.create_calc_draft('{EVENT}', 100, '{OPERATOR}',"
                f" jsonb_build_array(jsonb_build_object('character_id', '{NOBODY}', 'amount', 10)))",
            )
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_a_duplicate_line_and_a_negative_amount_are_refused(self):
        rows = _scenario(
            _seed()
            + _members()
            + _as(OPERATOR)
            + _expect(
                "line_duplicate",
                f"perform guildops_v07.create_calc_draft('{EVENT}', 100, '{OPERATOR}',"
                " (select jsonb_agg(jsonb_build_object('character_id', id, 'amount', 10)) from _m limit 1)"
                " || (select jsonb_agg(jsonb_build_object('character_id', id, 'amount', 10)) from _m limit 1))",
            )
            + _expect(
                "amount_invalid",
                f"perform guildops_v07.create_calc_draft('{EVENT}', 100, '{OPERATOR}',"
                " (select jsonb_build_array(jsonb_build_object('character_id', id, 'amount', -5)) from _m limit 1))",
            )
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_the_author_must_be_the_session_user(self):
        rows = _scenario(
            _seed()
            + _members()
            + _as(MEMBER)
            + _expect(
                "author_mismatch",
                f"perform guildops_v07.create_calc_draft('{EVENT}', 100, '{OPERATOR}', '[]'::jsonb)",
            )
        )
        self.assertEqual(rows[-1]["probe"], "ok")
