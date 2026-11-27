-- Range bids, public draw, and priority rules for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. pgcrypto lives in schema extensions. Amounts are bigint minimum units.
-- close_auction is security definer so auction_results can be written without a table insert grant.

alter table guildops_v07.auctions
  add column if not exists loot_record_id bigint,
  add column if not exists qty int not null default 1 check (qty >= 1),
  add column if not exists unit_minor bigint not null default 100 check (unit_minor > 0),
  add column if not exists closes_at timestamptz,
  add column if not exists rule text not null default 'none',
  add column if not exists rule_classes text[] not null default '{}',
  add column if not exists seed_hash bytea,
  add column if not exists seed bytea,
  add column if not exists closed_at timestamptz,
  add column if not exists created_by uuid;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'auctions_rule_check'
      and conrelid = 'guildops_v07.auctions'::regclass
  ) then
    alter table guildops_v07.auctions
      add constraint auctions_rule_check
      check (rule in ('none','combat_power','class','queue'));
  end if;
end
$$;

alter table guildops_v07.bids
  add column if not exists placed_at timestamptz not null default now(),
  add column if not exists withdrawn boolean not null default false;

alter table guildops_v07.characters
  add column if not exists class_id bigint references guildops_v07.game_classes(id);

alter table guildops_v07.guild_policies
  add column if not exists bid_eligibility text not null default 'participants';

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'guild_policies_bid_eligibility_check'
      and conrelid = 'guildops_v07.guild_policies'::regclass
  ) then
    alter table guildops_v07.guild_policies
      add constraint guild_policies_bid_eligibility_check
      check (bid_eligibility in ('participants','members'));
  end if;
end
$$;

create table if not exists guildops_v07.auction_results (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  auction_id uuid not null,
  character_id uuid,
  price_minor bigint,
  rank int not null,
  decided_by text not null check (decided_by in ('proxy','single','priority_power','priority_class','queue','draw','no_bids','fallback_balance')),
  cancelled boolean not null default false,
  cancel_reason text,
  created_at timestamptz not null default now(),
  foreign key (guild_id, auction_id) references guildops_v07.auctions(guild_id, id)
);

create table if not exists guildops_v07.item_category_rules (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  category text not null,
  rule text not null check (rule in ('none','combat_power','class','queue')),
  rule_classes text[] not null default '{}',
  unique (guild_id, category)
);

drop view if exists guildops_v07.auctions_public;
create view guildops_v07.auctions_public
with (security_barrier = true) as
select
  a.id,
  a.guild_id,
  a.event_id,
  a.item_name,
  a.start_minor,
  a.status,
  a.loot_record_id,
  a.qty,
  a.unit_minor,
  a.closes_at,
  a.rule,
  a.rule_classes,
  a.seed_hash,
  case when a.closed_at is not null then a.seed end as seed,
  a.closed_at,
  a.created_by
from guildops_v07.auctions a
where
  a.guild_id in (select id from guildops_v07.guilds where is_demo)
  or a.guild_id in (
    select m.guild_id
    from guildops_v07.memberships m
    where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
  );

revoke all on table guildops_v07.auction_results from public, anon, authenticated;
revoke all on table guildops_v07.item_category_rules from public, anon, authenticated;
revoke all on table guildops_v07.auctions_public from public, anon, authenticated;

grant select on guildops_v07.auction_results to guildops_app;
grant select on guildops_v07.item_category_rules to guildops_app;
grant select on guildops_v07.auctions_public to guildops_app;
grant insert, update on guildops_v07.auctions to guildops_app;
grant insert, update on guildops_v07.bids to guildops_app;
grant usage, select on all sequences in schema guildops_v07 to guildops_app;

revoke select (seed) on guildops_v07.auctions from guildops_app;

alter table guildops_v07.auction_results enable row level security;
alter table guildops_v07.item_category_rules enable row level security;

drop policy if exists app_select on guildops_v07.auction_results;
create policy app_select on guildops_v07.auction_results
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

drop policy if exists app_select on guildops_v07.item_category_rules;
create policy app_select on guildops_v07.item_category_rules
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

drop policy if exists app_select on guildops_v07.bids;
create policy app_select on guildops_v07.bids
  for select
  to guildops_app
  using (
    (
      guild_id in (select id from guildops_v07.guilds where is_demo)
      or guild_id in (
        select m.guild_id
        from guildops_v07.memberships m
        where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
      )
    )
    and (
      exists (
        select 1
        from guildops_v07.auctions a
        where a.id = bids.auction_id
          and a.closed_at is not null
      )
      or character_id in (
        select c.id
        from guildops_v07.characters c
        where c.owner_user_id = nullif(current_setting('app.user_id', true), '')::uuid
      )
    )
  );

drop policy if exists operator_insert on guildops_v07.auctions;
create policy operator_insert on guildops_v07.auctions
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

