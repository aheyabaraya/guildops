-- 045: one write per press (QA 2026-11-30 run 4, G2) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Does not replace any earlier function: open_auction, request_withdrawal and the reward write stay as
-- they are; the app calls the wrappers below instead.
--
-- Before: the face showed nothing while a write was on its way, the tester pressed again, and the second request
-- opened the same auction twice ("합성 아이템 R4"). The face now locks the button (lib/submit-lock.js), but a
-- second request can still arrive (a press before the page is ready, a resend, two tabs). So the database refuses
-- the repeat on its own:
--   - open_auction_once: the same operator opening the same item, kind and qty within 60 seconds gets the auction
--     that is already open (duplicate = true) instead of a second one.
--   - request_withdrawal_once: the same member asking for the same amount to the same character within 60 seconds
--     gets the request that is still open instead of a second one.
--   - claim_reward_record / release_reward_record: the reward form carries a key drawn when the page was made.
--     The same key from the same operator within 10 minutes is a repeat of the press before; the route then
--     writes nothing. (A content match would also catch two real rewards with the same boss and amount.)
-- A repeat only matches a write that is still live (auction still open, request still requested), so cancelling
-- and asking again works at once. Each wrapper takes a transaction advisory lock per guild, person and action,
-- so two requests that arrive together are decided one after the other.
-- No amounts are computed here and no ledger row is written: the wrapped functions do that, unchanged.

create table if not exists guildops_v07.write_guards (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  actor_id uuid not null references guildops_v07.users(id),
  action text not null check (action in ('auction_open', 'withdrawal_request', 'reward_record')),
  fingerprint text not null,
  target text,
  created_at timestamptz not null default now()
);

create index if not exists write_guards_lookup_idx
  on guildops_v07.write_guards (guild_id, actor_id, action, fingerprint, created_at desc);

alter table guildops_v07.write_guards enable row level security;
revoke all on guildops_v07.write_guards from public, anon, authenticated, guildops_app;

create or replace function guildops_v07.open_auction_once(
  p_guild uuid,
  p_event uuid,
  p_loot bigint,
  p_item text,
  p_category text,
  p_qty int,
  p_start bigint,
  p_actor uuid
) returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_fp text;
  v_id uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_fp := md5(concat_ws(
    chr(31),
    btrim(coalesce(p_item, '')),
    btrim(coalesce(p_category, '')),
    coalesce(p_qty, 1)::text,
    coalesce(p_loot::text, '')
  ));
  perform pg_advisory_xact_lock(hashtextextended('guildops_v07.write_guard:auction_open:' || p_guild::text || ':' || p_actor::text, 0));
  select a.id into v_id
  from write_guards w
  join auctions a on a.guild_id = w.guild_id and a.id::text = w.target
  where w.guild_id = p_guild
    and w.actor_id = p_actor
    and w.action = 'auction_open'
    and w.fingerprint = v_fp
    and w.created_at > clock_timestamp() - interval '60 seconds'
    and a.status = 'open'
  order by w.created_at desc
  limit 1;
  if v_id is not null then
    return jsonb_build_object('id', v_id, 'duplicate', true);
  end if;
  v_id := open_auction(p_guild, p_event, p_loot, p_item, p_category, p_qty, p_start, p_actor);
  insert into write_guards (guild_id, actor_id, action, fingerprint, target, created_at)
  values (p_guild, p_actor, 'auction_open', v_fp, v_id::text, clock_timestamp());
  return jsonb_build_object('id', v_id, 'duplicate', false);
end;
$$;

create or replace function guildops_v07.request_withdrawal_once(
  p_guild text,
  p_actor uuid,
  p_character uuid,
  p_receive uuid,
  p_amount bigint
) returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_fp text;
  v_id bigint;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'guild_missing';
  end if;
  v_fp := md5(concat_ws(chr(31), p_character::text, coalesce(p_receive, p_character)::text, coalesce(p_amount::text, '')));
  perform pg_advisory_xact_lock(hashtextextended('guildops_v07.write_guard:withdrawal_request:' || v_guild::text || ':' || p_actor::text, 0));
  select w.id into v_id
  from write_guards g
  join withdrawal_requests w on w.guild_id = g.guild_id and w.id::text = g.target
  where g.guild_id = v_guild
    and g.actor_id = p_actor
    and g.action = 'withdrawal_request'
    and g.fingerprint = v_fp
    and g.created_at > clock_timestamp() - interval '60 seconds'
    and w.status = 'requested'
  order by g.created_at desc
  limit 1;
  if v_id is not null then
    return jsonb_build_object('id', v_id, 'duplicate', true);
  end if;
  v_id := request_withdrawal(p_guild, p_actor, p_character, coalesce(p_receive, p_character), p_amount);
  insert into write_guards (guild_id, actor_id, action, fingerprint, target, created_at)
  values (v_guild, p_actor, 'withdrawal_request', v_fp, v_id::text, clock_timestamp());
  return jsonb_build_object('id', v_id, 'duplicate', false);
end;
$$;

-- The reward write runs in the app (several statements), so the route claims first and releases on failure.
-- p_terms is {"once": <the form's key>}; jsonb text is key-ordered, so the same key always gives the same
-- fingerprint.
create or replace function guildops_v07.claim_reward_record(
  p_guild text,
  p_actor uuid,
  p_terms jsonb
) returns boolean
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_fp text;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null or not exists (
    select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_actor and m.role = 'operator'
  ) then
    raise exception 'not_operator';
  end if;
  v_fp := md5(coalesce(p_terms, '{}'::jsonb)::text);
  perform pg_advisory_xact_lock(hashtextextended('guildops_v07.write_guard:reward_record:' || v_guild::text || ':' || p_actor::text, 0));
  if exists (
    select 1 from write_guards g
    where g.guild_id = v_guild
      and g.actor_id = p_actor
      and g.action = 'reward_record'
      and g.fingerprint = v_fp
      and g.created_at > clock_timestamp() - interval '10 minutes'
  ) then
    return false;
  end if;
  insert into write_guards (guild_id, actor_id, action, fingerprint, created_at)
  values (v_guild, p_actor, 'reward_record', v_fp, clock_timestamp());
  return true;
end;
$$;

create or replace function guildops_v07.release_reward_record(
  p_guild text,
  p_actor uuid,
  p_terms jsonb
) returns void
language plpgsql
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
  delete from write_guards g
  where g.guild_id = v_guild
    and g.actor_id = p_actor
    and g.action = 'reward_record'
    and g.fingerprint = md5(coalesce(p_terms, '{}'::jsonb)::text)
    and g.created_at > clock_timestamp() - interval '10 minutes';
end;
$$;

revoke all on function guildops_v07.open_auction_once(uuid, uuid, bigint, text, text, int, bigint, uuid) from public;
revoke all on function guildops_v07.request_withdrawal_once(text, uuid, uuid, uuid, bigint) from public;
revoke all on function guildops_v07.claim_reward_record(text, uuid, jsonb) from public;
revoke all on function guildops_v07.release_reward_record(text, uuid, jsonb) from public;

grant execute on function guildops_v07.open_auction_once(uuid, uuid, bigint, text, text, int, bigint, uuid) to guildops_app;
grant execute on function guildops_v07.request_withdrawal_once(text, uuid, uuid, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.claim_reward_record(text, uuid, jsonb) to guildops_app;
grant execute on function guildops_v07.release_reward_record(text, uuid, jsonb) to guildops_app;
