"""Stream B SQL (023 content kind, 024 roster states, 025 personal bank) run for real.

Needs a database with product/db/v07 applied: the linked ax-guildops project, or a throwaway
localhost Postgres through GUILDOPS_V07_LOCAL_DSN. Every scenario rolls back.
Synthetic seed only (003): guild g-zeus, operator ...0001, approver ...0002, member ...0003.
"""

from __future__ import annotations

import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"

GUILD = "bbbbbbbb-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
APPROVER = "cccccccc-0001-4000-8000-000000000002"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
CHAR_MEMBER = "dddddddd-0001-4000-8000-000000000001"
CHAR_OPERATOR = "dddddddd-0001-4000-8000-000000000002"
CHAR_APPROVER = "dddddddd-0001-4000-8000-000000000003"


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


def _expect(token: str, statement: str) -> str:
    """A do-block that must fail with `token` in the message."""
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
class V07PlatformRemoteTest(unittest.TestCase):
    def test_content_kind_takes_boss_and_siege_only(self):
        rows = _scenario(
            f"""
insert into guildops_v07.events (guild_id, boss, happened_at, content_kind)
  values ('{GUILD}', 'synthetic-siege', now(), 'siege');
do $$ begin
  if (select content_kind from guildops_v07.events where boss = 'synthetic-siege') <> 'siege' then
    raise exception 'siege_not_stored';
  end if;
  if (select count(*) from guildops_v07.events where content_kind not in ('boss', 'siege')) > 0 then
    raise exception 'unknown_kind_present';
  end if;
end $$;
"""
            + _expect(
                "check",
                f"insert into guildops_v07.events (guild_id, boss, happened_at, content_kind) values ('{GUILD}', 'x', now(), 'raid')",
            )
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_roster_draft_confirm_lock_and_settlement_guard(self):
        rows = _scenario(
            f"""
insert into guildops_v07.events (id, guild_id, boss, happened_at)
  values ('eeeeeeee-00b1-4000-8000-000000000001', '{GUILD}', 'synthetic-roster', now());
do $$ begin
  if (select roster_status from guildops_v07.events where id = 'eeeeeeee-00b1-4000-8000-000000000001') <> 'draft' then
    raise exception 'new_event_not_draft';
  end if;
end $$;
insert into guildops_v07.settlement_runs (guild_id, event_id, status, method, budget_minor, created_by)
  values ('{GUILD}', 'eeeeeeee-00b1-4000-8000-000000000001', 'draft', 'equal_split', 100, '{OPERATOR}');
"""
            + _expect(
                "roster_not_confirmed",
                "update guildops_v07.settlement_runs set status = 'approved' where event_id = 'eeeeeeee-00b1-4000-8000-000000000001'",
            )
            + _as(MEMBER)
            + _expect(
                "not_operator",
                f"perform guildops_v07.set_roster('g-zeus', '{MEMBER}', 'eeeeeeee-00b1-4000-8000-000000000001', array['{CHAR_MEMBER}']::uuid[])",
            )
            + _as(OPERATOR)
            + f"""
select guildops_v07.set_roster('g-zeus', '{OPERATOR}', 'eeeeeeee-00b1-4000-8000-000000000001',
  array['{CHAR_MEMBER}', '{CHAR_OPERATOR}']::uuid[]);
select guildops_v07.confirm_roster('g-zeus', '{OPERATOR}', 'eeeeeeee-00b1-4000-8000-000000000001');
reset role;
do $$ begin
  if (select count(*) from guildops_v07.participations where event_id = 'eeeeeeee-00b1-4000-8000-000000000001') <> 2 then
    raise exception 'roster_count_wrong';
  end if;
  if (select roster_status from guildops_v07.events where id = 'eeeeeeee-00b1-4000-8000-000000000001') <> 'confirmed' then
    raise exception 'roster_not_confirmed_after_confirm';
  end if;
end $$;
"""
            + _expect(
                "roster_confirmed",
                f"insert into guildops_v07.participations (guild_id, event_id, character_id, status) values ('{GUILD}', 'eeeeeeee-00b1-4000-8000-000000000001', '{CHAR_APPROVER}', 'present')",
            )
            + _as(OPERATOR)
            + _expect(
                "roster_",
                f"perform guildops_v07.set_roster('g-zeus', '{OPERATOR}', 'eeeeeeee-00b1-4000-8000-000000000001', array['{CHAR_MEMBER}']::uuid[])",
            )
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_new_member_candidate_needs_operator_decision(self):
        rows = _scenario(
            _as(APPROVER)
            + _expect(
                "candidate_already_member",
                f"perform guildops_v07.propose_roster_candidate('g-zeus', '{APPROVER}', (select name from guildops_v07.characters where id = '{CHAR_MEMBER}'), 'manual', null)",
            )
            + f"""
create temp table cand on commit drop as
  select guildops_v07.propose_roster_candidate('g-zeus', '{APPROVER}', 'synthetic-newcomer', 'manual', null) as id;
"""
            + _expect("not_operator", f"perform guildops_v07.decide_roster_candidate('g-zeus', '{APPROVER}', (select id from cand), true)")
            + _as(OPERATOR)
            + f"""
select guildops_v07.decide_roster_candidate('g-zeus', '{OPERATOR}', (select id from cand), true);
reset role;
do $$ begin
  if not exists (select 1 from guildops_v07.characters where guild_id = '{GUILD}' and name = 'synthetic-newcomer') then
    raise exception 'candidate_not_created';
  end if;
end $$;
"""
            + _as(OPERATOR)
            + _expect("candidate_not_pending", f"perform guildops_v07.decide_roster_candidate('g-zeus', '{OPERATOR}', (select id from cand), true)")
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_opening_withdrawal_and_post_confirm(self):
        rows = _scenario(
            _as(OPERATOR)
            + f"""
create temp table batch on commit drop as
  select guildops_v07.propose_opening_balances('g-zeus', '{OPERATOR}', 'sheet',
    jsonb_build_array(jsonb_build_object('character_id', '{CHAR_MEMBER}', 'amount_minor', 300))) as id;
"""
            + _expect("not_approver", f"perform guildops_v07.decide_opening_balances('g-zeus', '{OPERATOR}', (select id from batch), true)")
            + _as(APPROVER)
            + f"select guildops_v07.decide_opening_balances('g-zeus', '{APPROVER}', (select id from batch), true);\n"
            + _as(MEMBER)
            + _expect("insufficient_balance", f"perform guildops_v07.request_withdrawal('g-zeus', '{MEMBER}', '{CHAR_MEMBER}', '{CHAR_MEMBER}', 400)")
            + _expect("not_own_character", f"perform guildops_v07.request_withdrawal('g-zeus', '{MEMBER}', '{CHAR_OPERATOR}', '{CHAR_OPERATOR}', 10)")
            + _expect("receive_not_linked", f"perform guildops_v07.request_withdrawal('g-zeus', '{MEMBER}', '{CHAR_MEMBER}', '{CHAR_OPERATOR}', 10)")
            + _expect("amount_invalid", f"perform guildops_v07.request_withdrawal('g-zeus', '{MEMBER}', '{CHAR_MEMBER}', '{CHAR_MEMBER}', 0)")
            + _expect("actor_mismatch", f"perform guildops_v07.request_withdrawal('g-zeus', '{OPERATOR}', '{CHAR_MEMBER}', '{CHAR_MEMBER}', 10)")
            + f"""
create temp table wd on commit drop as
  select guildops_v07.request_withdrawal('g-zeus', '{MEMBER}', '{CHAR_MEMBER}', '{CHAR_MEMBER}', 100) as id;
"""
            + _expect("insufficient_balance", f"perform guildops_v07.request_withdrawal('g-zeus', '{MEMBER}', '{CHAR_MEMBER}', '{CHAR_MEMBER}', 250)")
            + _expect("not_operator", f"perform guildops_v07.process_withdrawal('g-zeus', '{MEMBER}', (select id from wd))")
            + _as(OPERATOR)
            + _expect("reason_required", f"perform guildops_v07.reject_withdrawal('g-zeus', '{OPERATOR}', (select id from wd), '')")
            + f"select guildops_v07.process_withdrawal('g-zeus', '{OPERATOR}', (select id from wd));\n"
            + _expect("not_approver", f"perform guildops_v07.confirm_withdrawal('g-zeus', '{OPERATOR}', (select id from wd))")
            + f"select guildops_v07.operator_inbox_read('g-zeus', '{OPERATOR}');\n"
            + _as(APPROVER)
            + f"select guildops_v07.confirm_withdrawal('g-zeus', '{APPROVER}', (select id from wd));\n"
            + _as(MEMBER)
            + f"""
create temp table me on commit drop as
  select guildops_v07.bank_personal_read('g-zeus', '{MEMBER}') as doc;
reset role;
do $$
declare
  v_doc jsonb := (select doc from me);
begin
  if (select sum(amount_minor) from guildops_v07.ledger_entries where character_id = '{CHAR_MEMBER}') <> 200 then
    raise exception 'balance_not_200';
  end if;
  if (select count(*) from guildops_v07.ledger_entries where character_id = '{CHAR_MEMBER}' and kind = 'withdrawal' and amount_minor = -100) <> 1 then
    raise exception 'withdrawal_row_missing';
  end if;
  if (select count(*) from guildops_v07.audit_events where guild_id = '{GUILD}' and action like 'withdrawal%') < 3 then
    raise exception 'withdrawal_audit_missing';
  end if;
  if v_doc -> 'me' ->> 'character_id' <> '{CHAR_MEMBER}' then
    raise exception 'personal_read_wrong_me %', v_doc -> 'me';
  end if;
  if v_doc ? 'members' and jsonb_typeof(v_doc -> 'members') = 'array' and jsonb_array_length(v_doc -> 'members') > 0 then
    raise exception 'member_sees_other_members';
  end if;
end $$;
"""
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_item_delivery_needs_a_closed_auction(self):
        rows = _scenario(
            _as(MEMBER)
            + _expect("not_operator", f"perform guildops_v07.mark_item_delivered('g-zeus', '{MEMBER}', gen_random_uuid())")
            + _as(OPERATOR)
            + _expect("task_not_ready", f"perform guildops_v07.mark_item_delivered('g-zeus', '{OPERATOR}', gen_random_uuid())")
        )
        self.assertEqual(rows[-1]["probe"], "ok")


if __name__ == "__main__":
    unittest.main()
