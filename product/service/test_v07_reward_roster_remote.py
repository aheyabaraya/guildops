"""040 reward_waits_roster run for real (QA 2026-11-30, F2).

A reward written before its roster keeps its terms on the event; the first set_roster returns them as the draft
to make; confirm_roster refuses a reward that is still waiting; approval stays with a different approver.
Needs a database with product/db/v07 001-040 applied: a throwaway localhost Postgres through
GUILDOPS_V07_LOCAL_DSN (or the linked ax-guildops project). Every scenario rolls back.
Synthetic seed only (003): guild g-zeus, operator ...0001, approver ...0002, member ...0003.
The app path over the same SQL is product/face/lib/data/reward-roster.live.test.mjs.
"""

from __future__ import annotations

import os
import unittest

from product.service.store import run_linked_sql
from product.service.test_v07_platform_remote import (
    APPROVER,
    CHAR_APPROVER,
    CHAR_MEMBER,
    CHAR_OPERATOR,
    GUILD,
    OPERATOR,
    _as,
    _expect,
    _scenario,
)

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
EVENT = "eeeeeeee-0f20-4000-8000-000000000001"


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07RewardRosterRemoteTest(unittest.TestCase):
    def test_terms_wait_then_become_the_draft_for_another_approver(self):
        rows = _scenario(
            _as(OPERATOR)
            + f"""
insert into guildops_v07.events (id, guild_id, boss, content_kind, happened_at, reward_terms)
  values ('{EVENT}', '{GUILD}', 'synthetic-waiting-reward', 'boss', now(),
          '{{"method": "equal_split", "budget_minor": 90}}'::jsonb);
"""
            + _expect("reward_awaits_roster", f"perform guildops_v07.confirm_roster('g-zeus', '{OPERATOR}', '{EVENT}')")
            + f"""
create temp table f2_drafts on commit drop as
  select guildops_v07.set_roster('g-zeus', '{OPERATOR}', '{EVENT}',
    array['{CHAR_MEMBER}', '{CHAR_OPERATOR}', '{CHAR_APPROVER}']::uuid[]) as drafts;
do $$ declare d jsonb; begin
  select drafts into d from f2_drafts;
  if jsonb_array_length(d) <> 1 or d->0->>'method' <> 'equal_split' or (d->0->>'budget_minor')::bigint <> 90
     or (d->0->>'from_terms')::boolean is not true then
    raise exception 'terms_not_returned %', d;
  end if;
end $$;
select guildops_v07.create_split_draft('{EVENT}', 'equal_split', 90, '{OPERATOR}', '{{}}'::jsonb);
do $$ declare d jsonb; begin
  -- A second roster save recalculates the draft; the terms are not offered again (no duplicate draft).
  d := guildops_v07.set_roster('g-zeus', '{OPERATOR}', '{EVENT}', array['{CHAR_MEMBER}', '{CHAR_OPERATOR}', '{CHAR_APPROVER}']::uuid[]);
  if jsonb_array_length(d) <> 1 or d->0 ? 'from_terms' then
    raise exception 'terms_offered_twice %', d;
  end if;
end $$;
select guildops_v07.create_split_draft('{EVENT}', 'equal_split', 90, '{OPERATOR}', '{{}}'::jsonb);
select guildops_v07.confirm_roster('g-zeus', '{OPERATOR}', '{EVENT}');
"""
            + _expect(
                "approver_must_differ",
                f"perform guildops_v07.approve_settlement((select id from guildops_v07.settlement_runs where event_id = '{EVENT}'), '{OPERATOR}')",
            )
            + _as(APPROVER)
            + f"""
select guildops_v07.approve_settlement((select id from guildops_v07.settlement_runs where event_id = '{EVENT}'), '{APPROVER}');
select guildops_v07.post_settlement((select id from guildops_v07.settlement_runs where event_id = '{EVENT}'), 'f2-{EVENT}');
reset role;
do $$ begin
  if (select count(*) from guildops_v07.ledger_entries le join guildops_v07.settlement_runs sr on sr.id = le.run_id
      where sr.event_id = '{EVENT}' and le.kind = 'credit' and le.amount_minor = 30) <> 3 then
    raise exception 'ledger_wrong';
  end if;
end $$;
"""
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_terms_refuse_methods_that_need_people(self):
        rows = _scenario(
            _expect(
                "events_reward_terms_check",
                f"""insert into guildops_v07.events (guild_id, boss, content_kind, happened_at, reward_terms)
  values ('{GUILD}', 'x', 'boss', now(), '{{"method": "sheet_formula", "budget_minor": 9}}'::jsonb)""",
            )
            + _expect(
                "events_reward_terms_check",
                f"""insert into guildops_v07.events (guild_id, boss, content_kind, happened_at, reward_terms)
  values ('{GUILD}', 'x', 'boss', now(), '{{"method": "equal_split", "budget_minor": "1.5"}}'::jsonb)""",
            )
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_roster_only_event_still_confirms(self):
        rows = _scenario(
            _as(OPERATOR)
            + f"""
insert into guildops_v07.events (id, guild_id, boss, content_kind, happened_at)
  values ('{EVENT}', '{GUILD}', 'synthetic-roster-only', 'siege', now());
do $$ declare d jsonb; begin
  d := guildops_v07.set_roster('g-zeus', '{OPERATOR}', '{EVENT}', array['{CHAR_MEMBER}']::uuid[]);
  if d <> '[]'::jsonb then raise exception 'roster_only_made_draft %', d; end if;
end $$;
select guildops_v07.confirm_roster('g-zeus', '{OPERATOR}', '{EVENT}');
"""
        )
        self.assertEqual(rows[-1]["probe"], "ok")


if __name__ == "__main__":
    unittest.main()
