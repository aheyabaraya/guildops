-- 025: personal bank, withdrawal requests, item delivery, opening balances (F3, D76)
-- for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change. Do not rewrite earlier files.
-- D76: the operator pays in game first, then presses 처리함; that writes one negative
-- `withdrawal` ledger row. A different approver confirms afterwards; until then the row
-- shows as 미확인. Balances are ledger sums only. No split amounts are computed here.

-- Ledger: rows that are not settlement credits.
alter table guildops_v07.ledger_entries alter column run_id drop not null;
alter table guildops_v07.ledger_entries add column if not exists withdrawal_id bigint;
alter table guildops_v07.ledger_entries add column if not exists opening_batch_id bigint;
alter table guildops_v07.ledger_entries add column if not exists created_by uuid references guildops_v07.users(id);
alter table guildops_v07.ledger_entries drop constraint if exists ledger_entries_kind_check;
alter table guildops_v07.ledger_entries
  add constraint ledger_entries_kind_check
  check (kind in ('credit', 'remainder', 'adjustment', 'withdrawal', 'opening'));
alter table guildops_v07.ledger_entries drop constraint if exists ledger_entries_source_check;
alter table guildops_v07.ledger_entries
  add constraint ledger_entries_source_check check (
    (kind in ('credit', 'remainder', 'adjustment') and run_id is not null)
    or (kind = 'withdrawal' and withdrawal_id is not null and amount_minor < 0 and character_id is not null)
    or (kind = 'opening' and opening_batch_id is not null and character_id is not null)
  );

-- Personal balance read model now counts withdrawals (negative) and opening balances.
create or replace function guildops_v07.rm_ledger_char_bank(p_kind text, p_amount bigint)
returns bigint
language sql
immutable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select case
    when p_kind in ('credit', 'adjustment', 'payment', 'withdrawal', 'opening') then coalesce(p_amount, 0)
    else 0
  end;
$$;

