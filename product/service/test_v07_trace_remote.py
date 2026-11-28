"""Migration 033: staff CSV labels rejected drafts as 반려됨, staff ledger CSV shows 길드 잔여,
members see neither a rejected draft nor the guild remainder. Runs for real against a database
with product/db/v07 applied (linked project, or GUILDOPS_V07_LOCAL_DSN). Every scenario rolls back.
Synthetic seed only: guild g-zeus, operator ...0001, approver ...0002, member ...0003.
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
POSTED_EVENT = "eeeeeeee-0005-4000-8000-000000000001"
REJECTED_EVENT = "eeeeeeee-0005-4000-8000-000000000002"


def _as(user: str) -> str:
    return f"reset role;\nset local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


def _scenario(body: str) -> dict:
    """run_linked_sql returns only the final statement's rows, so the probe must be the last select."""
    payload = run_linked_sql("begin;\n" + body + "\nrollback;")
    rows = payload.get("rows", []) if isinstance(payload, dict) else payload
    probe = rows[-1].get("probe") if rows else None
    if isinstance(probe, str):
        probe = json.loads(probe)
    return probe or {}


STAFF_PROBE = """
select jsonb_build_object(
  'staff_rejected_status', (select jsonb_agg(distinct e->>'status') from jsonb_array_elements(guildops_v07.export_rows('g-zeus', '""" + OPERATOR + """', 'splits', '7d')) e where e->>'boss' = 'synthetic-trace-rejected'),
  'staff_posted_status', (select jsonb_agg(distinct e->>'status') from jsonb_array_elements(guildops_v07.export_rows('g-zeus', '""" + OPERATOR + """', 'splits', '7d')) e where e->>'boss' = 'synthetic-trace-posted'),
  'staff_remainder_rows', (select count(*) from jsonb_array_elements(guildops_v07.export_rows('g-zeus', '""" + OPERATOR + """', 'ledger', '7d')) e where e->>'character' = '길드 잔여')
) as probe;
"""

MEMBER_PROBE = """
select jsonb_build_object(
  'member_remainder_rows', (select count(*) from jsonb_array_elements(guildops_v07.export_rows('g-zeus', '""" + MEMBER + """', 'ledger', '7d')) e where e->>'character' = '길드 잔여'),
  'member_rejected_rows', (select count(*) from jsonb_array_elements(guildops_v07.export_rows('g-zeus', '""" + MEMBER + """', 'splits', '7d')) e where e->>'boss' = 'synthetic-trace-rejected')
) as probe;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07TraceRemoteTest(unittest.TestCase):
    def test_export_status_and_remainder_visibility(self):
        arr = f"array['{ALPHA}', '{BRAVO}', '{CHARLIE}']::uuid[]"
        body = f"""
insert into guildops_v07.events (id, guild_id, boss, happened_at, content_kind) values
  ('{POSTED_EVENT}', '{GUILD}', 'synthetic-trace-posted', now(), 'boss'),
  ('{REJECTED_EVENT}', '{GUILD}', 'synthetic-trace-rejected', now(), 'boss');
"""
        for ev in (POSTED_EVENT, REJECTED_EVENT):
            body += (
                _as(OPERATOR)
                + f"select guildops_v07.set_roster('g-zeus', '{OPERATOR}', '{ev}', {arr});\n"
                + f"select guildops_v07.confirm_roster('g-zeus', '{OPERATOR}', '{ev}');\n"
                + f"select guildops_v07.create_split_draft('{ev}', 'equal_split', 301, '{OPERATOR}');\n"
            )
        body += _as(APPROVER)
        body += f"""
