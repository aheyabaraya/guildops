"""043 ratio_in_reward_drafts run for real (QA 2026-11-30 run 4, G3). Synthetic seed only; each scenario rolls back.

An approved 참여 60% / 전투력 40% (template weights, 041) must drive the next 참여·전투력 비율 reward draft. Bad cases:
the approved ratio ignored (shares equal), the remainder given to a member, a draft without its ratio version, a
missing combat power counted as 0, a draft made without approved weights, a member reading a draft's basis.
Expected amounts are worked out by hand from the inputs, not by calling the split.
Needs product/db/v07 001-043 on a throwaway localhost Postgres (GUILDOPS_V07_LOCAL_DSN) or the linked ax-guildops.
The app path over the same SQL is product/face/lib/data/ratio-reward.live.test.mjs.
"""

from __future__ import annotations

import json
import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
GUILD = "bbbbbbbb-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
APPROVER = "cccccccc-0001-4000-8000-000000000002"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
ALPHA = "dddddddd-0001-4000-8000-000000000001"
BRAVO = "dddddddd-0001-4000-8000-000000000002"
CHARLIE = "dddddddd-0001-4000-8000-000000000003"
EVENT = "eeeeeeee-0f43-4000-8000-000000000001"


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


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


def _setup(powers: dict | None = None, weights: tuple[int, int] | None = (60, 40)) -> str:
    """Clean g-zeus ratio state, synthetic powers, an event with all three present, and (optionally) approved weights."""
    powers = {ALPHA: 100, BRAVO: 200, CHARLIE: 300} if powers is None else powers
    sql = _su() + (
        f"delete from guildops_v07.distribution_policy_versions where guild_id = '{GUILD}';\n"
        f"delete from guildops_v07.guild_policies where guild_id = '{GUILD}';\n"
        f"delete from guildops_v07.combat_power_snapshots where guild_id = '{GUILD}';\n"
        f"insert into guildops_v07.events (id, guild_id, boss, content_kind, happened_at) values ('{EVENT}', '{GUILD}', 'synthetic-ratio-reward', 'boss', now());\n"
    )
    for cid in (ALPHA, BRAVO, CHARLIE):
        sql += f"insert into guildops_v07.participations (guild_id, event_id, character_id, status) values ('{GUILD}', '{EVENT}', '{cid}', 'present');\n"
    for cid, value in powers.items():
        sql += (
            "insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)"
            f" values ('{GUILD}', '{cid}', {value}, now(), 'manual', '{OPERATOR}');\n"
        )
    if weights:
        w1, w2 = weights
        sql += (
            _as(OPERATOR)
            + f"select guildops_v07.propose_ratio_draft('g-zeus', '{OPERATOR}', '', 'sheet_formula', "
            f"'[{{\"key\":\"w1\",\"pct\":{w1}}},{{\"key\":\"w2\",\"pct\":{w2}}}]'::jsonb, null);\n"
            + _as(APPROVER)
            + f"select guildops_v07.approve_distribution_version('g-zeus', '{APPROVER}', "
            f"(guildops_v07.distribution_policy_read('g-zeus', '{APPROVER}') -> 'draft' ->> 'id')::bigint);\n"
        )
    return sql


def _lines() -> str:
    return _su() + (
        "select sr.method, sr.params, sr.remainder_minor as rem,"
        " (select jsonb_agg(jsonb_build_array(l.character_id, l.amount_minor) order by l.character_id) from guildops_v07.settlement_lines l"
        "   where l.run_id = sr.id and l.kind = 'credit') as credits,"
        " (select jsonb_agg(jsonb_build_array(l.character_id, l.amount_minor)) from guildops_v07.settlement_lines l"
        "   where l.run_id = sr.id and l.kind = 'remainder') as remainder"
        f" from guildops_v07.settlement_runs sr where sr.event_id = '{EVENT}';\n"
    )


