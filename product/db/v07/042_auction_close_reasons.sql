-- 042: the auction close says why nobody won (G1, QA 2026-11-30 walkthrough run 4 items 1 and 4).
-- Run 4: a skill item (전투력 우선), one member bid 2100-2500, start 2000, no combat power linked in the guild, the
-- bidder's posted bank balance 33. close_auction (019) dropped the bidder from the priority step (§05.3, correct),
-- priced the single bid at 2100 (B3, correct), skipped it because 33 < 2100 (B11, adopted), and then wrote
-- decided_by 'no_bids', so the screen showed the revealed bid next to "입찰이 없어 미거래예요".
-- The rules stay as adopted (v0.7 §05.2 B1-B15, §05.3). This migration only records the reasons:
--   * decided_by 'no_payable' when there were valid bids but B11 skipped every bidder ('no_bids' stays for an
--     auction with no valid bid);
--   * auction_exclusions: one row per bidder the close left out and why ('no_power' = no combat power at a
--     combat_power item, 'balance_short' = B11). Written only by close_auction (security definer); guild members
--     read them like auction_results. Rows exist only after the close, when every bid is public anyway (B6).
-- close_auction is 019's body with those three writes added; nothing else changes. Mirror: product/face/lib/bids/rules.js.

alter table guildops_v07.auction_results drop constraint if exists auction_results_decided_by_check;
alter table guildops_v07.auction_results add constraint auction_results_decided_by_check
  check (decided_by in ('proxy','single','priority_power','priority_class','queue','draw','no_bids','no_payable','fallback_balance'));

create table if not exists guildops_v07.auction_exclusions (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  auction_id uuid not null,
  character_id uuid not null,
  reason text not null check (reason in ('no_power','balance_short')),
  created_at timestamptz not null default now(),
  foreign key (guild_id, auction_id) references guildops_v07.auctions(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);
create index if not exists auction_exclusions_guild_auction_idx
  on guildops_v07.auction_exclusions (guild_id, auction_id, created_at);

revoke all on table guildops_v07.auction_exclusions from public, anon, authenticated;
grant select on guildops_v07.auction_exclusions to guildops_app;
alter table guildops_v07.auction_exclusions enable row level security;
drop policy if exists app_select on guildops_v07.auction_exclusions;
create policy app_select on guildops_v07.auction_exclusions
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

  -- §05.3: a bidder without combat power drops out of the priority step. Record who, so the result screen says
  -- so instead of a bare 미거래. When nobody has power, everyone is recorded and the auction falls to 05.2.
  if v_rule = 'combat_power' then
    insert into auction_exclusions (guild_id, auction_id, character_id, reason)
    select a.guild_id, p_auction, p.character_id, 'no_power'
    from _pool p
    where p.power is null
    order by p.character_id::text;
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
        -- B11: this bidder's posted balance does not cover the price; the next one gets their own B1 price.
        insert into auction_exclusions (guild_id, auction_id, character_id, reason)
        values (a.guild_id, p_auction, rec.character_id, 'balance_short');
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

  -- _pool had bids (the empty case returned no_bids above), so nobody won only because B11 skipped every bidder.
  -- 2026-11-30 run 4 wrote no_bids here and the screen said "입찰이 없어" next to a revealed bid.
  if not exists (select 1 from _winners) then
    insert into auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
    values (a.guild_id, p_auction, null, null, 1, 'no_payable');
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


revoke all on function guildops_v07.close_auction(uuid, uuid) from public;
grant execute on function guildops_v07.close_auction(uuid, uuid) to guildops_app;
