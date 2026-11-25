-- 019: DB hardening and read cost for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Overrides 001–018 with create or replace. Do not rewrite earlier files.
-- Sessions are user-wide. Membership delete does not revoke sessions; RLS already
-- cuts that guild. Default session lifetime is set by the app (14 days).

-- S4: idle tracking
alter table guildops_v07.sessions
  add column if not exists last_seen_at timestamptz;
update guildops_v07.sessions
  set last_seen_at = coalesce(last_seen_at, created_at, now())
  where last_seen_at is null;
alter table guildops_v07.sessions
  alter column last_seen_at set default now();

-- S9: auth attempt log. RLS on, no grants.
create table if not exists guildops_v07.auth_attempts (
  id bigint generated always as identity primary key,
  ip_hash bytea,
  kind text not null,
  ok boolean not null,
  at timestamptz not null default now()
);
create index if not exists auth_attempts_ip_at_idx
  on guildops_v07.auth_attempts (ip_hash, at desc);
create index if not exists auth_attempts_at_idx
  on guildops_v07.auth_attempts (at);
alter table guildops_v07.auth_attempts enable row level security;
revoke all on table guildops_v07.auth_attempts
  from public, anon, authenticated, guildops_app;

-- O6: lookup indexes
create index if not exists characters_guild_owner_idx
  on guildops_v07.characters (guild_id, owner_user_id);
create index if not exists settlement_runs_event_id_idx
  on guildops_v07.settlement_runs (event_id);
create index if not exists settlement_runs_guild_status_idx
  on guildops_v07.settlement_runs (guild_id, status);
create index if not exists auctions_guild_status_idx
  on guildops_v07.auctions (guild_id, status);
create index if not exists auction_results_auction_rank_idx
  on guildops_v07.auction_results (auction_id, rank);
create index if not exists bids_auction_id_idx
  on guildops_v07.bids (auction_id);
create index if not exists ledger_entries_guild_created_idx
  on guildops_v07.ledger_entries (guild_id, created_at desc);
create index if not exists participations_guild_character_idx
  on guildops_v07.participations (guild_id, character_id);
create index if not exists sheet_tabs_guild_intake_idx
  on guildops_v07.sheet_tabs (guild_id, intake_id);
create index if not exists invites_token_hash_idx
  on guildops_v07.invites (code_hash);

-- S3/S4: session lookup, idle, caller-only revoke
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
language plpgsql
volatile
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  r sessions%rowtype;
begin
  select s.* into r
  from sessions s
  where s.token_hash = p_token_hash
    and s.revoked_at is null
    and s.expires_at > now()
    and coalesce(s.last_seen_at, s.created_at) >= now() - interval '7 days';
  if not found then
    return;
  end if;
  if coalesce(r.last_seen_at, r.created_at) < now() - interval '1 hour' then
    update sessions
    set last_seen_at = now()
    where sessions.id = r.id
    returning sessions.* into r;
  end if;
  return query
    select r.id, r.user_id, r.token_hash, r.provider, r.created_at, r.expires_at, r.revoked_at;
end;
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
    and revoked_at is null
    and user_id = nullif(current_setting('app.user_id', true), '')::uuid;
$$;

create or replace function guildops_v07.revoke_all_sessions()
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  update sessions
  set revoked_at = now()
  where user_id = nullif(current_setting('app.user_id', true), '')::uuid
    and revoked_at is null;
end;
$$;

-- S3/S9: session creation only through invite redeem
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

  v_user := null;
  if inv.character_id is not null then
    select c.owner_user_id into v_user
    from characters c
    where c.id = inv.character_id
      and c.guild_id = inv.guild_id;
  end if;
  if v_user is null then
    insert into users (display_name)
    values ('invitee')
    returning users.id into v_user;
  end if;

  insert into memberships (user_id, guild_id, role)
  values (v_user, inv.guild_id, inv.role)
  on conflict (user_id, guild_id) do nothing;

  if inv.character_id is not null then
    update characters
    set owner_user_id = v_user
    where id = inv.character_id
      and guild_id = inv.guild_id
      and owner_user_id is null;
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

-- S10: operator may invite members; operator/approver invites need admin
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