create table if not exists guildops_v07.withdrawal_requests (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  character_id uuid not null,
  receive_character_id uuid not null,
  amount_minor bigint not null check (amount_minor > 0),
  status text not null default 'requested'
    check (status in ('requested', 'processed', 'rejected', 'cancelled')),
  reject_reason text check (reject_reason is null or char_length(reject_reason) <= 200),
  requested_by uuid not null references guildops_v07.users(id),
  requested_at timestamptz not null default now(),
  processed_by uuid references guildops_v07.users(id),
  processed_at timestamptz,
  confirmed_by uuid references guildops_v07.users(id),
  confirmed_at timestamptz,
  ledger_entry_id bigint,
  unique (guild_id, id),
  check (status <> 'rejected' or reject_reason is not null),
  check (confirmed_by is null or confirmed_by <> processed_by),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id),
  foreign key (guild_id, receive_character_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.item_deliveries (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  auction_id uuid not null,
  character_id uuid not null,
  delivered_by uuid not null references guildops_v07.users(id),
  delivered_at timestamptz not null default now(),
  confirmed_by uuid references guildops_v07.users(id),
  confirmed_at timestamptz,
  undone_by uuid references guildops_v07.users(id),
  undone_at timestamptz,
  unique (guild_id, id),
  check (confirmed_by is null or confirmed_by <> delivered_by),
  foreign key (guild_id, auction_id) references guildops_v07.auctions(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

create unique index if not exists item_deliveries_active
  on guildops_v07.item_deliveries (guild_id, auction_id)
  where undone_at is null;

create table if not exists guildops_v07.opening_balance_batches (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  status text not null default 'draft' check (status in ('draft', 'posted', 'rejected')),
  source text not null check (source in ('sheet', 'manual')),
  created_by uuid not null references guildops_v07.users(id),
  created_at timestamptz not null default now(),
  approved_by uuid references guildops_v07.users(id),
  approved_at timestamptz,
  unique (guild_id, id),
  check (approved_by is null or approved_by <> created_by)
);

create table if not exists guildops_v07.opening_balance_lines (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  batch_id bigint not null,
  character_id uuid not null,
  amount_minor bigint not null,
  unique (batch_id, character_id),
  foreign key (guild_id, batch_id) references guildops_v07.opening_balance_batches(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

alter table guildops_v07.withdrawal_requests enable row level security;
alter table guildops_v07.item_deliveries enable row level security;
alter table guildops_v07.opening_balance_batches enable row level security;
alter table guildops_v07.opening_balance_lines enable row level security;

-- No direct app access: reads and writes go through the functions below.
revoke all on guildops_v07.withdrawal_requests from guildops_app;
revoke all on guildops_v07.item_deliveries from guildops_app;
revoke all on guildops_v07.opening_balance_batches from guildops_app;
revoke all on guildops_v07.opening_balance_lines from guildops_app;

create or replace function guildops_v07.personal_balance(p_guild uuid, p_character uuid)
returns bigint
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select coalesce(sum(rm_ledger_char_bank(le.kind, le.amount_minor)), 0)::bigint
  from ledger_entries le
  where le.guild_id = p_guild and le.character_id = p_character;
$$;

-- Internal helper (no app grant). Callers bind p_actor to the session first.
create or replace function guildops_v07.bank_role(p_guild uuid, p_user uuid)
returns text
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select m.role from memberships m where m.guild_id = p_guild and m.user_id = p_user;
$$;

create or replace function guildops_v07.request_withdrawal(
  p_guild text,
  p_actor uuid,
  p_character uuid,
  p_receive uuid,
  p_amount bigint
) returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_own uuid;
  v_open bigint;
  v_id bigint;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  -- A character is yours when characters.owner_user_id is you (same rule as face_read).
  select c.id into v_own from characters c
  where c.guild_id = v_guild and c.id = p_character and c.owner_user_id = p_actor;
  if v_own is null then
    raise exception 'not_own_character';
  end if;
  if p_receive is distinct from p_character and not exists (
    select 1 from character_links cl
    where cl.guild_id = v_guild
      and ((cl.main_id = p_character and cl.alt_id = p_receive) or (cl.alt_id = p_character and cl.main_id = p_receive))
  ) then
    raise exception 'receive_not_linked';
  end if;
  if p_amount is null or p_amount <= 0 then
    raise exception 'amount_invalid';
  end if;
  select coalesce(sum(w.amount_minor), 0) into v_open
  from withdrawal_requests w
  where w.guild_id = v_guild and w.character_id = p_character and w.status = 'requested';
  if p_amount > personal_balance(v_guild, p_character) - v_open then
    raise exception 'insufficient_balance';
  end if;
  insert into withdrawal_requests (guild_id, character_id, receive_character_id, amount_minor, requested_by)
  values (v_guild, p_character, p_receive, p_amount, p_actor)
  returning id into v_id;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'withdrawal_request', v_id::text, 'requested');
  return v_id;
end;
$$;

create or replace function guildops_v07.cancel_withdrawal(p_guild text, p_actor uuid, p_id bigint)
returns void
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
  update withdrawal_requests
  set status = 'cancelled'
  where id = p_id and guild_id = v_guild and requested_by = p_actor and status = 'requested';
  if not found then
    raise exception 'withdrawal_not_open';
  end if;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'withdrawal_cancel', p_id::text, 'cancelled');
end;
$$;

create or replace function guildops_v07.process_withdrawal(p_guild text, p_actor uuid, p_id bigint)
returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_char uuid;
  v_amount bigint;
  v_status text;
  v_entry bigint;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  v_role := bank_role(v_guild, p_actor);
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  select w.character_id, w.amount_minor, w.status into v_char, v_amount, v_status
  from withdrawal_requests w
  where w.id = p_id and w.guild_id = v_guild
  for update;
  if v_status is distinct from 'requested' then
    raise exception 'withdrawal_not_open';
  end if;
  if v_amount > personal_balance(v_guild, v_char) then
    raise exception 'insufficient_balance';
  end if;
  insert into ledger_entries (guild_id, run_id, character_id, amount_minor, kind, withdrawal_id, created_by)
  values (v_guild, null, v_char, -v_amount, 'withdrawal', p_id, p_actor)
  returning id into v_entry;
  update withdrawal_requests
  set status = 'processed', processed_by = p_actor, processed_at = now(), ledger_entry_id = v_entry
  where id = p_id;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'withdrawal_process', p_id::text, 'processed');
  return v_entry;
end;
$$;

create or replace function guildops_v07.reject_withdrawal(p_guild text, p_actor uuid, p_id bigint, p_reason text)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_reason text := btrim(coalesce(p_reason, ''));
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if bank_role(v_guild, p_actor) is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  if char_length(v_reason) < 1 then
    raise exception 'reason_required';
  end if;
  update withdrawal_requests
  set status = 'rejected', reject_reason = left(v_reason, 200), processed_by = p_actor, processed_at = now()
  where id = p_id and guild_id = v_guild and status = 'requested';
  if not found then
    raise exception 'withdrawal_not_open';
  end if;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'withdrawal_reject', p_id::text, 'rejected');
end;
$$;

create or replace function guildops_v07.confirm_withdrawal(p_guild text, p_actor uuid, p_id bigint)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_processed_by uuid;
  v_status text;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if bank_role(v_guild, p_actor) is distinct from 'approver' then
    raise exception 'not_approver';
  end if;
  select w.processed_by, w.status into v_processed_by, v_status
  from withdrawal_requests w where w.id = p_id and w.guild_id = v_guild;
  if v_status is distinct from 'processed' then
    raise exception 'withdrawal_not_processed';
  end if;
  if v_processed_by = p_actor then
    raise exception 'approver_must_differ';
  end if;
  update withdrawal_requests
  set confirmed_by = p_actor, confirmed_at = now()
  where id = p_id and confirmed_at is null;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'withdrawal_confirm', p_id::text, 'confirmed');
