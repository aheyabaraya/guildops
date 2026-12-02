-- 067: the public showcase guild for recruiters (2026-12-02, D107) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge).
--
-- min (2026-12-02): "채용담당자들에게 보내야할 것들 이 사람들이 포폴보고 들어올 수 있어야할것들",
-- "해보기보다 결과물들도 같이 있는 것으로 둬야함". A visitor opens /try, picks 총무 / 승인자 / 구성원 and gets a short
-- session for one fixed showcase user of the one synthetic guild `g-showcase`. No invite. D56 allows sessionless
-- access only to synthetic data, so this guild is synthetic only and real guilds stay invite-only.
--
--   1. guilds.is_showcase: only the guild with slug `g-showcase` (and not the old read-only demo) can carry it. The app
--      role has only SELECT on guilds, so the app can never set it; the check refuses it on any other guild even for
--      the owner.
--   2. showcase_users: the three fixed users (operator, approver, member). Owner-only table.
--   3. sessions.provider 'showcase'. showcase_create_session gives one of those users a session of at most two hours,
--      under a per-IP and a whole-day cap (auth_attempts kind 'showcase'). The users are members of g-showcase only,
--      so every other guild answers 401/403 through the usual membership check.
--   4. showcase_quota_take: the face asks before each model call in the showcase (sheet analysis, operator AI,
--      screenshot read). Per guild, per KST day, per kind. Other guilds always get ok.
--   5. No invites into the showcase guild (trigger), so nobody joins it as a lasting member.
--   6. Owner-only helpers for product/bin/guildops-showcase-seed: showcase_ensure, showcase_reset,
--      showcase_seed_session, showcase_link_characters, showcase_usage_clear.

-- 1. flag
alter table guildops_v07.guilds
  add column if not exists is_showcase boolean not null default false;
alter table guildops_v07.guilds drop constraint if exists guilds_showcase_synthetic_check;
alter table guildops_v07.guilds add constraint guilds_showcase_synthetic_check
  check (not is_showcase or (slug = 'g-showcase' and not is_demo));

-- 2. fixed users
create table if not exists guildops_v07.showcase_users (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  role text not null check (role in ('operator', 'approver', 'member')),
  user_id uuid not null references guildops_v07.users(id),
  unique (guild_id, role),
  unique (user_id)
);
alter table guildops_v07.showcase_users enable row level security;
revoke all on table guildops_v07.showcase_users from public, anon, authenticated, guildops_app;

-- 4. daily model-call counters
create table if not exists guildops_v07.showcase_usage (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  day date not null,
  kind text not null check (kind in ('sheet', 'chat', 'screenshot')),
  used integer not null default 0 check (used >= 0),
  unique (guild_id, day, kind)
);
alter table guildops_v07.showcase_usage enable row level security;
revoke all on table guildops_v07.showcase_usage from public, anon, authenticated, guildops_app;

-- 3. session provider
alter table guildops_v07.sessions drop constraint if exists sessions_provider_check;
alter table guildops_v07.sessions add constraint sessions_provider_check
  check (provider in ('invite', 'discord', 'showcase'));
create index if not exists sessions_provider_expires_idx
  on guildops_v07.sessions (provider, expires_at);
create index if not exists auth_attempts_kind_at_idx
  on guildops_v07.auth_attempts (kind, at desc);

-- 5. no invites into the showcase
create or replace function guildops_v07.showcase_no_invites()
returns trigger
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if exists (select 1 from guilds g where g.id = new.guild_id and g.is_showcase) then
    raise exception 'showcase_no_invites';
  end if;
  return new;
end;
$$;
revoke all on function guildops_v07.showcase_no_invites() from public;
drop trigger if exists invites_showcase_refuse on guildops_v07.invites;
create trigger invites_showcase_refuse
  before insert on guildops_v07.invites
  for each row execute function guildops_v07.showcase_no_invites();

-- 6a. the guild and its three users (fixed ids, synthetic labels only)
create or replace function guildops_v07.showcase_ensure()
returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild constant uuid := 'bbbbbbbb-0001-4000-8000-0000000000a1';
  v_game uuid;
  r record;
begin
  select id into v_game from games where slug = 'zeus';
  if v_game is null then
    raise exception 'showcase_game_missing';
  end if;
  insert into guilds (id, game_id, name, slug, is_demo, is_showcase)
  values (v_guild, v_game, '샘플 길드 (합성)', 'g-showcase', false, true)
  on conflict (id) do update set is_showcase = true, is_demo = false, slug = 'g-showcase';
  for r in
    select * from (values
      ('cccccccc-0001-4000-8000-0000000000a1'::uuid, 'operator', 'showcase-operator'),
      ('cccccccc-0001-4000-8000-0000000000a2'::uuid, 'approver', 'showcase-approver'),
      ('cccccccc-0001-4000-8000-0000000000a3'::uuid, 'member', 'showcase-member')
    ) as t(user_id, role, label)
  loop
    insert into users (id, display_name) values (r.user_id, r.label) on conflict (id) do nothing;
    insert into memberships (user_id, guild_id, role) values (r.user_id, v_guild, r.role)
      on conflict (user_id, guild_id) do update set role = excluded.role;
    insert into showcase_users (guild_id, role, user_id) values (v_guild, r.role, r.user_id)
      on conflict (guild_id, role) do update set user_id = excluded.user_id;
  end loop;
  return v_guild;