create or replace function guildops_v07.create_invite(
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
  perform guildops_v07.insert_invite(
    p_guild_id, p_created_by, p_code_hash, p_role, p_expires_at, p_character_id
  );
end;
$$;

-- S12: bind p_actor to app.user_id on auction definers
create or replace function guildops_v07.open_auction(
  p_guild uuid,
  p_event uuid,
  p_loot bigint,
  p_item text,
  p_category text,
  p_qty int,
  p_start bigint,
  p_actor uuid
) returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_role text;
  v_unit bigint;
  v_hours int;
  v_rule text;
  v_classes text[];
  v_seed bytea;
  v_hash bytea;
  v_id uuid;
  v_qty int;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  select m.role into v_role
  from memberships m
  join guilds g on g.id = m.guild_id
  where m.user_id = p_actor and m.guild_id = p_guild and not g.is_demo;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  if not exists (select 1 from events e where e.id = p_event and e.guild_id = p_guild) then
    raise exception 'event_missing';
  end if;
  v_qty := coalesce(p_qty, 1);
  if v_qty < 1 then
    raise exception 'qty_invalid';
  end if;
  select bid_unit, auction_hours into v_unit, v_hours
  from guild_policies
  where guild_id = p_guild;
  if v_unit is null then
    v_unit := 100;
    v_hours := 24;
  end if;
  select r.rule, r.rule_classes into v_rule, v_classes
  from item_category_rules r
  where r.guild_id = p_guild and r.category = coalesce(p_category, '');
  if v_rule is null then
    if position('스킬' in coalesce(p_category, '')) > 0 then
      v_rule := 'combat_power';
    else
      v_rule := 'none';
    end if;
    v_classes := '{}';
  end if;
  v_seed := extensions.gen_random_bytes(32);
  v_hash := extensions.digest(v_seed, 'sha256');
  insert into auctions (
    guild_id, event_id, item_name, start_minor, status,
    loot_record_id, qty, unit_minor, closes_at, rule, rule_classes,
    seed_hash, seed, created_by
  ) values (
    p_guild,
    p_event,
    coalesce(p_item, ''),
    coalesce(p_start, 0),
    'open',
    p_loot,
    v_qty,
    v_unit,
    now() + make_interval(hours => v_hours),
    v_rule,
    coalesce(v_classes, '{}'),
    v_hash,
    v_seed,
    p_actor
  ) returning id into v_id;
  return v_id;
end;
$$;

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
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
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
  v_guild uuid;
  v_status text;
  v_closes timestamptz;
  v_closed timestamptz;
  v_owner uuid;
  v_role text;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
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

create or replace function guildops_v07.extend_auction(
  p_auction uuid,
  p_hours int,
  p_actor uuid
) returns timestamptz
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_status text;
  v_closed timestamptz;
  v_closes timestamptz;
  v_hours int;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  select a.guild_id, a.status, a.closed_at, a.closes_at
    into v_guild, v_status, v_closed, v_closes
  from auctions a
  where a.id = p_auction;
  if v_guild is null then
    raise exception 'auction_missing';
  end if;
  select m.role into v_role
  from memberships m
  where m.user_id = p_actor and m.guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  if v_status is distinct from 'open' or v_closed is not null then
    raise exception 'auction_closed';
  end if;
  v_hours := coalesce(p_hours, 24);
  if v_hours <= 0 then
    v_hours := 24;
  end if;
  update auctions
  set closes_at = coalesce(closes_at, now()) + make_interval(hours => v_hours)
  where id = p_auction
  returning closes_at into v_closes;
  return v_closes;
end;
$$;

create or replace function guildops_v07.close_auction(p_auction uuid, p_actor uuid)
returns int
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_role text;
  a auctions%rowtype;
  v_n int;
  v_start bigint;
  v_unit bigint;
  v_k int;
  v_rule text;
  rec record;
  v_root uuid;
  v_max_power bigint;
  v_tied uuid[];
  v_n_tied int;
  v_idx int;
  v_pick uuid;
  v_i int;
  v_need int;
  v_group_n int;
  v_group uuid[];
  v_kth bigint;
  v_price bigint;
  v_bal bigint;
  v_decided text;
  v_base text := '';
  v_fallback boolean := false;
  v_original boolean := true;
  v_progress boolean;
  v_from_draw boolean;
  v_tie_max bigint;
  v_winner uuid;
  v_rank int := 0;
  v_any_draw boolean := false;
  v_first_draw uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  select * into a from auctions where id = p_auction;
  if a.id is null then
    raise exception 'auction_missing';
  end if;
  select m.role into v_role
  from memberships m
  where m.user_id = p_actor and m.guild_id = a.guild_id;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  if a.status = 'closed' or a.closed_at is not null then
    select count(*)::int into v_n from auction_results where auction_id = p_auction;
    return coalesce(v_n, 0);
  end if;

  v_start := a.start_minor;
  v_unit := a.unit_minor;
  v_k := a.qty;
  v_rule := a.rule;

  drop table if exists _pool;
  create temp table _pool (
    character_id uuid primary key,
    min_minor bigint,
    max_minor bigint,
    placed_at timestamptz,
    power bigint,
    class_name text,
    balance bigint
  ) on commit drop;

  insert into _pool (character_id, min_minor, max_minor, placed_at, power, class_name, balance)
  select
    b.character_id,
    b.min_minor,
    b.max_minor,
    b.placed_at,
    (
      select s.value
      from combat_power_snapshots s
      where s.guild_id = a.guild_id
        and s.character_id = b.character_id
      order by s.measured_at desc
      limit 1
    ),
    gc.name,
    coalesce((
      select sum(le.amount_minor)
      from ledger_entries le
      join settlement_runs sr on sr.id = le.run_id
      where le.guild_id = a.guild_id
        and le.character_id = b.character_id
        and sr.status = 'posted'
    ), 0)
  from bids b
  left join characters ch on ch.id = b.character_id
  left join game_classes gc on gc.id = ch.class_id
  where b.auction_id = p_auction
    and b.withdrawn = false
    and b.max_minor >= v_start;

  drop table if exists _comp;
  create temp table _comp (
    id uuid primary key,
    root uuid not null
  ) on commit drop;
  insert into _comp (id, root)
  select character_id, character_id from _pool;
  insert into _comp (id, root)
  select l.main_id, l.main_id from character_links l where l.guild_id = a.guild_id
  on conflict do nothing;
  insert into _comp (id, root)
  select l.alt_id, l.alt_id from character_links l where l.guild_id = a.guild_id
  on conflict do nothing;

  loop
    update _comp x
    set root = least(x.root, y.root)
    from character_links l
    join _comp y on y.id = l.alt_id
    where l.guild_id = a.guild_id
      and x.id = l.main_id
      and least(x.root, y.root) <> x.root;
    exit when not found;
  end loop;
  loop
    update _comp x
    set root = least(x.root, y.root)
    from character_links l
    join _comp y on y.id = l.main_id
    where l.guild_id = a.guild_id
      and x.id = l.alt_id
      and least(x.root, y.root) <> x.root;
    exit when not found;
  end loop;
  loop
    update _comp c
    set root = p.root
    from _comp p
    where p.id = c.root and p.root <> c.root;
    exit when not found;
  end loop;

  drop table if exists _kept;
  create temp table _kept on commit drop as
  select distinct on (c.root)
    e.character_id, e.min_minor, e.max_minor, e.placed_at, e.power, e.class_name, e.balance
  from _pool e
  join _comp c on c.id = e.character_id
  order by c.root, e.max_minor desc, e.placed_at asc;
  delete from _pool;
  insert into _pool select * from _kept;

  if not exists (select 1 from _pool) then
    insert into auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
    values (a.guild_id, p_auction, null, null, 1, 'no_bids');
    update auctions set status = 'closed', closed_at = now() where id = p_auction;
    return 1;
  end if;

  if v_rule = 'queue' then
    insert into validation_issues (guild_id, code, detail, status)
    values (a.guild_id, 'queue_rule', 'queue rule not configured', 'open');
  end if;

  if v_rule = 'combat_power' and exists (select 1 from _pool where power is not null) then
    select max(power) into v_max_power from _pool where power is not null;
    select array_agg(character_id order by character_id::text)
      into v_tied
    from _pool
    where power = v_max_power;
    v_n_tied := coalesce(array_length(v_tied, 1), 0);
    if v_n_tied = 1 then
      insert into auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
      values (a.guild_id, p_auction, v_tied[1], v_start, 1, 'priority_power');
      update auctions set status = 'closed', closed_at = now() where id = p_auction;
      return 1;
    end if;
    v_idx := auction_draw_index(a.seed, p_auction, v_n_tied);
    v_pick := v_tied[v_idx + 1];
    insert into auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
    values (a.guild_id, p_auction, v_pick, v_start, 1, 'draw');
    insert into draws (guild_id, auction_id, seed_commit, seed_reveal, winner_character_id, drawn_at)
    values (a.guild_id, p_auction, a.seed_hash, a.seed, v_pick, now());
    update auctions set status = 'closed', closed_at = now() where id = p_auction;
    return 1;
  end if;

  if v_rule = 'class' then
    if exists (
      select 1 from _pool p
      where p.class_name = any (coalesce(a.rule_classes, '{}'))
    ) then
      delete from _pool p
      where p.class_name is null
         or not (p.class_name = any (coalesce(a.rule_classes, '{}')));
      v_base := 'priority_class';
    end if;
  end if;

  drop table if exists _remain;
  create temp table _remain on commit drop as select * from _pool;
  drop table if exists _winners;
  create temp table _winners (
    character_id uuid,
    price_minor bigint,
    decided_by text,
    rank int
  ) on commit drop;

  loop
    exit when (select count(*) from _winners) >= v_k;
    exit when not exists (select 1 from _remain);
    v_need := case when v_original then v_k else v_k - (select count(*) from _winners) end;
    drop table if exists _slots;
    create temp table _slots (
      character_id uuid,
      min_minor bigint,
      max_minor bigint,
      from_draw boolean,
      tie_max bigint
    ) on commit drop;

    for rec in
      select max_minor as mx, array_agg(character_id order by character_id::text) as ids
      from _remain
      group by max_minor
      order by max_minor desc
    loop
      exit when v_need <= 0;
      v_group := rec.ids;
      v_group_n := coalesce(array_length(v_group, 1), 0);
      if v_group_n <= v_need then
        insert into _slots (character_id, min_minor, max_minor, from_draw, tie_max)
        select r.character_id, r.min_minor, r.max_minor, false, rec.mx
        from _remain r
        where r.character_id = any (v_group)
        order by r.character_id::text;
        v_need := v_need - v_group_n;
      else
        v_idx := auction_draw_index(a.seed, p_auction, v_group_n);
        v_i := 0;
        while v_i < v_need loop
          v_pick := v_group[((v_idx + v_i) % v_group_n) + 1];
          insert into _slots (character_id, min_minor, max_minor, from_draw, tie_max)
          select r.character_id, r.min_minor, r.max_minor, true, rec.mx
          from _remain r
          where r.character_id = v_pick;
          if not v_any_draw then
            v_any_draw := true;
            v_first_draw := v_pick;
          end if;
          v_i := v_i + 1;
        end loop;
        v_need := 0;
      end if;
    end loop;

    if not exists (select 1 from _slots) then
      exit;
    end if;

    v_need := case when v_original then v_k else v_k - (select count(*) from _winners) end;
    v_kth := null;
    select max_minor into v_kth
    from (
      select max_minor, row_number() over (order by max_minor desc) as rn
      from _remain
    ) t
    where rn = v_need + 1;

    v_progress := false;
    for rec in select * from _slots
    loop
      exit when (select count(*) from _winners) >= v_k;
      if rec.from_draw then
        v_price := rec.tie_max;
      elsif v_kth is null then
        v_price := least(rec.max_minor, greatest(rec.min_minor, v_start));
      else
        v_price := least(rec.max_minor, greatest(rec.min_minor, v_start, v_kth + v_unit));
      end if;
      select balance into v_bal from _remain where character_id = rec.character_id;
      if coalesce(v_bal, 0) < v_price then
        v_fallback := true;
        delete from _remain where character_id = rec.character_id;
        v_original := false;
        v_progress := true;
        exit;
      end if;
      if v_fallback then
        v_decided := 'fallback_balance';
      elsif rec.from_draw then
        v_decided := 'draw';
      elsif v_base <> '' then
        v_decided := v_base;
      elsif (select count(*) from _pool) = 1 then
        v_decided := 'single';
      else
        v_decided := 'proxy';
      end if;
      v_rank := (select count(*) from _winners) + 1;
      insert into _winners values (rec.character_id, v_price, v_decided, v_rank);
      delete from _remain where character_id = rec.character_id;
      v_progress := true;
    end loop;
    if not v_progress then
      exit;
    end if;
    if exists (select 1 from _winners) then
      v_original := false;
    end if;
  end loop;

  if not exists (select 1 from _winners) then
    insert into auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
    values (a.guild_id, p_auction, null, null, 1, 'no_bids');
    update auctions set status = 'closed', closed_at = now() where id = p_auction;
    return 1;
  end if;

  insert into auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
  select a.guild_id, p_auction, character_id, price_minor, rank, decided_by
  from _winners
  order by rank;

  if v_any_draw then
    insert into draws (guild_id, auction_id, seed_commit, seed_reveal, winner_character_id, drawn_at)
    values (a.guild_id, p_auction, a.seed_hash, a.seed, v_first_draw, now());
  end if;

  update auctions set status = 'closed', closed_at = now() where id = p_auction;
  select count(*)::int into v_n from auction_results where auction_id = p_auction;
  return v_n;
end;
$$;

create or replace function guildops_v07.cancel_auction_result(
  p_result bigint,
  p_reason text,
  p_actor uuid
) returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_id bigint;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  select guild_id, id into v_guild, v_id
  from auction_results
  where id = p_result;
  if v_id is null then
    raise exception 'result_missing';
  end if;
  select m.role into v_role
  from memberships m
  where m.user_id = p_actor and m.guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  update auction_results
  set cancelled = true, cancel_reason = p_reason
  where id = p_result;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (
    v_guild,
    p_actor,
    'auction_result_cancel',
    p_result::text,
    coalesce(p_reason, '')
  );
end;
$$;


-- S13/S16/O3/O5: face_read v2, app role, staff, timestamptz bounds
create or replace function guildops_v07.face_read(
  p_token_hash bytea,
  p_guild text,
  p_area text,
  p_tab text,
  p_period text,
  p_today date default (now() at time zone 'Asia/Seoul')::date
)
returns jsonb
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_user uuid;
  v_guild uuid;
  v_role text;
  v_slug text;
  v_name text;
  v_game text;
  v_demo boolean;
  v_area text;
  v_tab text;
  v_period text;
  v_start date;
  v_end date;
  v_me_id uuid;
  v_me_name text;
  v_version bigint;
  v_data jsonb;
  v_guild_json jsonb;
  v_me_json jsonb;
  v_can_draft boolean;
  v_attend_of int;
  v_from timestamptz;
  v_to timestamptz;
  v_staff jsonb;
begin
  if current_user <> 'guildops_app' then
    raise exception 'app_role_required';
  end if;
  v_area := case
    when p_area in ('home', 'guild', 'bank', 'memo') then p_area
    else 'home'
  end;
  v_period := case
    when p_period in ('1d', '7d', '30d') then p_period
    else '7d'
  end;
  v_end := coalesce(p_today, (now() at time zone 'Asia/Seoul')::date);
  v_start := case v_period
    when '1d' then v_end
    when '30d' then v_end - 29
    else v_end - 6
  end;
  v_tab := case v_area
    when 'guild' then
      case when p_tab in ('roster', 'raids', 'contribution', 'source') then p_tab else 'roster' end
    when 'bank' then
      case when p_tab in ('split', 'sales', 'ledger', 'support', 'checks', 'warehouse') then p_tab else 'split' end
    else null
  end;
  v_from := (v_start::timestamp at time zone 'Asia/Seoul');
  v_to := ((v_end + 1)::timestamp at time zone 'Asia/Seoul');

  v_user := null;
  if p_token_hash is not null then
    select s.user_id into v_user
    from find_session(p_token_hash) s
    limit 1;
  end if;
  perform set_config('app.user_id', coalesce(v_user::text, ''), true);

  v_guild := guild_uuid(p_guild);
  v_slug := null;
  v_name := null;
  v_game := null;
  v_demo := false;
  if v_guild is not null then
    select g.slug, g.name, gm.slug, g.is_demo
      into v_slug, v_name, v_game, v_demo
    from guilds g
    join games gm on gm.id = g.game_id
    where g.id = v_guild;
  end if;

  v_role := null;
  if v_user is null then
    if v_slug is not null and coalesce(v_demo, false) then
      v_role := 'member';
    else
      return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 401,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
    end if;
  else
    if v_guild is null or v_slug is null then
      return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 404,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
    end if;
    select m.role into v_role
    from memberships m
    where m.user_id = v_user
      and m.guild_id = v_guild;
    if v_role is null then
      if coalesce(v_demo, false) then
        v_role := 'member';
      else
        return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 404,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
      end if;
    end if;
  end if;

  v_can_draft := v_role in ('operator', 'approver');

  if v_role in ('operator', 'approver') then
    v_staff := jsonb_build_object(
      'split_method_default', coalesce((
        select gp.split_method
        from guild_policies gp
        where gp.guild_id = v_guild
      ), 'equal_split'),
      'pending_runs', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'run_id', sr.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', coalesce(e.boss, ''),
            'method', sr.method,
            'state', case
              when sr.status = 'approved' then 'calculated'
              else 'pending'
            end,
            'total_minor', sr.budget_minor,
            'remainder_minor', sr.remainder_minor,
            'created_by_me', (sr.created_by is not distinct from v_user)
          ) as rec
          from settlement_runs sr
          join events e on e.id = sr.event_id
          where sr.guild_id = v_guild
            and sr.status in ('draft', 'approved')
          order by e.happened_at desc, sr.id
          limit 50
        ) x
      ), '[]'::jsonb)
    );
  else
    v_staff := null;
  end if;

  v_guild_json := jsonb_build_object(
    'slug', coalesce(v_slug, ''),
    'name', coalesce(v_name, ''),
    'game', v_game,
    'is_demo', coalesce(v_demo, false)
  );

  select c.id, c.name
    into v_me_id, v_me_name
  from characters c
  where c.guild_id = v_guild
    and v_user is not null
    and c.owner_user_id = v_user
  order by c.id
  limit 1;

  if v_me_id is null then
    v_me_json := null;
  else
    v_me_json := jsonb_build_object(
      'character_id', v_me_id::text,
      'name', coalesce(v_me_name, '')
    );
  end if;

  select coalesce(v.version, 0) into v_version
  from rm_guild_version v
  where v.guild_id = v_guild;
  v_version := coalesce(v_version, 0);

  if v_area = 'home' then
    v_data := jsonb_build_object(
      'kind', 'home',
      'chips', jsonb_build_object(
        'share_minor', coalesce((
          select sum(d.share_posted_minor)::bigint
          from rm_character_day d
          where d.guild_id = v_guild
            and d.character_id = v_me_id
            and d.day between v_start and v_end
        ), 0),
        'bank_minor', coalesce((
          select b.balance_minor
          from rm_character_bank b
          where b.guild_id = v_guild
            and b.character_id = v_me_id
        ), 0),
        'attend_count', coalesce((
          select sum(d.attend_n)::int
          from rm_character_day d
          where d.guild_id = v_guild
            and d.character_id = v_me_id
            and d.day between v_start and v_end
        ), 0),
        'open_bids', coalesce((
          select count(*)::int
          from bids bd
          join auctions a on a.id = bd.auction_id
          where bd.character_id = v_me_id
            and bd.withdrawn = false
            and a.status in ('open', 'sealed')
            and a.closed_at is null
        ), 0)
      ),
      'combat', coalesce((
        select jsonb_build_object(
          'value', p.value,
          'measured_at', p.measured_at
        )
        from rm_character_power p
        where p.guild_id = v_guild
          and p.character_id = v_me_id
      ), jsonb_build_object('value', null, 'measured_at', null)),
      'raids', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'event_id', e.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', e.boss,
            'attended', exists (
              select 1 from participations p
              where p.event_id = e.id
                and p.character_id = v_me_id
                and p.status = 'present'
            ),
            'state', case
              when exists (
                select 1
                from ledger_entries le
                join settlement_runs sr on sr.id = le.run_id
                where sr.event_id = e.id
                  and le.character_id = v_me_id
                  and le.kind = 'credit'
              ) then 'posted'
              when exists (
                select 1 from settlement_runs sr
                where sr.event_id = e.id
                  and sr.status in ('draft', 'approved')
              ) then 'calculated'
              else 'pending'
            end,
            'share_minor', (
              select le.amount_minor
              from ledger_entries le
              join settlement_runs sr on sr.id = le.run_id
              where sr.event_id = e.id
                and le.character_id = v_me_id
                and le.kind = 'credit'
              limit 1
            )
          ) as rec
          from events e
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
          order by e.happened_at desc, e.id
          limit 50
        ) x
      ), '[]'::jsonb),
      'items', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'auction_id', a.id::text,
            'item', a.item_name,
            'grade', lr.grade,
            'status', case
              when a.status in ('open', 'sealed') or a.closed_at is null then 'open'
              when exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.character_id = v_me_id
                  and r.rank = 1
                  and not r.cancelled
              ) then 'won'
              when exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.decided_by = 'draw'
              ) then 'drawn_lost'
              else 'lost'
            end,
            'price_minor', (
              select r.price_minor
              from auction_results r
              where r.auction_id = a.id
                and r.character_id = v_me_id
                and r.rank = 1
                and not r.cancelled
              limit 1
            )
          ) as rec
          from auctions a
          left join loot_records lr on lr.id = a.loot_record_id
          where a.guild_id = v_guild
            and v_me_id is not null
            and (
              exists (
                select 1 from bids b
                where b.auction_id = a.id
                  and b.character_id = v_me_id
                  and b.withdrawn = false
              )
              or exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.character_id = v_me_id
              )
            )
          order by a.closes_at desc nulls last, a.id
          limit 20
        ) x
      ), '[]'::jsonb),
      'bank_lines', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
            'label', le.kind,
            'amount_minor', le.amount_minor
          ) as rec
          from ledger_entries le
          where le.guild_id = v_guild
            and le.character_id = v_me_id
            and le.created_at >= v_from and le.created_at < v_to
          order by le.created_at desc, le.id desc
          limit 50
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'roster' then
    select count(*)::int into v_attend_of
    from events e
    where e.guild_id = v_guild
      and e.happened_at >= v_from and e.happened_at < v_to;
    v_attend_of := coalesce(v_attend_of, 0);
    v_data := jsonb_build_object(
      'kind', 'guild_roster',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'character_id', c.id::text,
            'name', c.name,
            'class', gc.name,
            'role', gc.role,
            'power', p.value,
            'attend_n', coalesce((
              select sum(d.attend_n)::int
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0),
            'attend_of', v_attend_of
          ) as rec
          from characters c
          left join game_classes gc on gc.id = c.class_id
          left join rm_character_power p
            on p.guild_id = c.guild_id and p.character_id = c.id
          where c.guild_id = v_guild
          order by c.name, c.id
          limit 300
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'raids' then
    v_data := jsonb_build_object(
      'kind', 'guild_raids',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'event_id', e.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', e.boss,
            'attendees', (
              select count(*)::int
              from participations p
              where p.event_id = e.id
                and p.status = 'present'
            )
          ) as rec
          from events e
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
          order by e.happened_at desc, e.id
          limit 100
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'contribution' then
    v_data := jsonb_build_object(
      'kind', 'guild_contribution',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'character_id', c.id::text,
            'name', c.name,
            'attend_n', coalesce((
              select sum(d.attend_n)::int
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0),
            'share_minor', coalesce((
              select sum(d.share_posted_minor)::bigint
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0)
          ) as rec
          from characters c
          where c.guild_id = v_guild
          order by c.name, c.id
          limit 300
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'source' then
    v_data := jsonb_build_object(
      'kind', 'guild_source',
      'tabs', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'tab_id', st.id,
            'name', st.tab_name,
            'area', st.area,
            'calc_role', st.calc_role
          ) as rec
          from sheet_tabs st
          join sheet_intakes si on si.id = st.intake_id
          where st.guild_id = v_guild
            and si.status = 'committed'
          order by st.tab_index, st.id
          limit 200
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'bank' then
    v_data := jsonb_build_object(
      'kind', 'bank',
      'tab', v_tab,
      'totals', jsonb_build_object(
        'guild_bank_minor', coalesce((
          select sum(b.balance_minor)::bigint
          from rm_character_bank b
          where b.guild_id = v_guild
        ), 0),
        'remainder_minor', coalesce((
          select sum(d.remainder_minor)::bigint
          from rm_guild_day d
          where d.guild_id = v_guild
        ), 0),
        'posted_in_range_minor', coalesce((
          select sum(d.posted_minor)::bigint
          from rm_guild_day d
          where d.guild_id = v_guild
            and d.day between v_start and v_end
        ), 0),
        'pending_runs', coalesce((
          select count(*)::int
          from settlement_runs sr
          join events e on e.id = sr.event_id
          where sr.guild_id = v_guild
            and sr.status in ('draft', 'approved')
            and e.happened_at >= v_from and e.happened_at < v_to
        ), 0)
      ),
      'rows', case v_tab
        when 'split' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', sr.id::text,
              'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(e.boss, sr.method),
              'state', case when sr.status = 'posted' then 'posted' else 'calculated' end,
              'amount_minor', case
                when sr.status = 'posted' or v_can_draft then sr.budget_minor
                else null
              end,
              'method', sr.method,
              'note', null
            ) as rec
            from settlement_runs sr
            join events e on e.id = sr.event_id
            where sr.guild_id = v_guild
              and e.happened_at >= v_from and e.happened_at < v_to
            order by e.happened_at desc, sr.id
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'sales' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', a.id::text,
              'date', (coalesce(
                (a.closed_at at time zone 'Asia/Seoul')::date,
                (a.closes_at at time zone 'Asia/Seoul')::date,
                v_end
              ))::text,
              'label', a.item_name,
              'state', case
                when a.closed_at is not null or a.status = 'closed' then 'posted'
                else 'pending'
              end,
              'amount_minor', case
                when a.closed_at is not null or a.status = 'closed' or v_can_draft then (
                  select r.price_minor
                  from auction_results r
                  where r.auction_id = a.id
                    and r.rank = 1
                  order by r.id
                  limit 1
                )
                else null
              end,
              'method', a.rule,
              'note', null
            ) as rec
            from auctions a
            where a.guild_id = v_guild
              and (
                coalesce(
                  (a.closed_at at time zone 'Asia/Seoul')::date,
                  (a.closes_at at time zone 'Asia/Seoul')::date,
                  v_end
                ) between v_start and v_end
                or a.closed_at is null
              )
            order by a.closes_at desc nulls last, a.id
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'ledger' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(c.name, le.kind),
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            left join characters c on c.id = le.character_id and c.guild_id = le.guild_id
            where le.guild_id = v_guild
              and le.kind = 'credit'
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'support' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(c.name, le.kind),
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            left join characters c on c.id = le.character_id and c.guild_id = le.guild_id
            where le.guild_id = v_guild
              and le.kind = 'adjustment'
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'warehouse' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', le.kind,
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            where le.guild_id = v_guild
              and le.kind = 'remainder'
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        else coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', st.id::text,
              'date', (coalesce((si.committed_at at time zone 'Asia/Seoul')::date, v_end))::text,
              'label', st.tab_name,
              'state', 'pending',
              'amount_minor', null,
              'method', st.calc_role,
              'note', null
            ) as rec
            from sheet_tabs st
            join sheet_intakes si on si.id = st.intake_id
            where st.guild_id = v_guild
              and st.calc_role = 'result'
              and si.status = 'committed'
            order by st.tab_index, st.id
            limit 100
          ) x
        ), '[]'::jsonb)
      end
    );
  else
    v_data := jsonb_build_object(
      'kind', 'memo',
      'notes', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'title', st.tab_name,
            'visibility', 'public'
          ) as rec
          from sheet_tabs st
          join sheet_intakes si on si.id = st.intake_id
          where st.guild_id = v_guild
            and st.area = 'memo'
            and si.status = 'committed'
          order by st.tab_index, st.id
          limit 100
        ) x
      ), '[]'::jsonb),
      'reviews', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'title', vi.code,
            'severity', case
              when vi.code ilike '%block%' then 'blocked'
              when vi.status = 'open' then 'check'
              else 'info'
            end
          ) as rec
          from validation_issues vi
          where vi.guild_id = v_guild
          order by vi.id
          limit 100
        ) x
      ), '[]'::jsonb)
    );
  end if;

  return jsonb_build_object(
    'v', 2,
    'ok', true,
    'status', 200,
    'role', v_role,
    'guild', v_guild_json,
    'me', v_me_json,
    'version', v_version,
    'area', v_area,
    'tab', v_tab,
    'period', v_period,
    'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
    'data', v_data,
    'staff', v_staff
  );