drop policy if exists operator_update on guildops_v07.auctions;
create policy operator_update on guildops_v07.auctions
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

drop policy if exists app_insert_bid on guildops_v07.bids;
create policy app_insert_bid on guildops_v07.bids
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and not g.is_demo
    )
  );

drop policy if exists app_update_bid on guildops_v07.bids;
create policy app_update_bid on guildops_v07.bids
  for update
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and not g.is_demo
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and not g.is_demo
    )
  );

create or replace function guildops_v07.auction_draw_index(p_seed bytea, p_auction uuid, p_n int)
returns int
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_n is null or p_n <= 0 then
    return 0;
  end if;
  return (
    ('x' || substr(encode(extensions.digest(p_seed || convert_to(p_auction::text, 'UTF8'), 'sha256'), 'hex'), 1, 8))::bit(32)::bigint
    % p_n
  )::int;
end;
$$;

create or replace function guildops_v07.auction_bid_count(p_auction uuid)
returns int
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_n int;
  v_user uuid;
begin
  v_user := nullif(current_setting('app.user_id', true), '')::uuid;
  select guild_id into v_guild from auctions where id = p_auction;
  if v_guild is null then
    return 0;
  end if;
  if not exists (select 1 from guilds where id = v_guild and is_demo)
     and not exists (
       select 1 from memberships m
       where m.guild_id = v_guild and m.user_id = v_user
     ) then
    return 0;
  end if;
  select count(*)::int into v_n
  from bids
  where auction_id = p_auction and withdrawn = false;
  return coalesce(v_n, 0);
end;
$$;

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
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_session uuid;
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
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_actor then
    raise exception 'not_operator';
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
security invoker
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
  insert into bids (
    guild_id, auction_id, character_id, min_minor, max_minor, placed_at, withdrawn
  ) values (
    v_guild, p_auction, p_character, v_min, p_max, now(), false
  )
  on conflict (auction_id, character_id) do update
    set min_minor = excluded.min_minor,
        max_minor = excluded.max_minor,
        placed_at = excluded.placed_at,
        withdrawn = false;
end;
$$;

create or replace function guildops_v07.withdraw_bid(
  p_auction uuid,
  p_character uuid,
  p_actor uuid
) returns void
language plpgsql
security invoker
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

create or replace function guildops_v07.extend_auction(
  p_auction uuid,
  p_hours int,
  p_actor uuid
) returns timestamptz
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_session uuid;
  v_guild uuid;
  v_role text;
  v_status text;
  v_closed timestamptz;
  v_closes timestamptz;
  v_hours int;
begin
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_actor then
    raise exception 'not_operator';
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
  v_session uuid;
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
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_actor then
    raise exception 'not_operator';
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
      and least(x.root, y.root) is distinct from x.root;
    exit when not found;
  end loop;
  loop
    update _comp x
    set root = least(x.root, y.root)
    from character_links l
    join _comp y on y.id = l.main_id
    where l.guild_id = a.guild_id
      and x.id = l.alt_id
      and least(x.root, y.root) is distinct from x.root;
    exit when not found;
  end loop;
  loop
    update _comp c
    set root = p.root
    from _comp p
    where p.id = c.root and p.root is distinct from c.root;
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
  v_session uuid;
  v_guild uuid;
  v_role text;
  v_id bigint;
begin
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_actor then
    raise exception 'not_operator';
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

revoke all on function guildops_v07.auction_draw_index(bytea, uuid, integer) from public;
revoke all on function guildops_v07.auction_bid_count(uuid) from public;
revoke all on function guildops_v07.open_auction(uuid, uuid, bigint, text, text, integer, bigint, uuid) from public;
revoke all on function guildops_v07.place_bid(uuid, uuid, bigint, bigint, uuid) from public;
revoke all on function guildops_v07.withdraw_bid(uuid, uuid, uuid) from public;
revoke all on function guildops_v07.extend_auction(uuid, integer, uuid) from public;
revoke all on function guildops_v07.close_auction(uuid, uuid) from public;
revoke all on function guildops_v07.cancel_auction_result(bigint, text, uuid) from public;

grant execute on function guildops_v07.auction_draw_index(bytea, uuid, integer) to guildops_app;
grant execute on function guildops_v07.auction_bid_count(uuid) to guildops_app;
grant execute on function guildops_v07.open_auction(uuid, uuid, bigint, text, text, integer, bigint, uuid) to guildops_app;
grant execute on function guildops_v07.place_bid(uuid, uuid, bigint, bigint, uuid) to guildops_app;
grant execute on function guildops_v07.withdraw_bid(uuid, uuid, uuid) to guildops_app;
grant execute on function guildops_v07.extend_auction(uuid, integer, uuid) to guildops_app;
grant execute on function guildops_v07.close_auction(uuid, uuid) to guildops_app;
grant execute on function guildops_v07.cancel_auction_result(bigint, text, uuid) to guildops_app;
