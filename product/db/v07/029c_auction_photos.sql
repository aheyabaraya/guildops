-- 029c: auction item photos and the photo picker (B wire, D70). Read functions only; the rules of
-- attach and expiry stay in 029 (attach_temp_image_to_auction, purge_expired_temp_images).
-- Members see item photos of their guild (unexpired). Staff see the unexpired read photos (raid_evidence)
-- they may attach. Nothing here writes. Idempotent. Not applied remotely (min confirms first).
-- for guildops_v07 on project ax-guildops only.

create or replace function guildops_v07.auction_photo_ids(p_guild text, p_actor uuid)
returns table (auction_id uuid, image_id uuid, expires_at timestamptz)
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_actor) then
    return;
  end if;
  return query
  select t.auction_id, t.id, t.expires_at
  from temp_images t
  where t.guild_id = v_guild and t.purpose = 'item_photo' and t.expires_at > now();
end;
$$;

create or replace function guildops_v07.list_raid_evidence(p_guild text, p_actor uuid)
returns table (image_id uuid, expires_at timestamptz)
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_actor and m.role in ('operator', 'approver')) then
    return;
  end if;
  return query
  select t.id, t.expires_at
  from temp_images t
  where t.guild_id = v_guild and t.purpose = 'raid_evidence' and t.expires_at > now()
  order by t.created_at desc;
end;
$$;

revoke all on function guildops_v07.auction_photo_ids(text, uuid) from public, anon, authenticated;
revoke all on function guildops_v07.list_raid_evidence(text, uuid) from public, anon, authenticated;
grant execute on function guildops_v07.auction_photo_ids(text, uuid) to guildops_app;
grant execute on function guildops_v07.list_raid_evidence(text, uuid) to guildops_app;
