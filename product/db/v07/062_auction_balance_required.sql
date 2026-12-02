-- 062: the guild bank pays every auction award (D99, min 2026-12-02 "B11 필수").
-- for guildops_v07 on project ax-guildops only. Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07. Idempotent. Apply after 061.
--
-- Before: B11 (v0.7 §05.2) checked the winner's bank balance only for an ordinary award. A priority award
-- (§05.3, e.g. 스킬류 = 전투력 우선 at the start price) did not check it (plan 18 design), so in the 2026-11-30 QA a
-- member with a bank balance of 62 won a 2000 start-price item. Nothing was taken from anyone's bank either: the
-- close wrote auction_results and no ledger row, and B11 counted only posted reward credits (not opening balances,
-- withdrawals or earlier auction prices), so one balance could pay for any number of items.
--
-- Now (min decided B11 is mandatory for every award, ordinary and priority):
--   * Balance = the member's guild bank balance, the same sum the bank screen shows (personal_balance: rewards,
--     opening balances, withdrawals, and the auction prices below). Lower than the price → that winner is skipped.
--   * Ordinary order (05.2) is unchanged: skip, the next bidder gets their own B1 price ('balance_short',
--     'fallback_balance').
--   * Priority order (05.3 combat_power): candidates by combat power, high to low; a power tie is ordered by the same
--     public draw (rotation from auction_draw_index). A candidate whose balance is below the start price is skipped
--     ('balance_short_power') and the next by power is tried. The winner reads 'priority_power' / 'draw' when nobody
--     was skipped, 'fallback_power' when someone was. Bidders without power stay out of the priority step (§05.3,
--     042 'no_power'); the step only falls to 05.2 when nobody has power, as before.
--   * Nobody in that rule's order can pay → 'no_payable' (042), with one exclusion row per skipped bidder, so the
--     close card can count who each rule skipped.
--   * Each award writes one negative 'auction_payment' ledger row on the winner's character (no settlement run) and
--     sets auction_results.paid_from_bank. Cancelling the result (B14) writes one matching 'auction_refund' row.
--   * The closing auction row and the bidders' character rows are locked, so two closes can not spend one balance.
--
-- Function bodies: close_auction is 042's with the changes marked "062"; cancel_auction_result is 019's plus the
-- refund; bank_personal_read is 025's and export_rows is 033's with the two new kinds added to their kind lists;
-- rm_ledger_char_bank is 025's with the two kinds added. Mirror: product/face/lib/bids/rules.js.

alter table guildops_v07.auction_results drop constraint if exists auction_results_decided_by_check;
alter table guildops_v07.auction_results add constraint auction_results_decided_by_check
  check (decided_by in (
    'proxy','single','priority_power','priority_class','queue','draw','no_bids','no_payable','fallback_balance',
    'fallback_power'
  ));
alter table guildops_v07.auction_results add column if not exists paid_from_bank boolean not null default false;
create unique index if not exists auction_results_guild_id_uidx on guildops_v07.auction_results (guild_id, id);

alter table guildops_v07.auction_exclusions drop constraint if exists auction_exclusions_reason_check;
alter table guildops_v07.auction_exclusions add constraint auction_exclusions_reason_check
  check (reason in ('no_power','balance_short','balance_short_power'));

alter table guildops_v07.ledger_entries add column if not exists auction_result_id bigint;
do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'ledger_entries_auction_result_fk'
      and conrelid = 'guildops_v07.ledger_entries'::regclass
  ) then
    alter table guildops_v07.ledger_entries
      add constraint ledger_entries_auction_result_fk
      foreign key (guild_id, auction_result_id) references guildops_v07.auction_results(guild_id, id);
  end if;
end $$;
alter table guildops_v07.ledger_entries drop constraint if exists ledger_entries_kind_check;
alter table guildops_v07.ledger_entries
  add constraint ledger_entries_kind_check
  check (kind in ('credit', 'remainder', 'adjustment', 'withdrawal', 'opening', 'auction_payment', 'auction_refund'));
alter table guildops_v07.ledger_entries drop constraint if exists ledger_entries_source_check;
alter table guildops_v07.ledger_entries
  add constraint ledger_entries_source_check check (
    (kind in ('credit', 'remainder', 'adjustment') and run_id is not null)
    or (kind = 'withdrawal' and withdrawal_id is not null and amount_minor < 0 and character_id is not null)
    or (kind = 'opening' and opening_batch_id is not null and character_id is not null)
    or (kind = 'auction_payment' and auction_result_id is not null and amount_minor < 0 and character_id is not null)
    or (kind = 'auction_refund' and auction_result_id is not null and amount_minor > 0 and character_id is not null)
  );
