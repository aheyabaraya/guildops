-- 028: Postgres path for B3 (sheet results on the fixed screens) and B5 (CSV rows).
-- for guildops_v07 on project ax-guildops only. Idempotent. Not applied remotely (min confirms first).
-- Forbidden target: aheyabaraya_prod. Do not alter earlier files.
--
-- A loader (product/service/binding_load.py, local only) writes the confirmed binding and the calc
-- cells of a guild into these tables. The face reads through binding_screen_read / export_rows, which
-- check the actor and the membership role first and then filter (members: results and own rows only).
-- The screen rules are the same as product/service/binding_view.py and screen-map.json.

create table if not exists guildops_v07.service_bindings (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  binding_hash text not null check (binding_hash ~ '^[0-9a-f]{64}$'),
  definition_hash text not null check (definition_hash ~ '^[0-9a-f]{64}$'),
  item_count integer not null check (item_count >= 0),
  unplaced integer not null default 0 check (unplaced >= 0),
  confirmed_by text not null,
  confirmed_at timestamptz not null default now(),
  unique (guild_id, id),
  unique (guild_id, binding_hash)
);

create table if not exists guildops_v07.service_binding_items (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  binding_id uuid not null,
  item_id text not null,
  item_type text not null check (item_type in ('tab', 'input_range', 'family', 'reference_table')),
  tab text not null,
  cells text not null,
  r1 integer,
  c1 integer,
  r2 integer,
  c2 integer,
  decision text not null check (decision in ('keep', 'combine')),
  slot text,
  feature text,
  part text,
  screen text not null,
  unique (guild_id, binding_id, item_id),
  foreign key (guild_id, binding_id) references guildops_v07.service_bindings (guild_id, id) on delete cascade
);

create index if not exists service_binding_items_screen_idx on guildops_v07.service_binding_items (guild_id, binding_id, screen);

alter table guildops_v07.service_bindings enable row level security;
alter table guildops_v07.service_binding_items enable row level security;

revoke all on table guildops_v07.service_bindings, guildops_v07.service_binding_items from public, anon, authenticated;

-- The loader writes as the database owner; the app role reads only through the functions below.
drop policy if exists no_direct_rows on guildops_v07.service_bindings;
create policy no_direct_rows on guildops_v07.service_bindings for all to guildops_app using (false) with check (false);
drop policy if exists no_direct_rows on guildops_v07.service_binding_items;
create policy no_direct_rows on guildops_v07.service_binding_items for all to guildops_app using (false) with check (false);

-- Cell value for one (tab, row, col): the result if there is one, else the input, else FALSE for a
-- checkbox column with no stored cell (the store drops FALSE checkboxes), else blank.
create or replace function guildops_v07.binding_cell_value(p_def uuid, p_guild uuid, p_tab text, p_row int, p_col int)
returns jsonb
language sql
stable
set search_path = guildops_v07, pg_temp
as $$
  select coalesce(
    (select case
        when r.kind = 'number' and r.num is not null then to_jsonb(case when r.num = trunc(r.num) then trunc(r.num)::bigint else round(r.num::numeric, 4) end)
        when r.kind = 'text' then to_jsonb(coalesce(r.txt, ''))
        when r.kind = 'bool' then to_jsonb(case when coalesce(r.num, 0) <> 0 then 'TRUE' else 'FALSE' end)
        when r.kind = 'error' then to_jsonb('오류'::text)
        else to_jsonb(''::text) end
     from calc_results r
     where r.definition_id = p_def and r.guild_id = p_guild and r.tab = p_tab and r.row = p_row and r.col = p_col),
    (select case
        when i.kind = 'number' and i.num is not null then to_jsonb(case when i.num = trunc(i.num) then trunc(i.num)::bigint else round(i.num::numeric, 4) end)
        when i.kind = 'text' then to_jsonb(coalesce(i.txt, ''))
        when i.kind = 'bool' then to_jsonb(case when coalesce(i.num, 0) <> 0 then 'TRUE' else 'FALSE' end)
        when i.kind = 'error' then to_jsonb('오류'::text)
        else to_jsonb(''::text) end
     from calc_inputs i
     where i.definition_id = p_def and i.guild_id = p_guild and i.tab = p_tab and i.row = p_row and i.col = p_col),
    case when exists (
      select 1 from calc_inputs i2 where i2.definition_id = p_def and i2.guild_id = p_guild
        and i2.tab = p_tab and i2.col = p_col and i2.kind = 'bool'
    ) then to_jsonb('FALSE'::text) else to_jsonb(''::text) end
  );