def _j(value):
    return json.loads(value) if isinstance(value, str) else value


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07RatioRewardRemoteTest(unittest.TestCase):
    def test_an_approved_ratio_splits_the_draft_by_its_weights_and_records_the_version(self):
        rows = _scenario(
            _setup()
            + _as(MEMBER)
            + _expect("not_operator", f"perform guildops_v07.create_ratio_draft('{EVENT}', 1000, '{MEMBER}')")
            + _as(OPERATOR)
            + _expect("author_mismatch", f"perform guildops_v07.create_ratio_draft('{EVENT}', 1000, '{APPROVER}')")
            + f"select guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}') as r;\n"
            + _lines()
        )
        run = rows[-1]
        # By hand: 60% of 1000 = 600 equally by 3 -> 200; 40% = 400 by 100:200:300 of 600 -> 66.67, 133.33, 200.
        # Floors 266, 333, 400; 1000 - 999 = 1 is the guild's line (character null), not a member's.
        self.assertEqual(_j(run["credits"]), [[ALPHA, 266], [BRAVO, 333], [CHARLIE, 400]])
        self.assertEqual(_j(run["remainder"]), [[None, 1]])
        self.assertEqual(int(run["rem"]), 1)
        params = _j(run["params"])
        self.assertEqual(
            {k: params[k] for k in ("source", "ratio_version", "w_participation_pct", "w_power_pct")},
            {"source": "ratio", "ratio_version": 1, "w_participation_pct": 60, "w_power_pct": 40},
        )

    def test_the_draft_posts_through_a_different_approver_and_members_read_only_posted_bases(self):
        rows = _scenario(
            _setup()
            + _as(OPERATOR)
            + f"select guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}');\n"
            + _as(MEMBER)
            + f"create temp table g3_member_before on commit drop as select guildops_v07.settlement_run_basis('g-zeus', '{MEMBER}',"
            f" array(select id from guildops_v07.settlement_runs where event_id = '{EVENT}')) as b;\n"
            + _su() + "grant select on g3_member_before to guildops_app;\n"
            + _as(OPERATOR)
            + f"select guildops_v07.confirm_roster('g-zeus', '{OPERATOR}', '{EVENT}');\n"
            + _expect("approver_must_differ",
                      f"perform guildops_v07.approve_settlement((select id from guildops_v07.settlement_runs where event_id = '{EVENT}'), '{OPERATOR}')")
            + _as(APPROVER)
            + f"select guildops_v07.approve_settlement((select id from guildops_v07.settlement_runs where event_id = '{EVENT}'), '{APPROVER}');\n"
            + f"select guildops_v07.post_settlement((select id from guildops_v07.settlement_runs where event_id = '{EVENT}'), 'g3-{EVENT}');\n"
            + _su()
            + f"create temp table g3_run on commit drop as select id from guildops_v07.settlement_runs where event_id = '{EVENT}';\n"
            + "grant select on g3_run to guildops_app;\n"
            + _as(MEMBER)
            + "select (select b from g3_member_before) as before,"
            f" guildops_v07.settlement_run_basis('g-zeus', '{MEMBER}', array(select id from g3_run)) as after,"
            f" (select coalesce(sum(le.amount_minor), 0) from guildops_v07.ledger_entries le where le.run_id = (select id from g3_run)"
            f"   and le.character_id = '{ALPHA}') as alpha_share;\n"
        )
        last = rows[-1]
        self.assertEqual(_j(last["before"]), [], "a member does not read a draft's basis")
        after = _j(last["after"])
        self.assertEqual(len(after), 1)
        self.assertEqual((after[0]["method"], after[0]["source"], after[0]["ratio_version"]), ("sheet_formula", "ratio", 1))
        self.assertEqual(int(last["alpha_share"]), 266)

    def test_missing_combat_power_is_never_zero_and_the_reward_waits(self):
        rows = _scenario(
            _setup(powers={ALPHA: 100, CHARLIE: 300})
            + _as(OPERATOR)
            + f"create temp table g3_out on commit drop as select guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}') as r;\n"
            + _expect("reward_awaits_roster", f"perform guildops_v07.confirm_roster('g-zeus', '{OPERATOR}', '{EVENT}')")
            + _su()
            + f"insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)"
            f" values ('{GUILD}', '{BRAVO}', 0, now(), 'manual', '{OPERATOR}');\n"
            + _as(OPERATOR)
            + f"create temp table g3_zero on commit drop as select guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}') as r;\n"
            + _su()
            + "select (select r from g3_out) as out, (select r from g3_zero) as zero,"
            f" (select reward_terms from guildops_v07.events where id = '{EVENT}') as terms,"
            f" (select count(*) from guildops_v07.settlement_runs where event_id = '{EVENT}') as runs;\n"
        )
        last = rows[-1]
        out = _j(last["out"])
        self.assertEqual(out["status"], "unresolved")
        self.assertEqual(out["reason"], "missing_power")
        self.assertEqual([m["character_id"] for m in out["missing"]], [BRAVO])
        self.assertEqual(_j(last["zero"])["status"], "unresolved", "a 0 power is missing too")
        self.assertEqual(int(last["runs"]), 0, "no draft with a 0 in its place")
        self.assertEqual(_j(last["terms"]), {"method": "ratio_weights", "budget_minor": 1000})

    def test_power_added_then_roster_save_returns_the_waiting_terms(self):
        rows = _scenario(
            _setup(powers={ALPHA: 100, CHARLIE: 300})
            + _as(OPERATOR)
            + f"select guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}');\n"
            + f"select guildops_v07.set_roster('g-zeus', '{OPERATOR}', '{EVENT}', array['{ALPHA}', '{BRAVO}', '{CHARLIE}']::uuid[]) as drafts;\n"
        )
        drafts = _j(rows[-1]["drafts"])
        self.assertEqual(drafts, [{"method": "ratio_weights", "budget_minor": 1000, "from_terms": True}])

    def test_no_approved_weights_no_ratio_draft(self):
        rows = _scenario(
            _setup(weights=None)
            + _as(OPERATOR)
            + _expect("not_template_weights", f"perform guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}')")
            # An approved 전투력 (no weights) is not a weights version either.
            + f"select guildops_v07.propose_ratio_draft('g-zeus', '{OPERATOR}', '', 'combat_power', '[]'::jsonb, null);\n"
            + _as(APPROVER)
            + f"select guildops_v07.approve_distribution_version('g-zeus', '{APPROVER}', "
            f"(guildops_v07.distribution_policy_read('g-zeus', '{APPROVER}') -> 'draft' ->> 'id')::bigint);\n"
            + _as(OPERATOR)
            + _expect("not_template_weights", f"perform guildops_v07.create_ratio_draft('{EVENT}', 1000, '{OPERATOR}')")
            + _su()
            + f"select count(*) as runs from guildops_v07.settlement_runs where event_id = '{EVENT}';\n"
        )
        self.assertEqual(int(rows[-1]["runs"]), 0)

    def test_equal_split_stays_equal_with_weights_approved(self):
        rows = _scenario(
            _setup()
            + _as(OPERATOR)
            + f"select guildops_v07.create_split_draft('{EVENT}', 'equal_split', 1000, '{OPERATOR}', '{{}}'::jsonb);\n"
            + _lines()
        )
        run = rows[-1]
        self.assertEqual(run["method"], "equal_split")
        self.assertEqual([a for _, a in _j(run["credits"])], [333, 333, 333])
        self.assertEqual(_j(run["remainder"]), [[None, 1]])
        self.assertNotIn("source", _j(run["params"]))

    def test_split_weighted_pools_bad_inputs(self):
        rows = _scenario(
            _as(OPERATOR)
            + _expect("missing_power", "perform * from guildops_v07.split_weighted_pools(1000, 60, 40, array[100, null, 300]::bigint[])")
            + _expect("missing_power", "perform * from guildops_v07.split_weighted_pools(1000, 60, 40, array[100, 0, 300]::bigint[])")
            + _expect("pct_not_100", "perform * from guildops_v07.split_weighted_pools(1000, 60, 30, array[100]::bigint[])")
            + _expect("participants_required", "perform * from guildops_v07.split_weighted_pools(1000, 60, 40, array[]::bigint[])")
            # 참여 100 / 전투력 0 needs no power: 100 / 3 = 33 each, 1 left.
            + "select jsonb_agg(s.share_minor order by s.idx) as shares, max(s.remainder_minor) as rem"
            " from guildops_v07.split_weighted_pools(100, 100, 0, array[null, null, null]::bigint[]) s;\n"
        )
        self.assertEqual(_j(rows[-1]["shares"]), [33, 33, 33])
        self.assertEqual(int(rows[-1]["rem"]), 1)


if __name__ == "__main__":
    unittest.main()