-- One price and at most one refund per award.
create unique index if not exists ledger_entries_auction_once
  on guildops_v07.ledger_entries (auction_result_id, kind)
  where auction_result_id is not null;

-- The personal bank balance (personal_balance, the bank read model) counts the auction price and its refund.
create or replace function guildops_v07.rm_ledger_char_bank(p_kind text, p_amount bigint)
returns bigint
language sql
immutable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select case
    when p_kind in ('credit', 'adjustment', 'payment', 'withdrawal', 'opening', 'auction_payment', 'auction_refund')
      then coalesce(p_amount, 0)
    else 0
  end;
$$;

-- Internal (no app grant): write the bank charge for every award of one auction. Called by close_auction only.
create or replace function guildops_v07.auction_charge_winners(p_auction uuid, p_actor uuid)
returns int
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_n int;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  insert into ledger_entries (guild_id, run_id, character_id, amount_minor, kind, auction_result_id, created_by)
  select r.guild_id, null, r.character_id, -r.price_minor, 'auction_payment', r.id, p_actor
  from auction_results r
  where r.auction_id = p_auction
    and r.character_id is not null
    and coalesce(r.price_minor, 0) > 0
    and not r.cancelled
    and not exists (
      select 1 from ledger_entries le where le.auction_result_id = r.id and le.kind = 'auction_payment'
    );
  get diagnostics v_n = row_count;
  update auction_results r
  set paid_from_bank = true
  where r.auction_id = p_auction
    and exists (select 1 from ledger_entries le where le.auction_result_id = r.id and le.kind = 'auction_payment');
  return v_n;
end;
$$;
revoke all on function guildops_v07.auction_charge_winners(uuid, uuid) from public;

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
  -- 062: lock the auction so two closes of it run one after the other.
  select * into a from auctions where id = p_auction for update;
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

  -- 062: lock the bidders' characters before reading their balances, so a close of another auction with the same
  -- bidder waits and then sees this close's price in the balance.
  perform 1
  from characters ch
  where ch.guild_id = a.guild_id
    and ch.id in (select b.character_id from bids b where b.auction_id = p_auction and b.withdrawn = false)
  order by ch.id
  for update;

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
    -- 062: the guild bank balance the member sees (rewards, opening balance, withdrawals, auction prices).
    personal_balance(a.guild_id, b.character_id)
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

  -- 062: B11 for the priority order too. Candidates by combat power, high to low; a power tie is ordered by the public
  -- draw (the drawn one first, then the rotation after it, as 05.2 does for several slots). A candidate whose bank
  -- balance is below the start price is skipped and recorded ('balance_short_power'); the next one is tried. Nobody
  -- with power can pay → no_payable. Bidders without power stay out (§05.3), as before.
  if v_rule = 'combat_power' and exists (select 1 from _pool where power is not null) then
    v_winner := null;
    for rec in
      select power as pw, array_agg(character_id order by character_id::text) as ids
      from _pool
      where power is not null
      group by power
      order by power desc
    loop
      v_tied := rec.ids;
      v_n_tied := coalesce(array_length(v_tied, 1), 0);
      if v_n_tied > 1 then
        v_idx := auction_draw_index(a.seed, p_auction, v_n_tied);
        if not v_any_draw then
          v_any_draw := true;
          v_first_draw := v_tied[v_idx + 1];
        end if;
      else
        v_idx := 0;
      end if;
      v_i := 0;
      while v_i < v_n_tied loop
        v_pick := v_tied[((v_idx + v_i) % v_n_tied) + 1];
        select balance into v_bal from _pool where character_id = v_pick;
        if coalesce(v_bal, 0) < v_start then
          insert into auction_exclusions (guild_id, auction_id, character_id, reason)
          values (a.guild_id, p_auction, v_pick, 'balance_short_power');
          v_fallback := true;
        else
          v_winner := v_pick;
          v_decided := case
            when v_fallback then 'fallback_power'
            when v_n_tied > 1 then 'draw'
            else 'priority_power'
          end;
          exit;
        end if;
        v_i := v_i + 1;
      end loop;
      exit when v_winner is not null;
    end loop;

    if v_winner is null then
      insert into auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
      values (a.guild_id, p_auction, null, null, 1, 'no_payable');
      update auctions set status = 'closed', closed_at = now() where id = p_auction;
      return 1;
    end if;
    insert into auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
    values (a.guild_id, p_auction, v_winner, v_start, 1, v_decided);
    if v_any_draw then
      insert into draws (guild_id, auction_id, seed_commit, seed_reveal, winner_character_id, drawn_at)
      values (a.guild_id, p_auction, a.seed_hash, a.seed, v_first_draw, now());
    end if;
    perform auction_charge_winners(p_auction, p_actor);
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

  -- 062: each winner pays their price from the guild bank.
  perform auction_charge_winners(p_auction, p_actor);
  update auctions set status = 'closed', closed_at = now() where id = p_auction;
  select count(*)::int into v_n from auction_results where auction_id = p_auction;
  return v_n;
