-- 029: temporary images (UI-16, D70, D77), loot sale price and category (B6), memo date and source (B6).
-- for guildops_v07 on project ax-guildops only. Idempotent. Not applied remotely (min confirms first).
-- Forbidden target: aheyabaraya_prod. Do not alter earlier files.
--
-- D70/D77: a screenshot is kept 24 hours after it was read (private table, bytea, at most 2 MB).
-- Raid evidence: operator and approver only. Auction item photo: any member of the guild, and only
-- while the photo is alive. Reads of an expired row return nothing (no row, no error text).
-- Purge deletes expired rows; the app may run it on upload and from the purge route.

create table if not exists guildops_v07.temp_images (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  uploaded_by uuid not null references guildops_v07.users(id),
  purpose text not null check (purpose in ('raid_evidence', 'item_photo')),
  mime text not null check (mime in ('image/png', 'image/jpeg', 'image/webp')),
  bytes bytea not null check (octet_length(bytes) > 0 and octet_length(bytes) <= 2097152),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null default (now() + interval '24 hours'),
  auction_id uuid,
  unique (guild_id, id),
  check (purpose <> 'item_photo' or auction_id is not null),
  foreign key (guild_id, auction_id) references guildops_v07.auctions (guild_id, id)
);

create index if not exists temp_images_expires_idx on guildops_v07.temp_images (expires_at);

alter table guildops_v07.temp_images enable row level security;

revoke all on table guildops_v07.temp_images from public, anon, authenticated;

-- The app reaches the table only through the functions below.
drop policy if exists no_direct_rows on guildops_v07.temp_images;
create policy no_direct_rows on guildops_v07.temp_images
  for all
  to guildops_app
  using (false)
  with check (false);

-- Save a screenshot the operator uploaded. Operators only.
create or replace function guildops_v07.save_temp_image(
  p_guild text,
  p_actor uuid,
  p_purpose text,
  p_mime text,
  p_bytes bytea
) returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_id uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if not exists (
    select 1 from memberships m
    where m.guild_id = v_guild and m.user_id = p_actor and m.role = 'operator'
  ) then
    raise exception 'not_operator';
  end if;
  if p_purpose is distinct from 'raid_evidence' then
    raise exception 'purpose_refused';
  end if;
  -- Purge while we are here (cheap, keeps the table short).
  perform guildops_v07.purge_expired_temp_images();
  insert into temp_images (guild_id, uploaded_by, purpose, mime, bytes)
  values (v_guild, p_actor, p_purpose, p_mime, p_bytes)
  returning id into v_id;
  return v_id;
end;
$$;

-- Read one image. Expired, not visible to the actor, or missing: no row.
create or replace function guildops_v07.read_temp_image(p_image uuid, p_actor uuid)
returns table (mime text, bytes bytea, expires_at timestamptz)
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  return query
  select t.mime, t.bytes, t.expires_at
  from temp_images t
  where t.id = p_image
    and t.expires_at > now()
    and (
      (t.purpose = 'raid_evidence' and exists (
        select 1 from memberships m
        where m.guild_id = t.guild_id and m.user_id = p_actor and m.role in ('operator', 'approver')))
      or
      (t.purpose = 'item_photo' and exists (
        select 1 from memberships m
        where m.guild_id = t.guild_id and m.user_id = p_actor))
    );
end;
$$;

-- Attach an item photo to an auction. Operators only, same guild. The photo lives until 24 hours
-- after the auction closes (closed_at, or closes_at if still open, whichever is later).
create or replace function guildops_v07.attach_temp_image_to_auction(
  p_image uuid,
  p_auction uuid,
  p_actor uuid
) returns timestamptz
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_end timestamptz;
  v_until timestamptz;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  select a.guild_id, coalesce(a.closed_at, a.closes_at, now())
    into v_guild, v_end
  from auctions a where a.id = p_auction;
  if v_guild is null then
    raise exception 'auction_missing';
  end if;
  if not exists (
    select 1 from memberships m
    where m.guild_id = v_guild and m.user_id = p_actor and m.role = 'operator'
  ) then
    raise exception 'not_operator';
  end if;
  v_until := greatest(v_end, now()) + interval '24 hours';
  update temp_images
     set purpose = 'item_photo',
         auction_id = p_auction,
         expires_at = greatest(expires_at, v_until)
   where id = p_image
     and guild_id = v_guild
     and expires_at > now()
     and purpose = 'raid_evidence';
  if not found then
    raise exception 'image_missing';
  end if;
  return v_until;
end;
$$;

-- Delete expired rows. Returns how many. The app role may only run this function.
create or replace function guildops_v07.purge_expired_temp_images()
returns integer
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_count integer;
begin
  with gone as (
    delete from temp_images where expires_at <= now() returning 1
  )
  select count(*) into v_count from gone;
  return coalesce(v_count, 0);
end;
$$;

revoke all on function guildops_v07.save_temp_image(text, uuid, text, text, bytea) from public, anon, authenticated;
revoke all on function guildops_v07.read_temp_image(uuid, uuid) from public, anon, authenticated;
revoke all on function guildops_v07.attach_temp_image_to_auction(uuid, uuid, uuid) from public, anon, authenticated;
revoke all on function guildops_v07.purge_expired_temp_images() from public, anon, authenticated;
grant execute on function guildops_v07.save_temp_image(text, uuid, text, text, bytea) to guildops_app;
grant execute on function guildops_v07.read_temp_image(uuid, uuid) to guildops_app;
grant execute on function guildops_v07.attach_temp_image_to_auction(uuid, uuid, uuid) to guildops_app;
grant execute on function guildops_v07.purge_expired_temp_images() to guildops_app;