$$;

-- Sheet results for one guild on one screen (or all screens when p_screen is null).
-- Actor first, then membership. Members: result parts and keep items only; staff-only slots never.
-- Source-only tabs (any cell outside match/spill_of/display_only) give no table. Personal bank rows
-- reach a member only when a cell equals the member's character name exactly.
create or replace function guildops_v07.binding_screen_read(p_guild text, p_actor uuid, p_screen text default null)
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
  v_name text;
  v_binding service_bindings%rowtype;
  v_def uuid;
  v_staff boolean;
  v_source text[];
  v_blocks jsonb := '[]'::jsonb;
  v_screens text[] := array[]::text[];
  it record;
  v_rows jsonb;
  v_row jsonb;
  r int;
  c int;
  v_last_r int;
  v_last_c int;
  v_header jsonb;
  v_body jsonb;
  v_trunc boolean;
  v_text_hit boolean;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null then
    return null;
  end if;
  v_staff := v_role in ('operator', 'approver');
  -- A character is yours when characters.owner_user_id is you (the same rule as face_read).
  select c.id, c.name into v_char, v_name from characters c
   where c.guild_id = v_guild and c.owner_user_id = p_actor order by c.id limit 1;

  select * into v_binding from service_bindings b where b.guild_id = v_guild order by b.confirmed_at desc, b.id desc limit 1;
  if v_binding.id is null then
    return jsonb_build_object('binding', null, 'blocks', '[]'::jsonb, 'source_only_tabs', '[]'::jsonb, 'unplaced', 0, 'screens', '[]'::jsonb);
  end if;
  select d.id into v_def from calc_definitions d
   where d.guild_id = v_guild and d.definition_hash = v_binding.definition_hash;

  select coalesce(array_agg(distinct r.tab order by r.tab), array[]::text[]) into v_source
  from calc_results r
  where r.definition_id = v_def and r.guild_id = v_guild
    and r.status not in ('match', 'spill_of', 'display_only');

  for it in
    select * from service_binding_items s
    where s.guild_id = v_guild and s.binding_id = v_binding.id
      and (p_screen is null or s.screen = p_screen)
    order by s.id
  loop
    if it.decision = 'keep' and it.slot in ('staff.raid') and not v_staff then continue; end if;
    if it.decision = 'combine' then
      if it.part = 'reference' then continue; end if;
      if not v_staff and it.part <> 'result' then continue; end if;
    end if;
    if it.tab = any (v_source) then continue; end if;

    v_header := '[]'::jsonb;
    v_rows := '[]'::jsonb;
    v_trunc := false;
    if it.item_type = 'tab' then
      -- a whole tab: its used range from the stored cells
      select coalesce(max(x.row), 0), coalesce(max(x.col), 0) into v_last_r, v_last_c from (
        select r.row, r.col from calc_results r where r.definition_id = v_def and r.guild_id = v_guild and r.tab = it.tab
        union all
        select i.row, i.col from calc_inputs i where i.definition_id = v_def and i.guild_id = v_guild and i.tab = it.tab
      ) x;
      it.r1 := 1; it.c1 := 1; it.r2 := v_last_r; it.c2 := v_last_c;
    end if;
    if it.r1 is null or it.c1 is null or it.r2 is null or it.c2 is null then continue; end if;
    v_last_r := least(it.r2, it.r1 + 59);
    v_last_c := least(it.c2, it.c1 + 15);
    v_trunc := (it.r2 - it.r1 + 1) > 60 or (it.c2 - it.c1 + 1) > 16;
    for r in it.r1 .. v_last_r loop
      v_row := '[]'::jsonb;
      for c in it.c1 .. v_last_c loop
        v_row := v_row || jsonb_build_array(guildops_v07.binding_cell_value(v_def, v_guild, it.tab, r, c));
      end loop;
      if exists (select 1 from jsonb_array_elements(v_row) e where e::text <> '""') then
        v_rows := v_rows || jsonb_build_array(v_row);
      end if;
    end loop;

    if it.feature = 'personal_bank' or it.slot = 'bank.personal' then
      if not v_staff then
        select coalesce(jsonb_agg(row_j), '[]'::jsonb) into v_rows
        from jsonb_array_elements(v_rows) row_j
        where v_name is not null and exists (
          select 1 from jsonb_array_elements(row_j) cell where cell = to_jsonb(v_name)
        );
      end if;
    end if;

    if jsonb_array_length(v_rows) = 0 then continue; end if;
    -- The first row is a header only when it is all text (empty cells aside) and a row follows it.
    if jsonb_array_length(v_rows) > 1 and (
      select bool_and((jsonb_typeof(e) = 'string' and e::text not in ('"TRUE"', '"FALSE"')))
      from jsonb_array_elements(v_rows -> 0) e
    ) then
      v_header := v_rows -> 0;
      v_rows := (select coalesce(jsonb_agg(t.e order by t.ord), '[]'::jsonb)
                 from jsonb_array_elements(v_rows) with ordinality as t(e, ord) where t.ord > 1);
    end if;

    v_blocks := v_blocks || jsonb_build_array(jsonb_build_object(
      'id', it.item_id,
      'screen', it.screen,
      'decision', it.decision,
      'slot', it.slot,
      'feature', it.feature,
      'part', it.part,
      'tab', it.tab,
      'cells', it.cells,
      'header', v_header,
      'rows', v_rows,
      'truncated', v_trunc
    ));
    if not (it.screen = any (v_screens)) then v_screens := v_screens || it.screen; end if;
  end loop;

  return jsonb_build_object(
    'binding', jsonb_build_object('hash', v_binding.definition_hash, 'items', v_binding.item_count),
    'blocks', v_blocks,
    'source_only_tabs', to_jsonb(v_source),
    'unplaced', v_binding.unplaced,
    'screens', to_jsonb(v_screens)
  );
