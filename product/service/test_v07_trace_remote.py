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
