"""Live sheet-intake tests against guildops_v07. Skipped unless GUILDOPS_V07_LIVE=1."""

from __future__ import annotations

import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"

ZEUS_GUILD = "bbbbbbbb-0001-4000-8000-000000000001"
ZEUS_OPERATOR = "cccccccc-0001-4000-8000-000000000001"
LORDS_MEMBER = "cccccccc-0001-4000-8000-000000000006"


def _run(sql: str) -> dict:
    return run_linked_sql(sql)


UNPLACED_COMMIT_SQL = f"""
begin;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_OPERATOR}', true);
do $$
declare
  v_intake uuid;
begin
  insert into guildops_v07.sheet_intakes (
    guild_id, workbook_hash, file_name, status, created_by
  ) values (
    '{ZEUS_GUILD}'::uuid,
    decode('ab', 'hex'),
    'synthetic.xlsx',
    'preview',
    '{ZEUS_OPERATOR}'::uuid
  ) returning id into v_intake;
  insert into guildops_v07.sheet_tabs (
    guild_id, intake_id, tab_index, tab_name, area, proposed_area, cells, tab_hash
  ) values (
    '{ZEUS_GUILD}'::uuid,
    v_intake,
    0,
    'synthetic-orphan-tab',
    'unplaced',
    'unplaced',
    '[{{"v":"keep-me","f":null}}]'::jsonb,
    decode('cd', 'hex')
  );
  perform guildops_v07.intake_commit(v_intake, '{ZEUS_OPERATOR}'::uuid);
  raise exception 'intake_unplaced_tabs_accepted';
exception
  when others then
    if sqlerrm not like '%intake_unplaced_tabs%' then
      raise;
    end if;
end $$;
rollback;
"""

CROSS_GUILD_SQL = f"""
begin;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_OPERATOR}', true);
insert into guildops_v07.sheet_intakes (
  guild_id, workbook_hash, file_name, status, created_by, committed_at
) values (
  '{ZEUS_GUILD}'::uuid,
  decode('11', 'hex'),
  'synthetic-a.xlsx',
  'committed',
  '{ZEUS_OPERATOR}'::uuid,
  now()
);
insert into guildops_v07.sheet_tabs (
  guild_id, intake_id, tab_index, tab_name, area, proposed_area, cells, tab_hash
)
select
  '{ZEUS_GUILD}'::uuid,
  i.id,
  0,
  'synthetic-a-tab',
  'source',
  'unplaced',
  '[{{"v":"secret","f":null}}]'::jsonb,
  decode('22', 'hex')
from guildops_v07.sheet_intakes i
where i.file_name = 'synthetic-a.xlsx'
  and i.guild_id = '{ZEUS_GUILD}'::uuid
limit 1;
select set_config('app.user_id', '{LORDS_MEMBER}', true);
do $$
declare
  n int;
begin
  select count(*) into n
  from guildops_v07.sheet_tabs
  where guild_id = '{ZEUS_GUILD}'::uuid;
  if n <> 0 then
    raise exception 'cross_guild_tabs_visible %', n;
  end if;
end $$;
rollback;
"""

IMMUTABLE_CELLS_SQL = f"""
begin;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_OPERATOR}', true);
do $$
declare
  v_intake uuid;
begin
  insert into guildops_v07.sheet_intakes (
    guild_id, workbook_hash, file_name, status, created_by
  ) values (
    '{ZEUS_GUILD}'::uuid,
    decode('33', 'hex'),
    'synthetic-immut.xlsx',
    'preview',
    '{ZEUS_OPERATOR}'::uuid
  ) returning id into v_intake;
  insert into guildops_v07.sheet_tabs (
    guild_id, intake_id, tab_index, tab_name, area, proposed_area, cells, tab_hash
  ) values (
    '{ZEUS_GUILD}'::uuid,
    v_intake,
    0,
    'synthetic-immut-tab',
    'guild',
    'guild',
    '[{{"v":"keep","f":null}}]'::jsonb,
    decode('44', 'hex')
  );
  begin
    update guildops_v07.sheet_tabs
    set cells = '[{{"v":"changed","f":null}}]'::jsonb
    where intake_id = v_intake;
    raise exception 'sheet_tab_cells_updated';
  exception
    when others then
      if sqlerrm like '%sheet_tab_cells_updated%' then
        raise;
      end if;
  end;
end $$;
rollback;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07IntakeRemoteTest(unittest.TestCase):
    def test_commit_with_unplaced_tab_fails(self):
        _run(UNPLACED_COMMIT_SQL)

    def test_member_of_other_guild_cannot_read_tabs(self):
        _run(CROSS_GUILD_SQL)

    def test_updating_cells_after_insert_fails(self):
        _run(IMMUTABLE_CELLS_SQL)