end;
$$;

create or replace function guildops_v07.mark_item_delivered(p_guild text, p_actor uuid, p_auction uuid)
returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_winner uuid;
  v_id bigint;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if bank_role(v_guild, p_actor) is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  select r.character_id into v_winner
  from auctions a
  join auction_results r on r.auction_id = a.id and r.guild_id = a.guild_id
  where a.id = p_auction and a.guild_id = v_guild
    and (a.closed_at is not null or a.status = 'closed')
    and r.rank = 1 and not r.cancelled and r.character_id is not null
  limit 1;
  if v_winner is null then
    raise exception 'task_not_ready';
  end if;
  select d.id into v_id from item_deliveries d
  where d.guild_id = v_guild and d.auction_id = p_auction and d.undone_at is null;
  if v_id is not null then
    return v_id;
  end if;
  insert into item_deliveries (guild_id, auction_id, character_id, delivered_by)
  values (v_guild, p_auction, v_winner, p_actor)
  returning id into v_id;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'item_delivered', v_id::text, 'delivered');
  return v_id;
end;
$$;

create or replace function guildops_v07.undo_item_delivered(p_guild text, p_actor uuid, p_delivery bigint)
returns void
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
  if bank_role(v_guild, p_actor) is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  update item_deliveries
  set undone_at = now(), undone_by = p_actor
  where id = p_delivery and guild_id = v_guild and undone_at is null and confirmed_at is null;
  if not found then
    raise exception 'delivery_not_open';
  end if;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'item_delivery_undo', p_delivery::text, 'undone');
end;
$$;

create or replace function guildops_v07.confirm_item_delivery(p_guild text, p_actor uuid, p_delivery bigint)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_by uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if bank_role(v_guild, p_actor) is distinct from 'approver' then
    raise exception 'not_approver';
  end if;
  select d.delivered_by into v_by from item_deliveries d
  where d.id = p_delivery and d.guild_id = v_guild and d.undone_at is null;
  if v_by is null then
    raise exception 'delivery_not_open';
  end if;
  if v_by = p_actor then
    raise exception 'approver_must_differ';
  end if;
  update item_deliveries set confirmed_by = p_actor, confirmed_at = now()
  where id = p_delivery and confirmed_at is null;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'item_delivery_confirm', p_delivery::text, 'confirmed');
end;
$$;