end;
$$;
revoke all on function guildops_v07.showcase_ensure() from public;

-- 3. a visitor's session
create or replace function guildops_v07.showcase_create_session(
  p_role text,
  p_session_hash bytea,
  p_expires_at timestamptz,
  p_ip_hash bytea,
  p_ip_day_limit integer,
  p_day_limit integer
)
returns table (guild_slug text, user_id uuid, expires_at timestamptz)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
#variable_conflict use_column
declare
  v_guild uuid;
  v_user uuid;
  v_exp timestamptz;
  v_ip integer;
  v_all integer;
  v_ip_cap integer := least(greatest(coalesce(p_ip_day_limit, 20), 0), 200);
  v_day_cap integer := least(greatest(coalesce(p_day_limit, 500), 0), 5000);
begin
  if p_role is null or p_role not in ('operator', 'approver', 'member') then
    raise exception 'showcase_role';
  end if;
  if p_session_hash is null or length(p_session_hash) <> 32 then
    raise exception 'showcase_token';
  end if;
  select g.id into v_guild from guilds g where g.is_showcase and g.slug = 'g-showcase';
  if v_guild is null then
    raise exception 'showcase_off';
  end if;
  select su.user_id into v_user from showcase_users su where su.guild_id = v_guild and su.role = p_role;
  if v_user is null then
    raise exception 'showcase_off';
  end if;

  -- One at a time, so two presses cannot both pass the last free slot.
  perform pg_advisory_xact_lock(hashtext('guildops_v07.showcase_create_session'));
  delete from sessions s where s.provider = 'showcase' and s.expires_at < now() - interval '1 day';
  delete from auth_attempts a where a.at < now() - interval '1 day';
  select count(*)::int into v_ip
  from auth_attempts a
  where a.kind = 'showcase' and a.ok and a.ip_hash is not distinct from p_ip_hash and a.at > now() - interval '1 day';
  if v_ip >= v_ip_cap then
    raise exception 'rate_limited';
  end if;
  select count(*)::int into v_all
  from auth_attempts a
  where a.kind = 'showcase' and a.ok and a.at > now() - interval '1 day';
  if v_all >= v_day_cap then
    raise exception 'showcase_full';
  end if;

  v_exp := least(coalesce(p_expires_at, now() + interval '2 hours'), now() + interval '2 hours');
  insert into sessions (user_id, token_hash, provider, expires_at, last_seen_at)
  values (v_user, p_session_hash, 'showcase', v_exp, now());
  insert into auth_attempts (ip_hash, kind, ok) values (p_ip_hash, 'showcase', true);
  return query select 'g-showcase'::text, v_user, v_exp;
end;
$$;
revoke all on function guildops_v07.showcase_create_session(text, bytea, timestamptz, bytea, integer, integer) from public;
grant execute on function guildops_v07.showcase_create_session(text, bytea, timestamptz, bytea, integer, integer) to guildops_app;

-- 4. one model call in the showcase. Any other guild: ok, nothing counted.
create or replace function guildops_v07.showcase_quota_take(p_guild text, p_kind text, p_limit integer)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_show boolean;
  v_used integer;
  v_day date := (now() at time zone 'Asia/Seoul')::date;
  v_cap integer := least(greatest(coalesce(p_limit, 0), 0), 1000);
  v_actor uuid := nullif(current_setting('app.user_id', true), '')::uuid;
begin
  select g.id, g.is_showcase into v_guild, v_show from guilds g where g.id = guild_uuid(p_guild);
  if v_guild is null or not coalesce(v_show, false) then
    return jsonb_build_object('ok', true, 'showcase', false);
  end if;
  if p_kind is null or p_kind not in ('sheet', 'chat', 'screenshot') then
    raise exception 'showcase_kind';
  end if;
  if v_actor is null or not exists (
    select 1 from memberships m where m.user_id = v_actor and m.guild_id = v_guild
  ) then
    raise exception 'not_member';
  end if;
  insert into showcase_usage (guild_id, day, kind, used) values (v_guild, v_day, p_kind, 0)
    on conflict (guild_id, day, kind) do nothing;
  update showcase_usage u set used = u.used + 1
  where u.guild_id = v_guild and u.day = v_day and u.kind = p_kind and u.used < v_cap
  returning u.used into v_used;
  if v_used is null then
    return jsonb_build_object('ok', false, 'showcase', true, 'limit', v_cap);
  end if;
  return jsonb_build_object('ok', true, 'showcase', true, 'used', v_used, 'limit', v_cap);
