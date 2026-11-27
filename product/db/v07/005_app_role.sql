-- App role so RLS applies on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. No image, prompt, or raw token columns.
-- Table owner postgres bypasses RLS. The face SET LOCAL ROLE guildops_app
-- so policies apply. sessions and invites have no direct table grant.

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'guildops_app') then
    create role guildops_app nologin noinherit;
  end if;
end
$$;

alter role guildops_app with nologin noinherit;
grant guildops_app to postgres;

grant usage on schema guildops_v07 to guildops_app;

grant select on
  guildops_v07.games,
  guildops_v07.guilds,
  guildops_v07.users,
  guildops_v07.characters,
  guildops_v07.events,
  guildops_v07.settlement_runs,
  guildops_v07.auctions,
  guildops_v07.memberships,
  guildops_v07.character_links,
  guildops_v07.combat_power_snapshots,
  guildops_v07.participations,
  guildops_v07.loot_records,
  guildops_v07.bids,
  guildops_v07.draws,
  guildops_v07.settlement_lines,
  guildops_v07.ledger_entries,
  guildops_v07.guild_policies,
  guildops_v07.game_grades,
  guildops_v07.game_item_categories,
  guildops_v07.game_classes,
  guildops_v07.validation_issues,
  guildops_v07.audit_events,
  guildops_v07.model_usage_logs
to guildops_app;

grant insert, update on guildops_v07.events to guildops_app;

revoke all on table guildops_v07.sessions from guildops_app;
revoke all on table guildops_v07.invites from guildops_app;

do $$
declare
  t text;
begin
  foreach t in array array[
    'games',
    'guilds',
    'users',
    'sessions',
    'characters',
    'events',
    'settlement_runs',
    'auctions',
    'memberships',
    'character_links',
    'combat_power_snapshots',
    'participations',
    'loot_records',
    'bids',
    'draws',
    'settlement_lines',
    'ledger_entries',
    'guild_policies',
    'game_grades',
    'game_item_categories',
    'game_classes',
    'invites',
    'validation_issues',
    'audit_events',
    'model_usage_logs'
  ]
  loop
    execute format('drop policy if exists member_select on guildops_v07.%I', t);
    execute format('drop policy if exists demo_select on guildops_v07.%I', t);
    execute format('drop policy if exists app_select on guildops_v07.%I', t);
    execute format('drop policy if exists operator_insert on guildops_v07.%I', t);
    execute format('drop policy if exists operator_update on guildops_v07.%I', t);
  end loop;
end
$$;

create policy app_select on guildops_v07.guilds
  for select
  to guildops_app
  using (
    is_demo
    or id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.memberships
  for select
  to guildops_app
  using (user_id = nullif(current_setting('app.user_id', true), '')::uuid);

create policy app_select on guildops_v07.users
  for select
  to guildops_app
  using (id = nullif(current_setting('app.user_id', true), '')::uuid);

create policy app_select on guildops_v07.characters
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.events
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.settlement_runs
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.auctions
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.character_links
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.combat_power_snapshots
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.participations
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.loot_records
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.bids
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.draws
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.settlement_lines
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.ledger_entries
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.guild_policies
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.validation_issues
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.audit_events
  for select
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.model_usage_logs
  for select
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.games
  for select
  to guildops_app
  using (
    id in (select game_id from guildops_v07.guilds where is_demo)
    or id in (
      select g.game_id
      from guildops_v07.guilds g
      join guildops_v07.memberships m on m.guild_id = g.id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.game_grades
  for select
  to guildops_app
  using (
    game_id in (select game_id from guildops_v07.guilds where is_demo)
    or game_id in (
      select g.game_id
      from guildops_v07.guilds g
      join guildops_v07.memberships m on m.guild_id = g.id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.game_item_categories
  for select
  to guildops_app
  using (
    game_id in (select game_id from guildops_v07.guilds where is_demo)
    or game_id in (
      select g.game_id
      from guildops_v07.guilds g
      join guildops_v07.memberships m on m.guild_id = g.id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy app_select on guildops_v07.game_classes
  for select
  to guildops_app
  using (
    game_id in (select game_id from guildops_v07.guilds where is_demo)
    or game_id in (
      select g.game_id
      from guildops_v07.guilds g
      join guildops_v07.memberships m on m.guild_id = g.id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create policy operator_insert on guildops_v07.events
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

create policy operator_update on guildops_v07.events
  for update
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

create or replace function guildops_v07.find_session(p_token_hash bytea)
returns table (
  id uuid,
  user_id uuid,
  token_hash bytea,
  provider text,
  created_at timestamptz,
  expires_at timestamptz,
  revoked_at timestamptz
)
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select s.id, s.user_id, s.token_hash, s.provider, s.created_at, s.expires_at, s.revoked_at
  from sessions s
  where s.token_hash = p_token_hash
    and s.revoked_at is null
    and s.expires_at > now();
$$;

create or replace function guildops_v07.insert_session(
  p_user_id uuid,
  p_token_hash bytea,
  p_provider text,
  p_expires_at timestamptz
)
returns table (id uuid)
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  insert into sessions (user_id, token_hash, provider, expires_at)
  values (
    p_user_id,
    p_token_hash,
    coalesce(p_provider, 'invite'),
    p_expires_at
  )
  returning sessions.id;
$$;

create or replace function guildops_v07.revoke_session(p_id uuid)
returns void
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  update sessions
  set revoked_at = now()
  where sessions.id = p_id
    and revoked_at is null;
$$;

create or replace function guildops_v07.redeem_invite(p_token_hash bytea)
returns table (
  ok boolean,
  reason text,
  user_id uuid,
  guild_id uuid,
  role text
)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  inv invites%rowtype;
  new_user_id uuid;
begin
  select * into inv
  from invites
  where code_hash = p_token_hash
  for update;
  if not found then
    return query select false, 'invalid'::text, null::uuid, null::uuid, null::text;
    return;
  end if;
  if inv.used_at is not null then
    return query select false, 'used'::text, null::uuid, null::uuid, null::text;
    return;
  end if;
  if inv.expires_at <= now() then
    return query select false, 'expired'::text, null::uuid, null::uuid, null::text;
    return;
  end if;
  insert into users (display_name)
  values ('synthetic-invitee')
  returning users.id into new_user_id;
  insert into memberships (user_id, guild_id, role)
  values (new_user_id, inv.guild_id, inv.role)
  on conflict (user_id, guild_id) do nothing;
  update invites
  set used_at = now(), used_by = new_user_id
  where invites.id = inv.id;
  return query select true, null::text, new_user_id, inv.guild_id, inv.role;
end;
$$;

create or replace function guildops_v07.insert_invite(
  p_guild_id uuid,
  p_created_by uuid,
  p_code_hash bytea,
  p_role text,
  p_expires_at timestamptz,
  p_character_id uuid default null
)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_created_by is distinct from
     nullif(current_setting('app.user_id', true), '')::uuid then
    raise exception 'invite_actor_mismatch';
  end if;
  if not exists (
    select 1
    from memberships
    join guilds on guilds.id = memberships.guild_id
    where memberships.user_id = p_created_by
      and memberships.guild_id = p_guild_id
      and memberships.role = 'operator'
      and not guilds.is_demo
  ) then
    raise exception 'not_operator';
  end if;
  insert into invites (
    guild_id, created_by, code_hash, role, expires_at, character_id
  )
  values (
    p_guild_id,
    p_created_by,
    p_code_hash,
    p_role,
    p_expires_at,
    p_character_id
  );
end;
$$;

alter function guildops_v07.find_session(bytea) owner to postgres;
alter function guildops_v07.insert_session(uuid, bytea, text, timestamptz) owner to postgres;
alter function guildops_v07.revoke_session(uuid) owner to postgres;
alter function guildops_v07.redeem_invite(bytea) owner to postgres;
alter function guildops_v07.insert_invite(uuid, uuid, bytea, text, timestamptz, uuid) owner to postgres;

revoke all on function guildops_v07.find_session(bytea) from public;
revoke all on function guildops_v07.insert_session(uuid, bytea, text, timestamptz) from public;
revoke all on function guildops_v07.revoke_session(uuid) from public;
revoke all on function guildops_v07.redeem_invite(bytea) from public;
revoke all on function guildops_v07.insert_invite(uuid, uuid, bytea, text, timestamptz, uuid) from public;

grant execute on function guildops_v07.find_session(bytea) to guildops_app;
grant execute on function guildops_v07.insert_session(uuid, bytea, text, timestamptz) to guildops_app;
grant execute on function guildops_v07.revoke_session(uuid) to guildops_app;
grant execute on function guildops_v07.redeem_invite(bytea) to guildops_app;
grant execute on function guildops_v07.insert_invite(uuid, uuid, bytea, text, timestamptz, uuid) to guildops_app;