end;
$$;


revoke all on function guildops_v07.close_auction(uuid, uuid) from public;
grant execute on function guildops_v07.close_auction(uuid, uuid) to guildops_app;


-- B14 cancel (019 body) + 062: give the price back to the winner's bank once.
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
  -- 062: the cancelled winner gets the price back (one refund per award; nothing for a close before 062).
  insert into ledger_entries (guild_id, run_id, character_id, amount_minor, kind, auction_result_id, created_by)
  select le.guild_id, null, le.character_id, -le.amount_minor, 'auction_refund', le.auction_result_id, p_actor
  from ledger_entries le
  where le.auction_result_id = p_result
    and le.kind = 'auction_payment'
    and not exists (
      select 1 from ledger_entries x where x.auction_result_id = p_result and x.kind = 'auction_refund'
    );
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
revoke all on function guildops_v07.cancel_auction_result(bigint, text, uuid) from public;
grant execute on function guildops_v07.cancel_auction_result(bigint, text, uuid) to guildops_app;

-- 025 body; 062 adds the auction price and refund to a member's bank history.
create or replace function guildops_v07.bank_personal_read(p_guild text, p_actor uuid)
returns jsonb
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_me uuid;
  v_out jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  v_role := bank_role(v_guild, p_actor);
  if v_role is null then
    raise exception 'not_member';
  end if;
  select c.id into v_me from characters c
  where c.guild_id = v_guild and c.owner_user_id = p_actor
  order by c.id
  limit 1;
  v_out := jsonb_build_object(
    'role', v_role,
    'me', case when v_me is null then null else jsonb_build_object(
      'character_id', v_me::text,
      'name', (select c.name from characters c where c.id = v_me),
      'balance_minor', personal_balance(v_guild, v_me),
      'open_request_minor', (
        select coalesce(sum(w.amount_minor), 0) from withdrawal_requests w
        where w.guild_id = v_guild and w.character_id = v_me and w.status = 'requested'
      ),
      'entries', coalesce((
        select jsonb_agg(x.rec order by x.at desc)
        from (
          select le.created_at as at, jsonb_build_object(
            'id', le.id,
            'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
            'kind', le.kind,
            'amount_minor', le.amount_minor,
            'confirmed', case
              when le.kind = 'withdrawal' then exists (
                select 1 from withdrawal_requests w where w.id = le.withdrawal_id and w.confirmed_at is not null
              )
              else true
            end
          ) as rec
          from ledger_entries le
          where le.guild_id = v_guild and le.character_id = v_me
            and le.kind in ('credit', 'adjustment', 'withdrawal', 'opening', 'auction_payment', 'auction_refund')
          order by le.created_at desc
          limit 50
        ) x
      ), '[]'::jsonb)
    ) end,
    'requests', case when v_me is null then '[]'::jsonb else coalesce((
      select jsonb_agg(jsonb_build_object(
        'id', w.id,
        'amount_minor', w.amount_minor,
        'receive_name', (select c.name from characters c where c.id = w.receive_character_id),
        'status', w.status,
        'reason', w.reject_reason,
        'confirmed', w.confirmed_at is not null,
        'date', ((w.requested_at at time zone 'Asia/Seoul')::date)::text
      ) order by w.requested_at desc)
      from withdrawal_requests w
      where w.guild_id = v_guild and w.requested_by = p_actor
    ), '[]'::jsonb) end,
    'receivable', case when v_me is null then '[]'::jsonb else coalesce((
      select jsonb_agg(jsonb_build_object('character_id', c.id::text, 'name', c.name) order by c.name)
      from characters c
      where c.guild_id = v_guild and (
        c.id = v_me or exists (
          select 1 from character_links cl
          where cl.guild_id = v_guild
            and ((cl.main_id = v_me and cl.alt_id = c.id) or (cl.alt_id = v_me and cl.main_id = c.id))
        )
      )
    ), '[]'::jsonb) end,
    'members', case when v_role in ('operator', 'approver') then coalesce((
      select jsonb_agg(jsonb_build_object(
        'character_id', c.id::text,
        'name', c.name,
        'balance_minor', personal_balance(v_guild, c.id),
        'open_request_minor', (
          select coalesce(sum(w.amount_minor), 0) from withdrawal_requests w
          where w.guild_id = v_guild and w.character_id = c.id and w.status = 'requested'
        )
      ) order by c.name)
      from (select * from characters where guild_id = v_guild order by name limit 300) c
    ), '[]'::jsonb) else null end
  );
  return v_out;
