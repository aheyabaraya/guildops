-- Row security for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Anon and authenticated get no rights on this schema.
-- Select policies use app.user_id. Session wiring is plan 15a.
-- The table owner is not forced through RLS.

revoke all on schema guildops_v07 from public, anon, authenticated;
grant usage on schema guildops_v07 to postgres;

revoke all on all tables in schema guildops_v07 from public, anon, authenticated;
revoke all on all sequences in schema guildops_v07 from public, anon, authenticated;
alter default privileges in schema guildops_v07 revoke all on tables from public, anon, authenticated;
alter default privileges in schema guildops_v07 revoke all on sequences from public, anon, authenticated;

alter table guildops_v07.games enable row level security;
alter table guildops_v07.guilds enable row level security;
alter table guildops_v07.users enable row level security;
alter table guildops_v07.sessions enable row level security;
alter table guildops_v07.characters enable row level security;
alter table guildops_v07.events enable row level security;
alter table guildops_v07.settlement_runs enable row level security;
alter table guildops_v07.auctions enable row level security;
alter table guildops_v07.memberships enable row level security;
alter table guildops_v07.character_links enable row level security;
alter table guildops_v07.combat_power_snapshots enable row level security;
alter table guildops_v07.participations enable row level security;
alter table guildops_v07.loot_records enable row level security;
alter table guildops_v07.bids enable row level security;
alter table guildops_v07.draws enable row level security;
alter table guildops_v07.settlement_lines enable row level security;
alter table guildops_v07.ledger_entries enable row level security;
alter table guildops_v07.guild_policies enable row level security;
alter table guildops_v07.game_grades enable row level security;
alter table guildops_v07.game_item_categories enable row level security;
alter table guildops_v07.game_classes enable row level security;
alter table guildops_v07.invites enable row level security;
alter table guildops_v07.validation_issues enable row level security;
alter table guildops_v07.audit_events enable row level security;
alter table guildops_v07.model_usage_logs enable row level security;

drop policy if exists member_select on guildops_v07.memberships;
create policy member_select on guildops_v07.memberships
  for select
  using (user_id = nullif(current_setting('app.user_id', true), '')::uuid);

drop policy if exists member_select on guildops_v07.guilds;
create policy member_select on guildops_v07.guilds
  for select
  using (
    id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.characters;
create policy member_select on guildops_v07.characters
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.events;
create policy member_select on guildops_v07.events
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.settlement_runs;
create policy member_select on guildops_v07.settlement_runs
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.auctions;
create policy member_select on guildops_v07.auctions
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.character_links;
create policy member_select on guildops_v07.character_links
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.combat_power_snapshots;
create policy member_select on guildops_v07.combat_power_snapshots
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.participations;
create policy member_select on guildops_v07.participations
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.loot_records;
create policy member_select on guildops_v07.loot_records
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.bids;
create policy member_select on guildops_v07.bids
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.draws;
create policy member_select on guildops_v07.draws
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.settlement_lines;
create policy member_select on guildops_v07.settlement_lines
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.ledger_entries;
create policy member_select on guildops_v07.ledger_entries
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.guild_policies;
create policy member_select on guildops_v07.guild_policies
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.invites;
create policy member_select on guildops_v07.invites
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.validation_issues;
create policy member_select on guildops_v07.validation_issues
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.audit_events;
create policy member_select on guildops_v07.audit_events
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.model_usage_logs;
create policy member_select on guildops_v07.model_usage_logs
  for select
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.games;
create policy member_select on guildops_v07.games
  for select
  using (
    id in (
      select g.game_id
      from guildops_v07.guilds g
      join guildops_v07.memberships m on m.guild_id = g.id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.users;
create policy member_select on guildops_v07.users
  for select
  using (id = nullif(current_setting('app.user_id', true), '')::uuid);

drop policy if exists member_select on guildops_v07.sessions;
create policy member_select on guildops_v07.sessions
  for select
  using (user_id = nullif(current_setting('app.user_id', true), '')::uuid);

drop policy if exists member_select on guildops_v07.game_grades;
create policy member_select on guildops_v07.game_grades
  for select
  using (
    game_id in (
      select g.game_id
      from guildops_v07.guilds g
      join guildops_v07.memberships m on m.guild_id = g.id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.game_item_categories;
create policy member_select on guildops_v07.game_item_categories
  for select
  using (
    game_id in (
      select g.game_id
      from guildops_v07.guilds g
      join guildops_v07.memberships m on m.guild_id = g.id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists member_select on guildops_v07.game_classes;
create policy member_select on guildops_v07.game_classes
  for select
  using (
    game_id in (
      select g.game_id
      from guildops_v07.guilds g
      join guildops_v07.memberships m on m.guild_id = g.id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );
