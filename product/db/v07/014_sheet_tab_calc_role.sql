-- Calc-role columns for sheet_tabs on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Calc-role fields are written once at insert (immutability trigger).

alter table guildops_v07.sheet_tabs
  add column if not exists calc_role text,
  add column if not exists bank_tab text,
  add column if not exists feeds text[] not null default '{}',
  add column if not exists fed_by text[] not null default '{}',
  add column if not exists evidence text[] not null default '{}',
  add column if not exists flags text[] not null default '{}';

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'sheet_tabs_calc_role_check'
      and conrelid = 'guildops_v07.sheet_tabs'::regclass
  ) then
    alter table guildops_v07.sheet_tabs
      add constraint sheet_tabs_calc_role_check
      check (calc_role is null or calc_role in ('input', 'result', 'ledger', 'none'));
  end if;
end
$$;

revoke update (
  cells,
  tab_hash,
  calc_role,
  bank_tab,
  feeds,
  fed_by,
  evidence,
  flags
) on guildops_v07.sheet_tabs from guildops_app;

create or replace function guildops_v07.sheet_tabs_immutable_cells()
returns trigger
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
begin
  if new.cells is distinct from old.cells
     or new.tab_hash is distinct from old.tab_hash
     or new.calc_role is distinct from old.calc_role
     or new.bank_tab is distinct from old.bank_tab
     or new.feeds is distinct from old.feeds
     or new.fed_by is distinct from old.fed_by
     or new.evidence is distinct from old.evidence
     or new.flags is distinct from old.flags
  then
    raise exception 'sheet_tab_immutable';
  end if;
  return new;
end;
$$;
