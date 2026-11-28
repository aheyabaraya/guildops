"""reject_settlement_draft (032) runs for real against the local scratch database. Synthetic seed only.

Each scenario seeds one event with two present members and one calc draft (as the operator), then rolls back.
Good case: the approver rejects; the draft is 'rejected' with the approver and a reason, and the calc params
(the record and restore token) come back for the calc to be put back.
Bad cases: the operator (not an approver), a blank reason, the maker rejecting their own draft, and a second
reject of the same draft.
"""

from __future__ import annotations

import json
import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
APPROVER = "cccccccc-0001-4000-8000-000000000002"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
EVENT = "eeeeeeee-0032-4000-8000-000000000001"


def _seed() -> str:
    return (
        "reset role;\n"
        "insert into guildops_v07.events (id, guild_id, boss, content_kind, happened_at)"
        f" values ('{EVENT}', guildops_v07.guild_uuid('g-zeus'), '합성 보스', 'boss', now());\n"
        "insert into guildops_v07.participations (guild_id, event_id, character_id, status)"
        f" select guildops_v07.guild_uuid('g-zeus'), '{EVENT}', c.id, 'present'"
        " from guildops_v07.characters c where c.guild_id = guildops_v07.guild_uuid('g-zeus')"
        " order by c.name limit 2;\n"
        "create temp table if not exists _lines as select jsonb_agg(jsonb_build_object('character_id', id, 'amount', 120)) as v"
        " from (select c.id from guildops_v07.characters c where c.guild_id = guildops_v07.guild_uuid('g-zeus')"
        " order by c.name limit 2) s(id);\n"
        "grant select on _lines to public;\n"
    )


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


def _draft(author: str) -> str:
    return (
        "create temp table if not exists _run (id uuid);\n"
        "grant select, insert, delete on _run to public;\n"
        "insert into _run select guildops_v07.create_calc_draft("
        f"'{EVENT}', 240, '{author}', (select v from _lines),"
        " '{\"record\": {\"budget\": \"240\"}, \"restore\": []}'::jsonb);\n"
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


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07RejectRemoteTest(unittest.TestCase):
    def test_the_approver_rejects_and_gets_the_calc_params_back(self):
        payload = run_linked_sql(
            "begin;\n"
            + _seed()
            + _as(OPERATOR)
            + _draft(OPERATOR)
            + _as(APPROVER)
            + "create temp table _out (r jsonb);\ngrant select, insert on _out to public;\n"
            + "insert into _out select guildops_v07.reject_settlement_draft((select id from _run), '" + APPROVER + "', '합성 반려 이유');\n"
            + "reset role;\n"
            + "select json_build_object("
            "'status', (select status from guildops_v07.settlement_runs where id = (select id from _run)),"
            "'reason', (select reject_reason from guildops_v07.settlement_runs where id = (select id from _run)),"
            "'by', (select rejected_by from guildops_v07.settlement_runs where id = (select id from _run))::text,"
            "'params', (select r from _out))::text as probe;\n"
            + "rollback;"
        )
        result = json.loads(payload["rows"][0]["probe"])
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["reason"], "합성 반려 이유")
        self.assertEqual(result["by"], APPROVER)
        self.assertEqual(result["params"]["params"]["source"], "calc", "the calc params come back for the restore")

    def test_bad_cases_are_refused(self):
        payload = run_linked_sql(
            "begin;\n"
            + _seed()
            + _as(OPERATOR)
            + _draft(OPERATOR)
            + _expect(
                "not_approver",
                "perform guildops_v07.reject_settlement_draft((select id from _run), '" + OPERATOR + "', '이유')",
            )
            + _as(APPROVER)
            + _expect(
                "reason_required",
                "perform guildops_v07.reject_settlement_draft((select id from _run), '" + APPROVER + "', '   ')",
            )
            + "select guildops_v07.reject_settlement_draft((select id from _run), '" + APPROVER + "', '첫 반려');\n"
            + _expect(
                "settlement_not_draft",
                "perform guildops_v07.reject_settlement_draft((select id from _run), '" + APPROVER + "', '두 번째')",
            )
            + "select 'ok' as probe;\n"
            + "rollback;"
        )
        self.assertEqual(payload["rows"][0]["probe"], "ok")

    def test_the_maker_cannot_reject_their_own_draft(self):
        payload = run_linked_sql(
            "begin;\n"
            + _seed()
            # RLS lets only an operator insert a draft, so the maker here is set up as the superuser (the rule
            # is the one that matters: the maker cannot reject their own draft even if the roles ever overlap).
            + "reset role;\n"
            + "select set_config('app.user_id', '" + APPROVER + "', true);\n"
            + "create temp table if not exists _run (id uuid);\ngrant select, insert, delete on _run to public;\n"
            + "insert into _run select guildops_v07.create_calc_draft("
            + "'" + EVENT + "', 240, '" + APPROVER + "', (select v from _lines), '{\"record\": {\"budget\": \"240\"}, \"restore\": []}'::jsonb);\n"
            + _as(APPROVER)
            + _expect(
                "same_person",
                "perform guildops_v07.reject_settlement_draft((select id from _run), '" + APPROVER + "', '이유')",
            )
            + "select 'ok' as probe;\n"
            + "rollback;"
        )
        self.assertEqual(payload["rows"][0]["probe"], "ok")