create or replace function guildops_v07.propose_opening_balances(
  p_guild text,
  p_actor uuid,
  p_source text,
  p_lines jsonb
) returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_id bigint;
  v_line jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if bank_role(v_guild, p_actor) is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  if exists (select 1 from opening_balance_batches b where b.guild_id = v_guild and b.status in ('draft', 'posted')) then
    raise exception 'opening_already_posted';
  end if;
  if jsonb_typeof(p_lines) is distinct from 'array' or jsonb_array_length(p_lines) = 0 then
    raise exception 'opening_lines_required';
  end if;
  insert into opening_balance_batches (guild_id, source, created_by)
  values (v_guild, case when p_source = 'sheet' then 'sheet' else 'manual' end, p_actor)
  returning id into v_id;
  for v_line in select * from jsonb_array_elements(p_lines) loop
    insert into opening_balance_lines (guild_id, batch_id, character_id, amount_minor)
    values (v_guild, v_id, (v_line->>'character_id')::uuid, (v_line->>'amount_minor')::bigint);
  end loop;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'opening_propose', v_id::text, jsonb_array_length(p_lines)::text);
  return v_id;
end;
$$;

create or replace function guildops_v07.decide_opening_balances(
  p_guild text,
  p_actor uuid,
  p_batch bigint,
  p_approve boolean
) returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_by uuid;
  v_status text;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if bank_role(v_guild, p_actor) is distinct from 'approver' then
    raise exception 'not_approver';
  end if;
  select b.created_by, b.status into v_by, v_status
  from opening_balance_batches b where b.id = p_batch and b.guild_id = v_guild
  for update;
  if v_status is distinct from 'draft' then
    raise exception 'opening_not_draft';
  end if;
  if v_by = p_actor then
    raise exception 'approver_must_differ';
  end if;
  if not p_approve then
    update opening_balance_batches set status = 'rejected', approved_by = p_actor, approved_at = now()
    where id = p_batch;
  else
    insert into ledger_entries (guild_id, run_id, character_id, amount_minor, kind, opening_batch_id, created_by)
    select v_guild, null, l.character_id, l.amount_minor, 'opening', p_batch, p_actor
    from opening_balance_lines l where l.batch_id = p_batch;
    update opening_balance_batches set status = 'posted', approved_by = p_actor, approved_at = now()
    where id = p_batch;
  end if;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'opening_decide', p_batch::text, case when p_approve then 'posted' else 'rejected' end);
end;
$$;

-- 개인 은행 read. Members: own balance, entries, requests. Staff: plus members table.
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
            and le.kind in ('credit', 'adjustment', 'withdrawal', 'opening')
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