select guildops_v07.approve_settlement((select id from guildops_v07.settlement_runs where event_id = '{POSTED_EVENT}'), '{APPROVER}');
select guildops_v07.post_settlement((select id from guildops_v07.settlement_runs where event_id = '{POSTED_EVENT}'), 'trace-033-posted');
select guildops_v07.reject_settlement_draft((select id from guildops_v07.settlement_runs where event_id = '{REJECTED_EVENT}'), '{APPROVER}', 'synthetic reason');
"""
        staff = _scenario(body + _as(OPERATOR) + STAFF_PROBE)
        member = _scenario(body + _as(MEMBER) + MEMBER_PROBE)
        probe = {**staff, **member}
        self.assertEqual(probe.get("staff_rejected_status"), ["반려됨"])
        self.assertEqual(probe.get("staff_posted_status"), ["반영됨"])
        self.assertEqual(probe.get("staff_remainder_rows"), 1)
        self.assertEqual(probe.get("member_remainder_rows"), 0)
        self.assertEqual(probe.get("member_rejected_rows"), 0)


ZEUS_POWER_OPERATOR = "cccccccc-0001-4000-8000-000000000001"
ZEUS_GUILD_UUID = "bbbbbbbb-0001-4000-8000-000000000001"
BEFORE_EVENT = "eeeeeeee-0006-4000-8000-000000000001"
AFTER_EVENT = "eeeeeeee-0006-4000-8000-000000000002"


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07ApprovedRatioTest(unittest.TestCase):
    """034: an approved 70/30 reaches the sheet_formula split. Powers 500/300/200, budget 1000, all present:
    50/50 gives 375/325/300, 70/30 gives 406/318/275 (floor of budget * score / sum of scores)."""

    def test_approved_ratio_changes_the_next_sheet_formula_draft(self):
        arr = f"array['{ALPHA}', '{BRAVO}', '{CHARLIE}']::uuid[]"
        body = f"""
insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by) values
  ('{ZEUS_GUILD_UUID}', '{ALPHA}', 500, now(), 'manual', '{ZEUS_POWER_OPERATOR}'),
  ('{ZEUS_GUILD_UUID}', '{BRAVO}', 300, now(), 'manual', '{ZEUS_POWER_OPERATOR}'),
  ('{ZEUS_GUILD_UUID}', '{CHARLIE}', 200, now(), 'manual', '{ZEUS_POWER_OPERATOR}');
insert into guildops_v07.distribution_policy_versions (guild_id, version, method, origin, params, ratios, status, note, created_by, approved_by, approved_at) values
  ('{ZEUS_GUILD_UUID}', 1, 'sheet_formula', 'sheet', '{{"w_power": 0.5, "w_participation": 0.5}}',
   '[{{"key":"w1","role":"power","label":"합성 전투력 비율","value":0.5,"pct":50,"adjustable":true,"group":"weights"}},{{"key":"w2","role":"participation","label":"합성 참여 비율","value":0.5,"pct":50,"adjustable":true,"group":"weights"}}]',
   'approved', 'base', '{ZEUS_POWER_OPERATOR}', '{APPROVER}', now());
insert into guildops_v07.events (id, guild_id, boss, happened_at, content_kind) values
  ('{BEFORE_EVENT}', '{ZEUS_GUILD_UUID}', 'synthetic-before-ratio', now(), 'boss'),
  ('{AFTER_EVENT}', '{ZEUS_GUILD_UUID}', 'synthetic-after-ratio', now(), 'boss');