end;
$$;

-- B5 export rows (CSV): participation, splits, ledger, balances. Members get their own character only;
-- splits reach a member only when posted. Period: 1d, 7d, 30d or all (participation by happened_at).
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
        'status', case when r.status = 'posted' then '반영됨' else '계산됨' end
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
      'character', c.name,
      'amount', le.amount_minor,
      'confirmed', ''
    ) order by le.created_at, le.id), '[]'::jsonb) into v_out
    from ledger_entries le
    join characters c on c.guild_id = le.guild_id and c.id = le.character_id
    where le.guild_id = v_guild and le.kind in ('credit', 'adjustment', 'withdrawal', 'opening')
      and (v_staff or le.character_id = v_char);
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

revoke all on function guildops_v07.binding_cell_value(uuid, uuid, text, int, int) from public, anon, authenticated;
revoke all on function guildops_v07.binding_screen_read(text, uuid, text) from public, anon, authenticated;
revoke all on function guildops_v07.export_rows(text, uuid, text, text) from public, anon, authenticated;
grant execute on function guildops_v07.binding_cell_value(uuid, uuid, text, int, int) to guildops_app;
grant execute on function guildops_v07.binding_screen_read(text, uuid, text) to guildops_app;
grant execute on function guildops_v07.export_rows(text, uuid, text, text) to guildops_app;