-- 처리함 (operator) and 사후 확인 (approver).
create or replace function guildops_v07.operator_inbox_read(p_guild text, p_actor uuid)
returns jsonb
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  v_role := bank_role(v_guild, p_actor);
  if v_role not in ('operator', 'approver') or v_role is null then
    raise exception 'not_staff';
  end if;
  return jsonb_build_object(
    'withdrawals_open', coalesce((
      select jsonb_agg(jsonb_build_object(
        'id', w.id,
        'name', (select c.name from characters c where c.id = w.character_id),
        'receive_name', (select c.name from characters c where c.id = w.receive_character_id),
        'amount_minor', w.amount_minor,
        'date', ((w.requested_at at time zone 'Asia/Seoul')::date)::text
      ) order by w.requested_at)
      from withdrawal_requests w where w.guild_id = v_guild and w.status = 'requested'
    ), '[]'::jsonb),
    'withdrawals_unconfirmed', coalesce((
      select jsonb_agg(jsonb_build_object(
        'id', w.id,
        'name', (select c.name from characters c where c.id = w.character_id),
        'amount_minor', w.amount_minor,
        'processed_by_me', w.processed_by = p_actor,
        'date', ((w.processed_at at time zone 'Asia/Seoul')::date)::text
      ) order by w.processed_at)
      from withdrawal_requests w
      where w.guild_id = v_guild and w.status = 'processed' and w.confirmed_at is null
    ), '[]'::jsonb),
    'deliveries_open', coalesce((
      select jsonb_agg(jsonb_build_object(
        'auction_id', a.id::text,
        'item', a.item_name,
        'winner', (select c.name from characters c where c.id = r.character_id)
      ) order by a.closed_at)
      from auctions a
      join auction_results r on r.auction_id = a.id and r.rank = 1 and not r.cancelled and r.character_id is not null
      where a.guild_id = v_guild
        and (a.closed_at is not null or a.status = 'closed')
        and not exists (
          select 1 from item_deliveries d where d.auction_id = a.id and d.undone_at is null
        )
    ), '[]'::jsonb),
    'deliveries_done', coalesce((
      select jsonb_agg(jsonb_build_object(
        'id', d.id,
        'item', a.item_name,
        'winner', (select c.name from characters c where c.id = d.character_id),
        'confirmed', d.confirmed_at is not null,
        'delivered_by_me', d.delivered_by = p_actor
      ) order by d.delivered_at desc)
      from item_deliveries d join auctions a on a.id = d.auction_id
      where d.guild_id = v_guild and d.undone_at is null
    ), '[]'::jsonb),
    'auctions_to_close', coalesce((
      select jsonb_agg(jsonb_build_object('auction_id', a.id::text, 'item', a.item_name) order by a.closes_at)
      from auctions a
      where a.guild_id = v_guild and a.status = 'open' and a.closed_at is null
        and a.closes_at is not null and a.closes_at <= now()
    ), '[]'::jsonb),
    'opening_batches', coalesce((
      select jsonb_agg(jsonb_build_object(
        'id', b.id,
        'source', b.source,
        'lines', (select count(*) from opening_balance_lines l where l.batch_id = b.id),
        'total_minor', (select coalesce(sum(l.amount_minor), 0) from opening_balance_lines l where l.batch_id = b.id),
        'created_by_me', b.created_by = p_actor
      ) order by b.created_at)
      from opening_balance_batches b where b.guild_id = v_guild and b.status = 'draft'
    ), '[]'::jsonb)
  );
end;
$$;

revoke all on function guildops_v07.personal_balance(uuid, uuid) from public;
revoke all on function guildops_v07.bank_role(uuid, uuid) from public;
revoke all on function guildops_v07.request_withdrawal(text, uuid, uuid, uuid, bigint) from public;
revoke all on function guildops_v07.cancel_withdrawal(text, uuid, bigint) from public;
revoke all on function guildops_v07.process_withdrawal(text, uuid, bigint) from public;
revoke all on function guildops_v07.reject_withdrawal(text, uuid, bigint, text) from public;
revoke all on function guildops_v07.confirm_withdrawal(text, uuid, bigint) from public;
revoke all on function guildops_v07.mark_item_delivered(text, uuid, uuid) from public;
revoke all on function guildops_v07.undo_item_delivered(text, uuid, bigint) from public;
revoke all on function guildops_v07.confirm_item_delivery(text, uuid, bigint) from public;
revoke all on function guildops_v07.propose_opening_balances(text, uuid, text, jsonb) from public;
revoke all on function guildops_v07.decide_opening_balances(text, uuid, bigint, boolean) from public;
revoke all on function guildops_v07.bank_personal_read(text, uuid) from public;
revoke all on function guildops_v07.operator_inbox_read(text, uuid) from public;

grant execute on function guildops_v07.request_withdrawal(text, uuid, uuid, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.cancel_withdrawal(text, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.process_withdrawal(text, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.reject_withdrawal(text, uuid, bigint, text) to guildops_app;
grant execute on function guildops_v07.confirm_withdrawal(text, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.mark_item_delivered(text, uuid, uuid) to guildops_app;
grant execute on function guildops_v07.undo_item_delivered(text, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.confirm_item_delivery(text, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.propose_opening_balances(text, uuid, text, jsonb) to guildops_app;
grant execute on function guildops_v07.decide_opening_balances(text, uuid, bigint, boolean) to guildops_app;
grant execute on function guildops_v07.bank_personal_read(text, uuid) to guildops_app;
grant execute on function guildops_v07.operator_inbox_read(text, uuid) to guildops_app;