"""
        for ev in (BEFORE_EVENT, AFTER_EVENT):
            body += (
                _as(ZEUS_POWER_OPERATOR)
                + f"select guildops_v07.set_roster('g-zeus', '{ZEUS_POWER_OPERATOR}', '{ev}', {arr});\n"
                + f"select guildops_v07.confirm_roster('g-zeus', '{ZEUS_POWER_OPERATOR}', '{ev}');\n"
            )
        body += _as(ZEUS_POWER_OPERATOR) + f"select guildops_v07.create_split_draft('{BEFORE_EVENT}', 'sheet_formula', 1000, '{ZEUS_POWER_OPERATOR}');\n"
        body += _as(ZEUS_POWER_OPERATOR) + f"select guildops_v07.propose_distribution_version('g-zeus', '{ZEUS_POWER_OPERATOR}', 'trace 70/30', '[{{\"key\":\"w1\",\"pct\":70}},{{\"key\":\"w2\",\"pct\":30}}]'::jsonb);\n"
        # approve_distribution_version is security definer; the draft id is read as the owner, as the route does.
        body += (
            "reset role;\n"
            f"select set_config('app.user_id', '{APPROVER}', true);\n"
            f"select guildops_v07.approve_distribution_version('g-zeus', '{APPROVER}'::uuid, "
            f"(select id from guildops_v07.distribution_policy_versions where guild_id = '{ZEUS_GUILD_UUID}' and status = 'draft'));\n"
        )
        body += _as(ZEUS_POWER_OPERATOR) + f"select guildops_v07.create_split_draft('{AFTER_EVENT}', 'sheet_formula', 1000, '{ZEUS_POWER_OPERATOR}');\n"
        body += """
reset role;
select jsonb_build_object(
  'before', (select jsonb_agg(sl.amount_minor order by c.name) from guildops_v07.settlement_lines sl join guildops_v07.characters c on c.id = sl.character_id join guildops_v07.settlement_runs r on r.id = sl.run_id where r.event_id = '""" + BEFORE_EVENT + """'),
  'after', (select jsonb_agg(sl.amount_minor order by c.name) from guildops_v07.settlement_lines sl join guildops_v07.characters c on c.id = sl.character_id join guildops_v07.settlement_runs r on r.id = sl.run_id where r.event_id = '""" + AFTER_EVENT + """'),
  'w_power', (select params->>'w_power' from guildops_v07.guild_policies where guild_id = '""" + ZEUS_GUILD_UUID + """')
) as probe;
"""
        probe = _scenario(body)
        self.assertEqual(probe.get("before"), [375, 325, 300])
        self.assertEqual(probe.get("after"), [406, 318, 275])
        self.assertEqual(float(probe.get("w_power")), 0.7)


# Shapes from A's ratio cases (examples/ax-agent/ratio_cases/ratio_cases.json, PR #35): a zeus-like guild
# has two weights (power, participation) and formula multipliers; hit2-like and lordsnine-like guilds have
# multipliers only. A lifted multiplier (group factors, adjustable) must never be silently dropped by the
# SQL sheet split. Multipliers are not a sum-100 group: pct = value * 100, any value >= 0.
ZEUS_BASE_RATIOS = (
    '[{"key":"w1","role":"power","label":"합성 전투력 비율","value":0.5,"pct":50,"adjustable":true,"group":"weights"},'
    '{"key":"w2","role":"participation","label":"합성 참여 비율","value":0.5,"pct":50,"adjustable":true,"group":"weights"},'
    '{"key":"c1","role":"other","label":"합성 배수 c1","value":1.0,"pct":100,"adjustable":true,"group":"factors"}]'
)


def _ratio_setup(extra_sql: str = "") -> str:
    arr = f"array['{ALPHA}', '{BRAVO}', '{CHARLIE}']::uuid[]"
    return f"""
insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by) values
  ('{ZEUS_GUILD_UUID}', '{ALPHA}', 500, now(), 'manual', '{ZEUS_POWER_OPERATOR}'),
  ('{ZEUS_GUILD_UUID}', '{BRAVO}', 300, now(), 'manual', '{ZEUS_POWER_OPERATOR}'),
  ('{ZEUS_GUILD_UUID}', '{CHARLIE}', 200, now(), 'manual', '{ZEUS_POWER_OPERATOR}');