end;
$$;

create or replace function guildops_v07.auction_live(
  p_token_hash bytea,
  p_guild text,
  p_auction uuid
)
returns jsonb
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_user uuid;
  v_guild uuid;
  v_role text;
  v_visible boolean;
  v_status text;
  v_closes timestamptz;
  v_closed timestamptz;
  v_rule text;
  v_hash bytea;
  v_seed bytea;
  v_count int;
  v_me uuid;
  v_min bigint;
  v_max bigint;
  v_result jsonb;
  v_out jsonb;
begin
  if current_user <> 'guildops_app' then
    raise exception 'app_role_required';
  end if;
  v_user := null;
  if p_token_hash is not null then
    select s.user_id into v_user
    from find_session(p_token_hash) s
    limit 1;
  end if;
  perform set_config('app.user_id', coalesce(v_user::text, ''), true);

  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    return jsonb_build_object(
      'status', null,
      'closes_at', null,
      'bid_count', 0,
      'my_bid', null,
      'rule', null,
      'seed_hash', null
    );
  end if;

  v_visible := false;
  select true into v_visible
  from guilds g
  where g.id = v_guild;
  select m.role into v_role
  from memberships m
  where m.user_id = v_user
    and m.guild_id = v_guild;
  if v_visible is not true then
    return jsonb_build_object(
      'status', null,
      'closes_at', null,
      'bid_count', 0,
      'my_bid', null,
      'rule', null,
      'seed_hash', null
    );
  end if;
  if v_role is null and v_user is not null then
    return jsonb_build_object(
      'status', null,
      'closes_at', null,
      'bid_count', 0,
      'my_bid', null,
      'rule', null,
      'seed_hash', null
    );
  end if;

  select a.status, a.closes_at, a.closed_at, a.rule, a.seed_hash
    into v_status, v_closes, v_closed, v_rule, v_hash
  from auctions a
  where a.id = p_auction
    and a.guild_id = v_guild;
  if v_status is null then
    return jsonb_build_object(
      'status', null,
      'closes_at', null,
      'bid_count', 0,
      'my_bid', null,
      'rule', null,
      'seed_hash', null
    );
  end if;

  if v_closed is not null then
    select ap.seed into v_seed
    from auctions_public ap
    where ap.id = p_auction;
  else
    v_seed := null;
  end if;

  v_count := coalesce(auction_bid_count(p_auction), 0);

  select c.id into v_me
  from characters c
  where c.guild_id = v_guild
    and v_user is not null
    and c.owner_user_id = v_user
  order by c.id
  limit 1;

  v_min := null;
  v_max := null;
  if v_me is not null then
    select b.min_minor, b.max_minor
      into v_min, v_max
    from bids b
    where b.auction_id = p_auction
      and b.character_id = v_me
      and b.withdrawn = false;
  end if;

  v_result := null;
  if v_closed is not null then
    select jsonb_build_object(
      'character_id', r.character_id::text,
      'price_minor', r.price_minor,
      'decided_by', r.decided_by,
      'rank', r.rank
    )
      into v_result
    from auction_results r
    where r.auction_id = p_auction
      and r.rank = 1
    order by r.id
    limit 1;
  end if;

  v_out := jsonb_build_object(
    'status', v_status,
    'closes_at', v_closes,
    'bid_count', v_count,
    'my_bid', case
      when v_min is null then null
      else jsonb_build_object('min', v_min, 'max', v_max)
    end,
    'rule', v_rule,
    'seed_hash', encode(v_hash, 'hex')
  );
  if v_closed is not null then
    v_out := v_out || jsonb_build_object('seed', encode(v_seed, 'hex'));
  end if;
  if v_result is not null then
    v_out := v_out || jsonb_build_object('result', v_result);
  end if;
  return v_out;