end;
$$;

-- 033 body; 062 adds the auction price and refund to the ledger export.
create or replace function guildops_v07.export_rows(p_guild text, p_actor uuid, p_kind text, p_period text)
returns jsonb
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_char uuid;
  v_staff boolean;
  v_since timestamptz;
  v_out jsonb := '[]'::jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  if p_kind not in ('participation', 'splits', 'ledger', 'balances') then
    raise exception 'bad_export_kind';
  end if;
  v_guild := guild_uuid(p_guild);
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null then
    return null;
  end if;
  v_staff := v_role in ('operator', 'approver');
  select c.id into v_char from characters c
   where c.guild_id = v_guild and c.owner_user_id = p_actor order by c.id limit 1;
  v_since := case p_period when '1d' then now() - interval '1 day' when '7d' then now() - interval '7 days'
                           when '30d' then now() - interval '30 days' else null end;

  if p_kind = 'participation' then
    select coalesce(jsonb_agg(jsonb_build_object(
      'date', to_char(e.happened_at at time zone 'Asia/Seoul', 'YYYY-MM-DD'),
      'content', case when e.content_kind = 'siege' then '공성' else '보탐' end,
      'boss', e.boss,
      'character', c.name,
      'present', 1
    ) order by e.happened_at, c.name), '[]'::jsonb) into v_out
    from participations p
    join events e on e.guild_id = p.guild_id and e.id = p.event_id
    join characters c on c.guild_id = p.guild_id and c.id = p.character_id
    where p.guild_id = v_guild and e.roster_status = 'confirmed'
      and (v_since is null or e.happened_at >= v_since)
      and (v_staff or p.character_id = v_char);
  elsif p_kind = 'splits' then
    select coalesce(jsonb_agg(row_j order by row_j->>'date', row_j->>'character'), '[]'::jsonb) into v_out
    from (
      select jsonb_build_object(
        'date', to_char(e.happened_at at time zone 'Asia/Seoul', 'YYYY-MM-DD'),
        'content', case when e.content_kind = 'siege' then '공성' else '보탐' end,
        'boss', e.boss,
        'method', r.method,
        'character', c.name,
        'amount', sl.amount_minor,
        'status', case when r.status = 'posted' then '반영됨' when r.status = 'rejected' then '반려됨' else '계산됨' end
      ) as row_j
      from settlement_lines sl
      join settlement_runs r on r.guild_id = sl.guild_id and r.id = sl.run_id
      join events e on e.guild_id = r.guild_id and e.id = r.event_id
      join characters c on c.guild_id = sl.guild_id and c.id = sl.character_id
      where sl.guild_id = v_guild
        and (v_staff or (sl.character_id = v_char and r.status = 'posted'))
        and (v_staff or r.status = 'posted')
    ) x;
  elsif p_kind = 'ledger' then
    select coalesce(jsonb_agg(jsonb_build_object(
      'date', to_char(le.created_at at time zone 'Asia/Seoul', 'YYYY-MM-DD'),
      'kind', le.kind,
      'character', coalesce(c.name, '길드 잔여'),
      'amount', le.amount_minor,
      'confirmed', ''
    ) order by le.created_at, le.id), '[]'::jsonb) into v_out
    from ledger_entries le
    left join characters c on c.guild_id = le.guild_id and c.id = le.character_id
    where le.guild_id = v_guild and le.kind in (
      'credit', 'adjustment', 'withdrawal', 'opening', 'remainder', 'auction_payment', 'auction_refund'
    )
      and (v_staff or (le.character_id = v_char and le.kind <> 'remainder'));
  else
    select coalesce(jsonb_agg(jsonb_build_object(
      'character', c.name,
      'balance', guildops_v07.personal_balance(v_guild, c.id),
      'requested', coalesce((
        select sum(w.amount_minor) from withdrawal_requests w
        where w.guild_id = v_guild and w.character_id = c.id and w.status = 'requested'), 0)
    ) order by c.name), '[]'::jsonb) into v_out
    from characters c
    where c.guild_id = v_guild and (v_staff or c.id = v_char);
  end if;
  return v_out;
end;
$$;
