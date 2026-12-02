-- 059: a member who joins through the app is linked to their roster character (2026-12-02, min "초대로 구성원↔캐릭터
-- 연결") on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge).
--
-- Before: a member sees their own share, bank and sheet rows only when characters.owner_user_id is them. The only
-- writer of that column was redeem_invite_create_session (019) for an invite row with character_id, and the face
-- never made such an invite: every member invited from the screen stayed "내 캐릭터가 아직 연결되지 않았어요" and
-- there was no way to link them later. And an invite for a character that already had an owner signed the redeemer in
-- AS that owner.
--
-- Now:
--   1. insert_invite: a character on the invite must be this guild's and have no owner yet (invite_character_missing,
--      invite_character_taken). Role and actor checks are 019's, unchanged.
--   2. redeem_invite_create_session: the invite's character is locked; if it got an owner meanwhile the redeem is
--      refused (invite_character_taken) and nothing is written. It never signs anyone in as an existing owner. A new
--      user is made for every redeem (019's no-character path, unchanged).
--   3. member_link_read: the operator's list for the invite form and 명단 › 구성원 연결 — characters without an owner
--      (name, newest power), members of the guild without a character, and members with one. Operator only.
--   4. link_member_character / unlink_member_character: the operator links a member who has no character to a
--      character with no owner, or removes a link. One character per member per guild, never two owners (the member's
--      membership row and the character row are locked). Audited (character_linked, character_unlinked).
-- Identity rule (D93): nothing here matches or links by name. A person picks the character.

-- 1. 019 body, plus the character checks.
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
declare
  v_admin boolean;
  v_owner uuid;
begin
  if p_created_by is distinct from
     nullif(current_setting('app.user_id', true), '')::uuid then
    raise exception 'invite_actor_mismatch';
  end if;
  select coalesce(u.is_admin, false) into v_admin
  from users u
  where u.id = p_created_by;
  v_admin := coalesce(v_admin, false);
  if p_role in ('operator', 'approver') then
    if not v_admin then
      raise exception 'invite_role_forbidden';
    end if;
  else
    if not v_admin and not exists (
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
  end if;
  if p_character_id is not null then
    select c.owner_user_id into v_owner
    from characters c
    where c.id = p_character_id and c.guild_id = p_guild_id;
    if not found then
      raise exception 'invite_character_missing';
    end if;
    if v_owner is not null then
      raise exception 'invite_character_taken';
    end if;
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

-- 2. 019 body; the invite's character is locked and must still have no owner.
create or replace function guildops_v07.redeem_invite_create_session(
  p_invite_hash bytea,
  p_session_hash bytea,
  p_expires_at timestamptz,
  p_ip_hash bytea
)
returns table (guild_slug text, user_id uuid)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
#variable_conflict use_column
declare
  inv invites%rowtype;
  v_user uuid;
  v_slug text;
  v_fails int;
  v_exp timestamptz;
  v_owner uuid;
begin
  delete from auth_attempts where at < now() - interval '1 day';
  if p_ip_hash is not null then
    select count(*)::int into v_fails
    from auth_attempts
    where ip_hash = p_ip_hash
      and ok = false
      and at > now() - interval '15 minutes';
    if coalesce(v_fails, 0) >= 10 then
      insert into auth_attempts (ip_hash, kind, ok)
      values (p_ip_hash, 'redeem', false);
      raise exception 'rate_limited';
    end if;
  end if;

  select * into inv
  from invites
  where code_hash = p_invite_hash
  for update;
  if not found then
    insert into auth_attempts (ip_hash, kind, ok)
    values (p_ip_hash, 'redeem', false);
    raise exception 'invite_invalid';
  end if;
  if inv.used_at is not null then
    insert into auth_attempts (ip_hash, kind, ok)
    values (p_ip_hash, 'redeem', false);
    raise exception 'invite_used';
  end if;
  if inv.expires_at <= now() then
    insert into auth_attempts (ip_hash, kind, ok)
    values (p_ip_hash, 'redeem', false);
    raise exception 'invite_expired';
  end if;

  if inv.character_id is not null then
    select c.owner_user_id into v_owner
    from characters c
    where c.id = inv.character_id
      and c.guild_id = inv.guild_id
    for update;
    if not found or v_owner is not null then
      -- Someone else was linked to this character after the invite was made. Never take it over.
      raise exception 'invite_character_taken';
    end if;
  end if;

  insert into users (display_name)
  values ('invitee')
  returning users.id into v_user;

  insert into memberships (user_id, guild_id, role)
  values (v_user, inv.guild_id, inv.role)
  on conflict (user_id, guild_id) do nothing;

  if inv.character_id is not null then
    update characters
    set owner_user_id = v_user
    where id = inv.character_id
      and guild_id = inv.guild_id
      and owner_user_id is null;
    insert into audit_events (guild_id, actor_id, action, target, detail)
    values (inv.guild_id, v_user, 'character_linked', inv.character_id::text, 'invite');
  end if;

  update invites
  set used_at = now(), used_by = v_user
  where invites.id = inv.id;

  v_exp := coalesce(p_expires_at, now() + interval '14 days');
  insert into sessions (
    user_id, token_hash, provider, expires_at, last_seen_at
  ) values (
    v_user, p_session_hash, 'invite', v_exp, now()
  )
  on conflict (token_hash) do update
    set last_seen_at = now(),
        revoked_at = null,
        expires_at = excluded.expires_at,
        user_id = excluded.user_id;

  insert into auth_attempts (ip_hash, kind, ok)
  values (p_ip_hash, 'redeem', true);

  select g.slug into v_slug from guilds g where g.id = inv.guild_id;
  return query select v_slug, v_user;
end;
$$;

-- The operator of a real (not demo) guild. Raises actor_mismatch / not_operator; returns the guild id.
create or replace function guildops_v07.link_operator_guild(p_guild text, p_actor uuid)
returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if not exists (
    select 1
    from memberships m
    join guilds g on g.id = m.guild_id
    where m.user_id = p_actor and m.guild_id = v_guild and m.role = 'operator' and not g.is_demo
  ) then
    raise exception 'not_operator';
  end if;
  return v_guild;
end;
$$;

-- 3. The operator's list: characters without an owner, members without a character, members with one.
-- A member is told apart by role and when they joined (the invite they used); users have no names here.
create or replace function guildops_v07.member_link_read(p_guild text, p_actor uuid)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := link_operator_guild(p_guild, p_actor);
  return jsonb_build_object(
    'unowned', coalesce((
      select jsonb_agg(jsonb_build_object('character_id', c.id, 'name', c.name, 'power', p.value) order by c.name, c.id)
      from characters c
      left join rm_character_power p on p.guild_id = c.guild_id and p.character_id = c.id
      where c.guild_id = v_guild and c.owner_user_id is null
    ), '[]'::jsonb),
    'unlinked', coalesce((
      select jsonb_agg(jsonb_build_object('user_id', m.user_id, 'role', m.role, 'joined_at', j.joined_at)
                       order by j.joined_at desc nulls last, m.id desc)
      from memberships m
      left join lateral (
        select max(i.used_at) as joined_at from invites i where i.guild_id = v_guild and i.used_by = m.user_id
      ) j on true
      where m.guild_id = v_guild
        and not exists (select 1 from characters c where c.guild_id = v_guild and c.owner_user_id = m.user_id)
    ), '[]'::jsonb),
    'linked', coalesce((
      select jsonb_agg(jsonb_build_object('character_id', c.id, 'name', c.name, 'user_id', m.user_id, 'role', m.role)
                       order by c.name, c.id)
      from characters c
      join memberships m on m.user_id = c.owner_user_id and m.guild_id = c.guild_id
      where c.guild_id = v_guild
    ), '[]'::jsonb)
  );
end;
$$;

-- 4a. 연결: a member of this guild who has no character here gets one character with no owner.
-- Refuses: actor_mismatch, not_operator, link_not_member, link_member_has_character, link_character_missing,
-- link_character_taken.
create or replace function guildops_v07.link_member_character(
  p_guild text, p_actor uuid, p_member uuid, p_character uuid
)
returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_owner uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := link_operator_guild(p_guild, p_actor);
  -- The membership row first: two links for the same member wait on each other (one character per member).
  perform 1 from memberships where user_id = p_member and guild_id = v_guild for update;
  if not found then
    raise exception 'link_not_member';
  end if;
  if exists (select 1 from characters c where c.guild_id = v_guild and c.owner_user_id = p_member) then
    raise exception 'link_member_has_character';
  end if;
  select c.owner_user_id into v_owner
  from characters c
  where c.id = p_character and c.guild_id = v_guild
  for update;
  if not found then
    raise exception 'link_character_missing';
  end if;
  if v_owner is not null then
    raise exception 'link_character_taken';
  end if;
  update characters set owner_user_id = p_member where id = p_character and guild_id = v_guild;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'character_linked', p_character::text, 'member ' || p_member::text);
  return p_character;
end;
$$;

-- 4b. 연결 끊기: the character has no owner again. The member stays a member and sees "아직 연결되지 않았어요".
-- Refuses: actor_mismatch, not_operator, link_character_missing, link_character_unowned.
create or replace function guildops_v07.unlink_member_character(p_guild text, p_actor uuid, p_character uuid)
returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_owner uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := link_operator_guild(p_guild, p_actor);
  select c.owner_user_id into v_owner
  from characters c
  where c.id = p_character and c.guild_id = v_guild
  for update;
  if not found then
    raise exception 'link_character_missing';
  end if;
  if v_owner is null then
    raise exception 'link_character_unowned';
  end if;
  update characters set owner_user_id = null where id = p_character and guild_id = v_guild;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'character_unlinked', p_character::text, 'member ' || v_owner::text);
  return p_character;
end;
$$;

revoke all on function guildops_v07.insert_invite(uuid, uuid, bytea, text, timestamptz, uuid) from public;
revoke all on function guildops_v07.redeem_invite_create_session(bytea, bytea, timestamptz, bytea) from public;
revoke all on function guildops_v07.link_operator_guild(text, uuid) from public;
revoke all on function guildops_v07.member_link_read(text, uuid) from public;
revoke all on function guildops_v07.link_member_character(text, uuid, uuid, uuid) from public;
revoke all on function guildops_v07.unlink_member_character(text, uuid, uuid) from public;
grant execute on function guildops_v07.insert_invite(uuid, uuid, bytea, text, timestamptz, uuid) to guildops_app;
grant execute on function guildops_v07.redeem_invite_create_session(bytea, bytea, timestamptz, bytea) to guildops_app;
grant execute on function guildops_v07.member_link_read(text, uuid) to guildops_app;
grant execute on function guildops_v07.link_member_character(text, uuid, uuid, uuid) to guildops_app;
grant execute on function guildops_v07.unlink_member_character(text, uuid, uuid) to guildops_app;
