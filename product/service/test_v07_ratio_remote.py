"""Distribution policy versions (029b) run for real, shaped by A's ratio-key contract. Synthetic seed only.

Each scenario seeds one approved synthetic version as the superuser, then rolls back.
Bad cases: a sum of 99, a fixed ratio changed, 150%, a member proposing, a second draft, approval
without a different approver, an operator approving, a member reading source cells or drafts.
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

SEED_DOC = (
    "'[{\"key\":\"w1\",\"role\":\"power\",\"label\":\"합성 전투력 비율\",\"pct\":50,\"adjustable\":true,"
    "\"source\":{\"kind\":\"input_cell\",\"tab_index\":1,\"cell\":\"B2\"}},"
    "{\"key\":\"w2\",\"role\":\"participation\",\"label\":\"합성 참여 비율\",\"pct\":50,\"adjustable\":true,"
    "\"source\":{\"kind\":\"input_cell\",\"tab_index\":1,\"cell\":\"B3\"}},"
    "{\"key\":\"c1\",\"role\":\"other\",\"label\":\"\",\"pct\":null,\"adjustable\":false,"
    "\"source\":{\"kind\":\"formula_literal\",\"tab_index\":1,\"cell\":\"G7\"}}]'"
)


def _seed() -> str:
    return (
        "reset role;\n"
        f"insert into guildops_v07.distribution_policy_versions (guild_id, version, method, origin, params, ratios, status, created_by, approved_by, approved_at)"
        f" values ('{GUILD}', 1, 'sheet_formula', 'sheet', '{{\"w_power\":0.5,\"w_participation\":0.5}}', {SEED_DOC}, 'approved', '{OPERATOR}', '{APPROVER}', now());\n"
    )


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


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
class V07RatioRemoteTest(unittest.TestCase):
    def test_only_adjustable_ratios_move_and_they_must_sum_to_100(self):
        rows = _scenario(
            _seed()
            + _as(MEMBER)
            + _expect("not_operator", f"perform guildops_v07.propose_distribution_version('g-zeus', '{MEMBER}', '', '[{{\"key\":\"w1\",\"pct\":60}}]'::jsonb)")
            + _as(OPERATOR)
            + _expect("pct_not_100", f"perform guildops_v07.propose_distribution_version('g-zeus', '{OPERATOR}', '', '[{{\"key\":\"w1\",\"pct\":49}}]'::jsonb)")
            + _expect("not_adjustable", f"perform guildops_v07.propose_distribution_version('g-zeus', '{OPERATOR}', '', '[{{\"key\":\"c1\",\"pct\":10}}]'::jsonb)")
            + _expect("bad_percent", f"perform guildops_v07.propose_distribution_version('g-zeus', '{OPERATOR}', '', '[{{\"key\":\"w1\",\"pct\":150}}]'::jsonb)")
            + f"select guildops_v07.propose_distribution_version('g-zeus', '{OPERATOR}', '합성 메모', '[{{\"key\":\"w1\",\"pct\":60}},{{\"key\":\"w2\",\"pct\":40}}]'::jsonb);\n"
            + _expect("draft_exists", f"perform guildops_v07.propose_distribution_version('g-zeus', '{OPERATOR}', '', '[{{\"key\":\"w1\",\"pct\":70}},{{\"key\":\"w2\",\"pct\":30}}]'::jsonb)")
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_a_draft_applies_only_after_a_different_approver_approves(self):
        rows = _scenario(
            _seed()
            + _as(OPERATOR)
            + f"select guildops_v07.propose_distribution_version('g-zeus', '{OPERATOR}', '', '[{{\"key\":\"w1\",\"pct\":60}},{{\"key\":\"w2\",\"pct\":40}}]'::jsonb);\n"
            + "reset role;\n"
            + "create temp table d on commit drop as select id from guildops_v07.distribution_policy_versions where guild_id = 'bbbbbbbb-0001-4000-8000-000000000001' and status = 'draft';\n"
            + "grant select on d to guildops_app;\n"
            + _as(OPERATOR)
            + _expect("not_approver", "perform guildops_v07.approve_distribution_version('g-zeus', '" + OPERATOR + "', (select id from d))")
            + "reset role;\n"
            + _as(APPROVER)
            + "select guildops_v07.approve_distribution_version('g-zeus', '" + APPROVER + "', (select id from d));\n"
            + "reset role;\n"
            + "do $$ begin if (select count(*) from guildops_v07.distribution_policy_versions where guild_id = 'bbbbbbbb-0001-4000-8000-000000000001' and status = 'approved' and version = 2) <> 1 then raise exception 'not_approved'; end if; end $$;\n"
            + "do $$ begin if (select count(*) from guildops_v07.distribution_policy_versions where guild_id = 'bbbbbbbb-0001-4000-8000-000000000001' and status = 'superseded' and version = 1) <> 1 then raise exception 'old_not_kept'; end if; end $$;\n"
            + "do $$ begin if (select split_method from guildops_v07.guild_policies where guild_id = 'bbbbbbbb-0001-4000-8000-000000000001') <> 'sheet_formula' then raise exception 'mirror_wrong'; end if; end $$;\n"
            + "do $$ begin if (select count(*) from guildops_v07.audit_events where guild_id = 'bbbbbbbb-0001-4000-8000-000000000001' and action = 'ratio_approved') < 1 then raise exception 'no_audit'; end if; end $$;\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_a_fixed_row_with_a_pct_is_not_counted_in_the_sum(self):
        rows = _scenario(
            _seed()
            + "update guildops_v07.distribution_policy_versions set ratios = jsonb_set(ratios, '{2,pct}', '10') where guild_id = 'bbbbbbbb-0001-4000-8000-000000000001';\n"
            + _as(OPERATOR)
            + "select guildops_v07.propose_distribution_version('g-zeus', '" + OPERATOR + "', '', '[{\"key\":\"w1\",\"pct\":60},{\"key\":\"w2\",\"pct\":40}]'::jsonb);\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_a_member_cannot_approve_and_the_sheet_default_is_for_staff(self):
        rows = _scenario(
            _seed()
            + _as(OPERATOR)
            + f"select guildops_v07.propose_distribution_version('g-zeus', '{OPERATOR}', '', '[{{\"key\":\"w1\",\"pct\":60}},{{\"key\":\"w2\",\"pct\":40}}]'::jsonb);\n"
            + "reset role;\n"
            + "create temp table d2 on commit drop as select id from guildops_v07.distribution_policy_versions where guild_id = 'bbbbbbbb-0001-4000-8000-000000000001' and status = 'draft';\n"
            + "grant select on d2 to guildops_app;\n"
            + _as(MEMBER)
            + _expect("not_approver", "perform guildops_v07.approve_distribution_version('g-zeus', '" + MEMBER + "', (select id from d2))")
            + _as(OPERATOR)
            + "do $$ declare v jsonb; begin v := guildops_v07.distribution_policy_read('g-zeus', '" + OPERATOR + "'); "
            + "if (v -> 'sheet_default' ->> 'version')::int <> 1 then raise exception 'sheet_default_missing'; end if; end $$;\n"
            + _as(MEMBER)
            + "do $$ declare v jsonb; begin v := guildops_v07.distribution_policy_read('g-zeus', '" + MEMBER + "'); "
            + "if v -> 'sheet_default' <> 'null'::jsonb then raise exception 'member_sees_sheet_default'; end if; end $$;\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_a_member_reads_no_source_cells_and_no_draft_or_history(self):
        rows = _scenario(
            _seed()
            + _as(MEMBER)
            + "do $$ declare v jsonb; begin v := guildops_v07.distribution_policy_read('g-zeus', '" + MEMBER + "'); "
            + "if v -> 'approved' -> 'ratios' -> 0 ? 'source' then raise exception 'member_sees_source'; end if; "
            + "if v -> 'draft' <> 'null'::jsonb or v -> 'history' <> 'null'::jsonb then raise exception 'member_sees_draft_or_history'; end if; "
            + "if (v -> 'approved' ->> 'version')::int <> 1 then raise exception 'member_wrong_version'; end if; end $$;\n"
            + _as(OPERATOR)
            + "do $$ declare v jsonb; begin v := guildops_v07.distribution_policy_read('g-zeus', '" + OPERATOR + "'); "
            + "if not (v -> 'approved' -> 'ratios' -> 0 ? 'source') then raise exception 'staff_misses_source'; end if; "
            + "if v -> 'history' = 'null'::jsonb then raise exception 'staff_misses_history'; end if; end $$;\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")


if __name__ == "__main__":
    unittest.main()
