-- Sheet calc definition, formulas, inputs, results, and input log
-- for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied in F2a. Remote apply is a later plan.
-- Original formula/input/result rows are operator and approver only.
-- Members read bound results through a later read model (F2b).

create table if not exists guildops_v07.calc_definitions (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  definition_hash text not null,
  definition_json text not null,
  confirmed_by text,
  confirmed_at timestamptz,
  created_at timestamptz not null default now(),
  unique (guild_id, id),
  unique (guild_id, definition_hash)
);

create table if not exists guildops_v07.calc_formulas (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  definition_id uuid not null,
  tab text not null,
  addr text not null,
  family_id text not null,
  formula_text text not null,
  array_ref text not null default '',
  kind text not null default 'normal' check (kind in ('normal', 'array', 'dummy', 'spill')),
  unique (guild_id, id),
  unique (definition_id, tab, addr),
  foreign key (guild_id, definition_id)
    references guildops_v07.calc_definitions (guild_id, id)
);

create table if not exists guildops_v07.calc_inputs (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  definition_id uuid not null,
  tab text not null,
  row integer not null,
  col integer not null,
  kind text not null check (kind in ('number', 'text', 'bool', 'error', 'blank')),
  num double precision,
  txt text,
  unique (guild_id, id),
  unique (definition_id, tab, row, col),
  foreign key (guild_id, definition_id)
    references guildops_v07.calc_definitions (guild_id, id)
);

create table if not exists guildops_v07.calc_results (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  definition_id uuid not null,
  tab text not null,
  row integer not null,
  col integer not null,
  kind text not null check (kind in ('number', 'text', 'bool', 'error', 'blank')),
  num double precision,
  txt text,
  status text not null,
  unique (guild_id, id),
  unique (definition_id, tab, row, col),
  foreign key (guild_id, definition_id)
    references guildops_v07.calc_definitions (guild_id, id)
);

create table if not exists guildops_v07.calc_input_log (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  definition_id uuid not null,
  tab text not null,
  row integer not null,
  col integer not null,
  old_kind text,
  old_num double precision,
  old_txt text,
  new_kind text,
  new_num double precision,
  new_txt text,
  actor text,
  created_at timestamptz not null default now(),
  unique (guild_id, id),
  foreign key (guild_id, definition_id)
    references guildops_v07.calc_definitions (guild_id, id)
);

create index if not exists calc_formulas_guild_def_idx
  on guildops_v07.calc_formulas (guild_id, definition_id);
create index if not exists calc_inputs_guild_def_idx
  on guildops_v07.calc_inputs (guild_id, definition_id);
create index if not exists calc_results_guild_def_idx
  on guildops_v07.calc_results (guild_id, definition_id);
create index if not exists calc_input_log_guild_def_idx
  on guildops_v07.calc_input_log (guild_id, definition_id);

alter table guildops_v07.calc_definitions enable row level security;
alter table guildops_v07.calc_formulas enable row level security;
alter table guildops_v07.calc_inputs enable row level security;
alter table guildops_v07.calc_results enable row level security;
alter table guildops_v07.calc_input_log enable row level security;

revoke all on table
  guildops_v07.calc_definitions,
  guildops_v07.calc_formulas,
  guildops_v07.calc_inputs,
  guildops_v07.calc_results,
  guildops_v07.calc_input_log
from public, anon, authenticated;

grant select, insert, update on
  guildops_v07.calc_definitions,
  guildops_v07.calc_formulas,
  guildops_v07.calc_inputs,
  guildops_v07.calc_results,
  guildops_v07.calc_input_log
to guildops_app;

grant usage, select on all sequences in schema guildops_v07 to guildops_app;

drop policy if exists operator_approver_all on guildops_v07.calc_definitions;
create policy operator_approver_all on guildops_v07.calc_definitions
  for all
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  );

drop policy if exists operator_approver_all on guildops_v07.calc_formulas;
create policy operator_approver_all on guildops_v07.calc_formulas
  for all
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  );

drop policy if exists operator_approver_all on guildops_v07.calc_inputs;
create policy operator_approver_all on guildops_v07.calc_inputs
  for all
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  );

drop policy if exists operator_approver_all on guildops_v07.calc_results;
create policy operator_approver_all on guildops_v07.calc_results
  for all
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  );

drop policy if exists operator_approver_all on guildops_v07.calc_input_log;
create policy operator_approver_all on guildops_v07.calc_input_log
  for all
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  );
