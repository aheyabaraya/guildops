-- 013: auction seed privilege and bid write path for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. A column-level revoke does not cancel a table-level select grant.
-- close_auction (definer) is the only function that reads auctions.seed.
-- place_bid and withdraw_bid are the only bid write path.

revoke select on guildops_v07.auctions from guildops_app;
grant select (
  id,
  guild_id,
  event_id,
  item_name,
  start_minor,
  status,
  loot_record_id,
  qty,
  unit_minor,
  closes_at,
  rule,
  rule_classes,
  seed_hash,
  closed_at,
  created_by
) on guildops_v07.auctions to guildops_app;

create or replace function guildops_v07.place_bid(
  p_auction uuid,
  p_character uuid,
  p_min bigint,
  p_max bigint,
  p_actor uuid
) returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_session uuid;
  v_guild uuid;
  v_event uuid;
  v_start bigint;
  v_status text;
  v_closes timestamptz;
  v_closed timestamptz;
  v_min bigint;
  v_elig text;
  v_owner uuid;
  v_role text;
begin
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_actor then
    raise exception 'bid_not_eligible';
  end if;
  if p_min > p_max then
    raise exception 'bid_min_over_max';
  end if;
  select a.guild_id, a.event_id, a.start_minor, a.status, a.closes_at, a.closed_at
    into v_guild, v_event, v_start, v_status, v_closes, v_closed
  from auctions a
  where a.id = p_auction;
  if v_guild is null then
    raise exception 'auction_missing';
  end if;
  if v_status is distinct from 'open'
     or v_closed is not null
     or (v_closes is not null and v_closes <= now()) then
    raise exception 'auction_closed';
  end if;
  if p_max < v_start then
    raise exception 'bid_below_start';
  end if;
  v_min := case when p_min < v_start then v_start else p_min end;
  select owner_user_id into v_owner from characters where id = p_character and guild_id = v_guild;
  if v_owner is null then
    raise exception 'bid_not_eligible';
  end if;
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is null then
    raise exception 'bid_not_eligible';
  end if;
  if p_actor is distinct from v_owner and v_role is distinct from 'operator' then
    raise exception 'bid_not_eligible';
  end if;
  select coalesce(bid_eligibility, 'participants') into v_elig
  from guild_policies
  where guild_id = v_guild;
  if v_elig is null then
    v_elig := 'participants';
  end if;
  if v_elig = 'participants' then
    if not exists (
      select 1 from participations p
      where p.event_id = v_event
        and p.character_id = p_character
        and p.status = 'present'
    ) then
      raise exception 'bid_not_eligible';
    end if;
  else
    if v_role is null then
      raise exception 'bid_not_eligible';
    end if;
  end if;
  update bids
  set min_minor = v_min,
      max_minor = p_max,
      placed_at = now(),
      withdrawn = false
  where auction_id = p_auction
    and character_id = p_character;
  if not found then
    insert into bids (
      guild_id, auction_id, character_id, min_minor, max_minor, placed_at, withdrawn
    ) values (
      v_guild, p_auction, p_character, v_min, p_max, now(), false
    );
  end if;
end;
$$;

create or replace function guildops_v07.withdraw_bid(
  p_auction uuid,
  p_character uuid,
  p_actor uuid
) returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_session uuid;
  v_guild uuid;
  v_status text;
  v_closes timestamptz;
  v_closed timestamptz;
  v_owner uuid;
  v_role text;
begin
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_actor then
    raise exception 'bid_not_eligible';
  end if;
  select a.guild_id, a.status, a.closes_at, a.closed_at
    into v_guild, v_status, v_closes, v_closed
  from auctions a
  where a.id = p_auction;
  if v_guild is null then
    raise exception 'auction_missing';
  end if;
  if v_status is distinct from 'open'
     or v_closed is not null
     or (v_closes is not null and v_closes <= now()) then
    raise exception 'auction_closed';
  end if;
  select owner_user_id into v_owner from characters where id = p_character and guild_id = v_guild;
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if p_actor is distinct from v_owner and v_role is distinct from 'operator' then
    raise exception 'bid_not_eligible';
  end if;
  update bids
  set withdrawn = true
  where auction_id = p_auction and character_id = p_character;
end;
$$;

revoke insert, update on guildops_v07.bids from guildops_app;

revoke all on function guildops_v07.place_bid(uuid, uuid, bigint, bigint, uuid) from public;
revoke all on function guildops_v07.withdraw_bid(uuid, uuid, uuid) from public;
grant execute on function guildops_v07.place_bid(uuid, uuid, bigint, bigint, uuid) to guildops_app;
grant execute on function guildops_v07.withdraw_bid(uuid, uuid, uuid) to guildops_app;