end;
$$;

revoke all on function guildops_v07.find_session(bytea) from public;
revoke all on function guildops_v07.revoke_session(uuid) from public;
revoke all on function guildops_v07.revoke_all_sessions() from public;
revoke all on function guildops_v07.redeem_invite_create_session(bytea, bytea, timestamptz, bytea) from public;
revoke all on function guildops_v07.insert_invite(uuid, uuid, bytea, text, timestamptz, uuid) from public;
revoke all on function guildops_v07.create_invite(uuid, uuid, bytea, text, timestamptz, uuid) from public;
revoke all on function guildops_v07.insert_session(uuid, bytea, text, timestamptz) from public;
revoke all on function guildops_v07.insert_session(uuid, bytea, text, timestamptz) from guildops_app;
revoke all on function guildops_v07.face_read(bytea, text, text, text, text, date) from public;
revoke all on function guildops_v07.auction_live(bytea, text, uuid) from public;
revoke all on function guildops_v07.open_auction(uuid, uuid, bigint, text, text, integer, bigint, uuid) from public;
revoke all on function guildops_v07.place_bid(uuid, uuid, bigint, bigint, uuid) from public;
revoke all on function guildops_v07.withdraw_bid(uuid, uuid, uuid) from public;
revoke all on function guildops_v07.extend_auction(uuid, integer, uuid) from public;
revoke all on function guildops_v07.close_auction(uuid, uuid) from public;
revoke all on function guildops_v07.cancel_auction_result(bigint, text, uuid) from public;