insert into guildops_v07.distribution_policy_versions (guild_id, version, method, origin, params, ratios, status, note, created_by, approved_by, approved_at) values
  ('{ZEUS_GUILD_UUID}', 1, 'sheet_formula', 'sheet', '{{"w_power": 0.5, "w_participation": 0.5}}', '{ZEUS_BASE_RATIOS}', 'approved', 'base', '{ZEUS_POWER_OPERATOR}', '{APPROVER}', now());
insert into guildops_v07.events (id, guild_id, boss, happened_at, content_kind) values
  ('{BEFORE_EVENT}', '{ZEUS_GUILD_UUID}', 'synthetic-ratio-draft', now(), 'boss');
""" + "".join(
        _as(ZEUS_POWER_OPERATOR)
        + f"select guildops_v07.set_roster('g-zeus', '{ZEUS_POWER_OPERATOR}', '{BEFORE_EVENT}', {arr});\n"
        + f"select guildops_v07.confirm_roster('g-zeus', '{ZEUS_POWER_OPERATOR}', '{BEFORE_EVENT}');\n"
        for _ in [0]
    ) + "reset role;\n" + extra_sql


def _capture(sql: str) -> str:
    """Run `sql` as the app role; the error text (or 'accepted') lands in a GUC so the probe can report it."""
    return (
        "do $$ begin\n"
        f"  begin\n    {sql}\n    perform set_config('trace.result', 'accepted', true);\n"
        "  exception when others then\n    perform set_config('trace.result', sqlerrm, true);\n  end;\n"
        "end $$;\n"
    )


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07RatioShapesTest(unittest.TestCase):
    def test_approved_multiplier_is_refused_by_the_sql_sheet_split(self):
        # The approved draft changes the multiplier c1 to 1.5. The SQL split knows only the two weights,
        # so it must refuse, not split with the old weights as if c1 were 1.
        body = _ratio_setup(
            f"insert into guildops_v07.distribution_policy_versions (guild_id, version, method, origin, params, ratios, status, note, created_by) values"
            f" ('{ZEUS_GUILD_UUID}', 2, 'sheet_formula', 'sheet', '{{}}',"
            f" '[{{\"key\":\"w1\",\"role\":\"power\",\"value\":0.5,\"pct\":50,\"adjustable\":true,\"group\":\"weights\"}},"
            f"{{\"key\":\"w2\",\"role\":\"participation\",\"value\":0.5,\"pct\":50,\"adjustable\":true,\"group\":\"weights\"}},"
            f"{{\"key\":\"c1\",\"role\":\"other\",\"value\":1.5,\"pct\":150,\"adjustable\":true,\"group\":\"factors\"}}]',"
            f" 'draft', 'multiplier 1.5', '{ZEUS_POWER_OPERATOR}');\n"
            "reset role;\n"
            f"select set_config('app.user_id', '{APPROVER}', true);\n"
            f"select guildops_v07.approve_distribution_version('g-zeus', '{APPROVER}'::uuid, "
            f"(select id from guildops_v07.distribution_policy_versions where guild_id = '{ZEUS_GUILD_UUID}' and status = 'draft'));\n"
        )
        body += _as(ZEUS_POWER_OPERATOR) + _capture(
            f"perform guildops_v07.create_split_draft('{BEFORE_EVENT}', 'sheet_formula', 1000, '{ZEUS_POWER_OPERATOR}');"
        )
        body += "reset role;\nselect jsonb_build_object('result', current_setting('trace.result', true)) as probe;\n"
        probe = _scenario(body)
        self.assertIn("ratio_needs_calc", probe.get("result", ""))

    def test_multiplier_can_be_proposed_and_the_sum_rule_is_for_weights_only(self):
        # A multiplier of 1.5 (pct 150) is a valid proposal next to the two weights that sum to 100.
        body = _ratio_setup()
        body += _as(ZEUS_POWER_OPERATOR) + _capture(
            f"perform guildops_v07.propose_distribution_version('g-zeus', '{ZEUS_POWER_OPERATOR}', 'multiplier 1.5', "
            "'[{\"key\":\"w1\",\"pct\":50},{\"key\":\"w2\",\"pct\":50},{\"key\":\"c1\",\"pct\":150}]'::jsonb);"
        )
        body += "reset role;\nselect jsonb_build_object('result', current_setting('trace.result', true)) as probe;\n"
        probe = _scenario(body)
        self.assertEqual(probe.get("result"), "accepted")

    def test_one_guild_approval_does_not_change_another_guilds_policy(self):
        # Zeus approves a 70/30 draft; the lordsnine policy row must stay exactly as it was.
        body = _ratio_setup(
            f"insert into guildops_v07.distribution_policy_versions (guild_id, version, method, origin, params, ratios, status, note, created_by) values"
            f" ('{ZEUS_GUILD_UUID}', 2, 'sheet_formula', 'sheet', '{{}}',"
            f" '[{{\"key\":\"w1\",\"role\":\"power\",\"value\":0.7,\"pct\":70,\"adjustable\":true,\"group\":\"weights\"}},"
            f"{{\"key\":\"w2\",\"role\":\"participation\",\"value\":0.3,\"pct\":30,\"adjustable\":true,\"group\":\"weights\"}},"
            f"{{\"key\":\"c1\",\"role\":\"other\",\"value\":1.0,\"pct\":100,\"adjustable\":true,\"group\":\"factors\"}}]',"
            f" 'draft', 'zeus only', '{ZEUS_POWER_OPERATOR}');\n"
        )
        body += "reset role;\n" + f"select set_config('app.user_id', '{APPROVER}', true);\n"
        body += (
            "select guildops_v07.approve_distribution_version('g-zeus', "
            f"'{APPROVER}'::uuid, (select id from guildops_v07.distribution_policy_versions where guild_id = '{ZEUS_GUILD_UUID}' and status = 'draft'));\n"
        )
        body += "reset role;\nselect jsonb_build_object('after', (select params::text from guildops_v07.guild_policies where guild_id = 'bbbbbbbb-0001-4000-8000-000000000002')) as probe;\n"
        probe = _scenario(body)
        # The lordsnine guild_policies row is seeded as {} and must stay {} after a zeus approval.
        self.assertEqual(probe.get("after"), "{}")

    def test_unapproved_draft_is_not_applied_to_the_sheet_split(self):
        body = _ratio_setup(
            f"insert into guildops_v07.distribution_policy_versions (guild_id, version, method, origin, params, ratios, status, note, created_by) values"
            f" ('{ZEUS_GUILD_UUID}', 2, 'sheet_formula', 'sheet', '{{}}',"
            f" '[{{\"key\":\"w1\",\"role\":\"power\",\"value\":0.7,\"pct\":70,\"adjustable\":true,\"group\":\"weights\"}},"
            f"{{\"key\":\"w2\",\"role\":\"participation\",\"value\":0.3,\"pct\":30,\"adjustable\":true,\"group\":\"weights\"}},"
            f"{{\"key\":\"c1\",\"role\":\"other\",\"value\":1.0,\"pct\":100,\"adjustable\":true,\"group\":\"factors\"}}]',"
            f" 'draft', 'not approved', '{ZEUS_POWER_OPERATOR}');\n"
        )
        body += _as(ZEUS_POWER_OPERATOR) + f"select guildops_v07.create_split_draft('{BEFORE_EVENT}', 'sheet_formula', 1000, '{ZEUS_POWER_OPERATOR}');\n"
        body += "reset role;\nselect jsonb_build_object('amounts', (select jsonb_agg(sl.amount_minor order by c.name) from guildops_v07.settlement_lines sl join guildops_v07.characters c on c.id = sl.character_id join guildops_v07.settlement_runs r on r.id = sl.run_id where r.event_id = '" + BEFORE_EVENT + "')) as probe;\n"
        probe = _scenario(body)
        self.assertEqual(probe.get("amounts"), [375, 325, 300])
