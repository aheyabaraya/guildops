"""Live split-function tests against guildops_v07. Skipped unless GUILDOPS_V07_LIVE=1."""

from __future__ import annotations

import json
import os
import subprocess
import unittest
from pathlib import Path

from product.service.store import ROOT, run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
VECTORS = ROOT / "product" / "face" / "lib" / "data" / "splits-vectors.mjs"

EVENT = "eeeeeeee-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
APPROVER = "cccccccc-0001-4000-8000-000000000002"


def _run(sql: str) -> dict:
    return run_linked_sql(sql)


def _catch(inner: str, token: str) -> str:
    return f"""
begin;
do $$
begin
  {inner}
  raise exception '{token}_accepted';
exception
  when others then
    if sqlerrm not like '%{token}%' then
      raise;
    end if;
end $$;
rollback;
"""


EQUAL_SQL = f"""
begin;
do $$
declare
  v_run uuid;
  v_each bigint;
  v_rem bigint;
  v_credits int;
  v_rest bigint;
begin
  select each_minor, remainder_minor into v_each, v_rem
  from guildops_v07.split_equal(100, 3);
  if v_each <> 33 or v_rem <> 1 then
    raise exception 'equal_split_mismatch % %', v_each, v_rem;
  end if;
  select guildops_v07.create_split_draft(
    '{EVENT}'::uuid,
    'equal_split',
    100,
    '{OPERATOR}'::uuid
  ) into v_run;
  if exists (
    select 1 from guildops_v07.settlement_lines
    where run_id = v_run and amount_minor = 34
  ) then
    raise exception 'remainder_dumped';
  end if;
  select count(*) into v_credits
  from guildops_v07.settlement_lines
  where run_id = v_run and kind = 'credit' and amount_minor = 33;
  if v_credits <> 3 then
    raise exception 'equal_credits_mismatch';
  end if;
  select amount_minor into v_rest
  from guildops_v07.settlement_lines
  where run_id = v_run and kind = 'remainder';
  if v_rest <> 1 then
    raise exception 'equal_remainder_mismatch';
  end if;
end $$;
rollback;
"""

UNKNOWN_FORMULA_SQL = f"""
begin;
do $$
declare
  before int;
  after int;
begin
  select count(*) into before from guildops_v07.settlement_lines;
  begin
    perform * from guildops_v07.split_sheet_formula(
      100,
      '{{"formula":"legacy-v2"}}'::jsonb,
      '[{{"participation":1,"power":100}}]'::jsonb
    );
    raise exception 'formula_unresolved_accepted';
  exception
    when others then
      if sqlerrm not like '%formula_unresolved%' then
        raise;
      end if;
  end;
  begin
    perform guildops_v07.create_split_draft(
      '{EVENT}'::uuid,
      'sheet_formula',
      100,
      '{OPERATOR}'::uuid,
      '{{"formula":"legacy-v2"}}'::jsonb
    );
    raise exception 'formula_unresolved_draft_accepted';
  exception
    when others then
      if sqlerrm not like '%formula_unresolved%' then
        raise;
      end if;
  end;
  select count(*) into after from guildops_v07.settlement_lines;
  if after <> before then
    raise exception 'formula_unresolved_wrote_lines';
  end if;
end $$;
rollback;
"""

POST_TWICE_SQL = f"""
begin;
do $$
declare
  v_run uuid;
  n1 bigint;
  n2 bigint;
  n_rows bigint;
begin
  select guildops_v07.create_split_draft(
    '{EVENT}'::uuid,
    'equal_split',
    100,
    '{OPERATOR}'::uuid
  ) into v_run;
  perform guildops_v07.approve_settlement(v_run, '{APPROVER}'::uuid);
  n1 := guildops_v07.post_settlement(v_run, 'synthetic-idem-1');
  n2 := guildops_v07.post_settlement(v_run, 'synthetic-idem-1');
  if n1 <> n2 then
    raise exception 'post_count_mismatch';
  end if;
  select count(*) into n_rows
  from guildops_v07.ledger_entries
  where run_id = v_run;
  if n_rows <> n1 then
    raise exception 'ledger_row_mismatch';
  end if;
  if n_rows <> 4 then
    raise exception 'ledger_expected_four %', n_rows;
  end if;
end $$;
rollback;
"""

POST_BEFORE_SQL = f"""
begin;
do $$
declare
  v_run uuid;
begin
  select guildops_v07.create_split_draft(
    '{EVENT}'::uuid,
    'equal_split',
    100,
    '{OPERATOR}'::uuid
  ) into v_run;
  perform guildops_v07.post_settlement(v_run, 'synthetic-idem-early');
  raise exception 'settlement_not_approved_accepted';
exception
  when others then
    if sqlerrm not like '%settlement_not_approved%' then
      raise;
    end if;
end $$;
rollback;
"""

AUTHOR_APPROVE_SQL = f"""
begin;
do $$
declare
  v_run uuid;
begin
  select guildops_v07.create_split_draft(
    '{EVENT}'::uuid,
    'equal_split',
    100,
    '{OPERATOR}'::uuid
  ) into v_run;
  perform guildops_v07.approve_settlement(v_run, '{OPERATOR}'::uuid);
  raise exception 'approver_must_differ_accepted';
exception
  when others then
    if sqlerrm not like '%approver_must_differ%' then
      raise;
    end if;
end $$;
rollback;
"""