end;
$$;
revoke all on function guildops_v07.showcase_quota_take(text, text, integer) from public;
grant execute on function guildops_v07.showcase_quota_take(text, text, integer) to guildops_app;

-- 6b. reset: every g-showcase row except the guild, its three memberships and showcase_users. Other guilds untouched.
create or replace function guildops_v07.showcase_reset()
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  t record;
  v_left integer := 0;
  v_pass integer := 0;
  v_rows bigint;
  v_total bigint := 0;
begin
  v_guild := showcase_ensure();
  -- Sessions of the showcase users end now (they hold no other guild).
  delete from sessions s
  where s.user_id in (select su.user_id from showcase_users su where su.guild_id = v_guild);
  update characters set owner_user_id = null where guild_id = v_guild;
  -- A confirmed roster locks its participations (trg_participations_roster_lock); the showcase's own events reopen.
  update events set roster_status = 'draft' where guild_id = v_guild and roster_status = 'confirmed';
  loop
    v_pass := v_pass + 1;
    v_left := 0;
    for t in
      select c.table_name
      from information_schema.columns c
      join information_schema.tables tb
        on tb.table_schema = c.table_schema and tb.table_name = c.table_name and tb.table_type = 'BASE TABLE'
      where c.table_schema = 'guildops_v07' and c.column_name = 'guild_id'
        and c.table_name not in ('guilds', 'memberships', 'showcase_users')
      order by c.table_name
    loop
      begin
        execute format('delete from guildops_v07.%I where guild_id = $1', t.table_name) using v_guild;
        get diagnostics v_rows = row_count;
        v_total := v_total + v_rows;
      exception when others then
        v_left := v_left + 1;
      end;
    end loop;
    exit when v_left = 0 or v_pass >= 20;
  end loop;
  if v_left > 0 then
    raise exception 'showcase_reset_incomplete';
  end if;
  -- Anyone who is not one of the three fixed users leaves the showcase.
  delete from memberships m
  where m.guild_id = v_guild
    and m.user_id not in (select su.user_id from showcase_users su where su.guild_id = v_guild);
  return jsonb_build_object('ok', true, 'rows', v_total, 'passes', v_pass);
end;
$$;
revoke all on function guildops_v07.showcase_reset() from public;

-- 6c. a seed session (owner only; the seed is not a visitor and does not count against the caps)
create or replace function guildops_v07.showcase_seed_session(p_role text, p_session_hash bytea)
returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid := showcase_ensure();
  v_user uuid;
begin
  select su.user_id into v_user from showcase_users su where su.guild_id = v_guild and su.role = p_role;
  if v_user is null then
    raise exception 'showcase_role';
  end if;
  insert into sessions (user_id, token_hash, provider, expires_at, last_seen_at)
  values (v_user, p_session_hash, 'showcase', now() + interval '2 hours', now());
  return v_user;
end;
$$;
revoke all on function guildops_v07.showcase_seed_session(text, bytea) from public;

-- 6d. each showcase user gets one character of the showcase roster (synthetic names only): the member first (내 현황),
-- then the operator and the approver, so an auction has two owned bidders (019 bids need an owned character).
create or replace function guildops_v07.showcase_link_characters()
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid := showcase_ensure();
  r record;
  v_char uuid;
  v_linked integer := 0;
  v_missing integer := 0;
begin
  for r in
    select su.user_id, su.role
    from showcase_users su
    where su.guild_id = v_guild
    order by case su.role when 'member' then 0 when 'operator' then 1 else 2 end
  loop
    if exists (select 1 from characters c where c.guild_id = v_guild and c.owner_user_id = r.user_id) then
      v_linked := v_linked + 1;
      continue;
    end if;
    select c.id into v_char
    from characters c
    where c.guild_id = v_guild and c.owner_user_id is null
    order by c.name
    limit 1;
    if v_char is null then
      v_missing := v_missing + 1;
      continue;
    end if;
    update characters set owner_user_id = r.user_id where id = v_char and guild_id = v_guild;
    insert into audit_events (guild_id, actor_id, action, target, detail)
    values (v_guild, r.user_id, 'character_linked', v_char::text, 'showcase_seed');
    v_linked := v_linked + 1;
  end loop;
  return jsonb_build_object('ok', v_missing = 0, 'linked', v_linked, 'missing', v_missing);
end;
$$;
revoke all on function guildops_v07.showcase_link_characters() from public;
drop function if exists guildops_v07.showcase_link_member();

-- 6e. the seed's own model calls do not eat the visitors' day
create or replace function guildops_v07.showcase_usage_clear()
returns void
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  delete from guildops_v07.showcase_usage
  where guild_id in (select id from guildops_v07.guilds where is_showcase);
$$;
revoke all on function guildops_v07.showcase_usage_clear() from public;

select guildops_v07.showcase_ensure();
