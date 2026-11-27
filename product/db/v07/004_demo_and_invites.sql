-- Demo flag and invite character binding for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. No image, prompt, or raw token columns.

alter table guildops_v07.guilds
  add column if not exists is_demo boolean not null default false;

alter table guildops_v07.invites
  add column if not exists character_id uuid;

do $$
begin
  if not exists (
    select 1
    from pg_constraint
    where conname = 'invites_character_guild_fk'
  ) then
    alter table guildops_v07.invites
      add constraint invites_character_guild_fk
      foreign key (guild_id, character_id)
      references guildops_v07.characters (guild_id, id);
  end if;
end $$;

drop policy if exists demo_select on guildops_v07.guilds;
create policy demo_select on guildops_v07.guilds
  for select
  using (is_demo);

drop policy if exists demo_select on guildops_v07.characters;
create policy demo_select on guildops_v07.characters
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.events;
create policy demo_select on guildops_v07.events
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.participations;
create policy demo_select on guildops_v07.participations
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.settlement_runs;
create policy demo_select on guildops_v07.settlement_runs
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.settlement_lines;
create policy demo_select on guildops_v07.settlement_lines
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.ledger_entries;
create policy demo_select on guildops_v07.ledger_entries
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.auctions;
create policy demo_select on guildops_v07.auctions
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.loot_records;
create policy demo_select on guildops_v07.loot_records
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.bids;
create policy demo_select on guildops_v07.bids
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.draws;
create policy demo_select on guildops_v07.draws
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.guild_policies;
create policy demo_select on guildops_v07.guild_policies
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.combat_power_snapshots;
create policy demo_select on guildops_v07.combat_power_snapshots
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.character_links;
create policy demo_select on guildops_v07.character_links
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.validation_issues;
create policy demo_select on guildops_v07.validation_issues
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
  );

drop policy if exists demo_select on guildops_v07.games;
create policy demo_select on guildops_v07.games
  for select
  using (
    id in (select game_id from guildops_v07.guilds where is_demo)
  );

insert into guildops_v07.guilds (id, game_id, name, is_demo) values
  (
    'bbbbbbbb-0001-4000-8000-000000000099',
    'aaaaaaaa-0001-4000-8000-000000000001',
    'synthetic-demo-guild',
    true
  )
on conflict (id) do update set is_demo = excluded.is_demo;

insert into guildops_v07.characters (id, game_id, guild_id, name) values
  (
    'dddddddd-0001-4000-8000-000000000091',
    'aaaaaaaa-0001-4000-8000-000000000001',
    'bbbbbbbb-0001-4000-8000-000000000099',
    'synthetic-demo-alpha'
  ),
  (
    'dddddddd-0001-4000-8000-000000000092',
    'aaaaaaaa-0001-4000-8000-000000000001',
    'bbbbbbbb-0001-4000-8000-000000000099',
    'synthetic-demo-bravo'
  ),
  (
    'dddddddd-0001-4000-8000-000000000093',
    'aaaaaaaa-0001-4000-8000-000000000001',
    'bbbbbbbb-0001-4000-8000-000000000099',
    'synthetic-demo-charlie'
  )
on conflict (id) do nothing;