PARITY_SQL = """
begin;
select 'equal' as kind, each_minor as a, remainder_minor as b, 0 as c
from guildops_v07.split_equal(100, 3)
union all
select 'power', share_minor, remainder_minor, idx
from guildops_v07.split_by_power(100, array[10, 20, 30]::bigint[])
union all
select 'custom', share_minor, remainder_minor, idx
from guildops_v07.split_custom_pct(100, array[40, 40, 20]::numeric[])
union all
select 'sheet', share_minor, remainder_minor, idx
from guildops_v07.split_sheet_formula(
  100,
  '{"w_participation":0.5,"w_power":0.5}'::jsonb,
  '[{"participation":1,"power":100},{"participation":1,"power":300}]'::jsonb
);
rollback;
"""


def _rows(payload) -> list:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        rows = payload.get("rows")
        if isinstance(rows, list):
            return rows
    return []


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07SplitsRemoteTest(unittest.TestCase):
    def test_equal_100_among_3_leaves_guild_remainder_1(self):
        _run(EQUAL_SQL)

    def test_power_split_with_missing_power_fails(self):
        _run(
            _catch(
                "perform * from guildops_v07.split_by_power(100, array[10, null, 20]::bigint[]);",
                "missing_power",
            )
        )

    def test_custom_pct_summing_99_fails(self):
        _run(
            _catch(
                "perform * from guildops_v07.split_custom_pct(100, array[40, 40, 19]::numeric[]);",
                "pct_not_100",
            )
        )

    def test_unknown_sheet_formula_writes_no_lines(self):
        _run(UNKNOWN_FORMULA_SQL)

    def test_author_cannot_approve_own_draft(self):
        _run(AUTHOR_APPROVE_SQL)

    def test_post_twice_with_same_key_writes_one_ledger_set(self):
        _run(POST_TWICE_SQL)

    def test_post_before_approve_is_refused(self):
        _run(POST_BEFORE_SQL)

    def test_js_and_sql_give_the_same_numbers(self):
        result = subprocess.run(
            ["node", str(VECTORS)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        js = json.loads(result.stdout)
        rows = _rows(_run(PARITY_SQL))
        by_kind: dict[str, list] = {}
        for row in rows:
            by_kind.setdefault(str(row["kind"]), []).append(row)
        self.assertEqual(int(by_kind["equal"][0]["a"]), js["equal"]["each"])
        self.assertEqual(int(by_kind["equal"][0]["b"]), js["equal"]["remainder"])
        power_shares = [int(row["a"]) for row in sorted(by_kind["power"], key=lambda r: int(r["c"]))]
        self.assertEqual(power_shares, js["power"]["shares"])
        self.assertEqual(int(by_kind["power"][0]["b"]), js["power"]["remainder"])
        custom_shares = [int(row["a"]) for row in sorted(by_kind["custom"], key=lambda r: int(r["c"]))]
        self.assertEqual(custom_shares, js["custom"]["shares"])
        sheet_shares = [int(row["a"]) for row in sorted(by_kind["sheet"], key=lambda r: int(r["c"]))]
        self.assertEqual(sheet_shares, js["sheet"]["shares"])
        self.assertEqual(int(by_kind["sheet"][0]["b"]), js["sheet"]["remainder"])


if __name__ == "__main__":
    unittest.main()


APP_ROLE_DRAFT_SQL = f"""
begin;
create temp table draft_probe (who text, outcome text) on commit drop;
grant insert, select on draft_probe to guildops_app;
set local role guildops_app;
select set_config('app.user_id', '{OPERATOR}', true);
do $$
begin
  perform guildops_v07.create_split_draft('{EVENT}'::uuid, 'equal_split', 100, '{OPERATOR}'::uuid);
  insert into draft_probe values ('operator', 'ok');
exception when others then
  insert into draft_probe values ('operator', 'denied:' || sqlstate || ':' || sqlerrm);
end $$;
select set_config('app.user_id', 'cccccccc-0001-4000-8000-000000000003', true);
do $$
begin
  perform guildops_v07.create_split_draft('{EVENT}'::uuid, 'equal_split', 100, 'cccccccc-0001-4000-8000-000000000003'::uuid);
  insert into draft_probe values ('member', 'ok');
exception when others then
  insert into draft_probe values ('member', 'denied:' || sqlstate);
end $$;
select who, outcome from draft_probe;
rollback;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07SplitsAppRoleRemoteTest(unittest.TestCase):
    def test_operator_drafts_member_denied_as_app_role(self):
        payload = _run(APP_ROLE_DRAFT_SQL)
        rows = payload if isinstance(payload, list) else (payload.get("rows") or [])
        got = {row["who"]: row["outcome"] for row in rows if "who" in row}
        self.assertEqual(got.get("operator"), "ok", got)
        self.assertTrue(got.get("member", "").startswith("denied"), got)