grant execute on function guildops_v07.find_session(bytea) to guildops_app;
grant execute on function guildops_v07.revoke_session(uuid) to guildops_app;
grant execute on function guildops_v07.revoke_all_sessions() to guildops_app;
grant execute on function guildops_v07.redeem_invite_create_session(bytea, bytea, timestamptz, bytea) to guildops_app;
grant execute on function guildops_v07.insert_invite(uuid, uuid, bytea, text, timestamptz, uuid) to guildops_app;
grant execute on function guildops_v07.create_invite(uuid, uuid, bytea, text, timestamptz, uuid) to guildops_app;
grant execute on function guildops_v07.face_read(bytea, text, text, text, text, date) to guildops_app;
grant execute on function guildops_v07.auction_live(bytea, text, uuid) to guildops_app;
grant execute on function guildops_v07.open_auction(uuid, uuid, bigint, text, text, integer, bigint, uuid) to guildops_app;
grant execute on function guildops_v07.place_bid(uuid, uuid, bigint, bigint, uuid) to guildops_app;
grant execute on function guildops_v07.withdraw_bid(uuid, uuid, uuid) to guildops_app;
grant execute on function guildops_v07.extend_auction(uuid, integer, uuid) to guildops_app;
grant execute on function guildops_v07.close_auction(uuid, uuid) to guildops_app;
grant execute on function guildops_v07.cancel_auction_result(bigint, text, uuid) to guildops_app;
