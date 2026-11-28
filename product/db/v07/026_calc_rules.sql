-- 026: calc_rules (sheet calc, D91). A's contract row shape, one row per family rule.
-- Idempotent. Not applied remotely: remote apply is a later step that min confirms.
-- Original formula text is operator and approver only (same policy as 022 calc_formulas).
-- Stays inside guildops_v07 on project ax-guildops only.
-- Source of the row shape: product/service/calc_store.py (calc_rules). Numbered after 022 to avoid editing it.

create table if not exists guildops_v07.calc_rules (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  definition_id uuid not null,
  tab text not null,
  family_id text not null,
  anchor text not null,
  formula_text text not null,
  cells text not null,
  kind text not null default 'normal' check (kind in ('normal', 'array1')),
  unique (guild_id, id),
  unique (definition_id, tab, family_id, kind),
  foreign key (guild_id, definition_id)
    references guildops_v07.calc_definitions (guild_id, id)
);

create index if not exists calc_rules_def_idx on guildops_v07.calc_rules (guild_id, definition_id);

alter table guildops_v07.calc_rules enable row level security;

revoke all on table guildops_v07.calc_rules from public, anon, authenticated;

grant select, insert, update on guildops_v07.calc_rules to guildops_app;

drop policy if exists operator_approver_all on guildops_v07.calc_rules;
create policy operator_approver_all on guildops_v07.calc_rules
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
