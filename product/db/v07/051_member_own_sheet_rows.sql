-- 051: a member sees only their own character's rows of the confirmed sheet tables (2026-12-01, D96).
-- for guildops_v07 on project ax-guildops only. Idempotent. Not applied remotely in this change (the supervisor applies
-- it after merge). Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
--
-- Before (028): a member opening 은행관리 or 원본 after a confirmed upload received whole sheet tables (keep items and
-- result parts): every member's name and numbers, provisional ("잠정 계산") settlement lists included. Only the
-- personal bank had a row filter.
--
-- Rule (D96, min 2026-12-01 "처리하자"). Operators and approvers keep every row. For a member, per table:
--   - provisional table -> staff only: the tab name, or a text cell of the table or of the three rows above it (same
--     columns), contains 잠정, 가계산 or 임시 계산.
--   - the table's name column is the column (of the drawn columns) with the most rows whose text equals a known name
--     of the guild (its characters and its pending sheet candidates, 048). Ties: the leftmost. None -> staff only.
--   - the member gets the header row (when the staff view has one and it holds no known name), the rows whose name
--     column equals their character's name exactly (no trimming, nothing similar), and the guild-total rows (a row with no
--     known name and a cell that is exactly 합계, 총합, 총계, 총액, 합, 계, total or sum). The whole range is searched,
--     not only the first 60 rows the staff view draws. No own row -> the table is not sent.
--   - a member with no character of their own gets no sheet table at all.
-- A table kept from a member is counted by screen (member_scope.hidden_screens), never sent. The same rules are in
-- product/service/binding_view.py (local path); product/service/test_binding_parity.py compares the two.
-- Approved results a member sees elsewhere (their share, their bank, auctions) are not read here and do not change.

create or replace function guildops_v07.binding_provisional_text(p_text text)
returns boolean
language sql
immutable
set search_path = guildops_v07, pg_temp
as $$
  select coalesce(p_text, '') ~ '(잠정|가계산|임시 ?계산)';
$$;

create or replace function guildops_v07.binding_total_label(p_text text)
returns boolean
language sql
immutable
set search_path = guildops_v07, pg_temp
as $$
  select btrim(coalesce(p_text, '')) ~* '^(합계|총합|총계|총액|합|계|total|sum)$';
$$;

-- The text cells of one tab's rectangle: the result's text when there is a result, else the input's text.
create or replace function guildops_v07.binding_text_cells(p_def uuid, p_guild uuid, p_tab text, p_r1 int, p_c1 int, p_r2 int, p_c2 int)
returns table (cell_row int, cell_col int, txt text)
language sql
stable
set search_path = guildops_v07, pg_temp
as $$
  select r.row, r.col, coalesce(r.txt, '')
  from calc_results r
  where r.definition_id = p_def and r.guild_id = p_guild and r.tab = p_tab and r.kind = 'text'
    and r.row between p_r1 and p_r2 and r.col between p_c1 and p_c2
  union all
  select i.row, i.col, coalesce(i.txt, '')
  from calc_inputs i
  where i.definition_id = p_def and i.guild_id = p_guild and i.tab = p_tab and i.kind = 'text'
    and i.row between p_r1 and p_r2 and i.col between p_c1 and p_c2
    and not exists (
      select 1 from calc_results r2
      where r2.definition_id = p_def and r2.guild_id = p_guild and r2.tab = p_tab and r2.row = i.row and r2.col = i.col
    );
$$;

-- Sheet results for one guild on one screen (or all screens when p_screen is null).
-- Actor first, then membership. Members: result parts and keep items only, staff-only slots never, and in each table
-- only their own rows (051, above). Source-only tabs (any cell outside match/spill_of/display_only) give no table.
-- Returns {binding, blocks, source_only_tabs, unplaced, screens, member_scope}; member_scope is null for staff and
-- {character: bool, hidden_screens: [screen]} for a member.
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
  v_known text[];
  v_blocks jsonb := '[]'::jsonb;
  v_screens text[] := array[]::text[];
  v_hidden text[] := array[]::text[];
  it record;
  v_rows jsonb;
  v_row jsonb;
  v_rownums int[];
  r int;
  c int;
  v_last_r int;
  v_last_c int;
  v_header jsonb;
  v_header_row int;
  v_trunc boolean;
  v_name_col int;
  v_pick int[];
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
  v_name := nullif(v_name, '');

  select * into v_binding from service_bindings b where b.guild_id = v_guild order by b.confirmed_at desc, b.id desc limit 1;
  if v_binding.id is null then
    return jsonb_build_object('binding', null, 'blocks', '[]'::jsonb, 'source_only_tabs', '[]'::jsonb, 'unplaced', 0,
      'screens', '[]'::jsonb,
      'member_scope', case when v_staff then null
                           else jsonb_build_object('character', v_name is not null, 'hidden_screens', '[]'::jsonb) end);
  end if;
  select d.id into v_def from calc_definitions d
   where d.guild_id = v_guild and d.definition_hash = v_binding.definition_hash;

  select coalesce(array_agg(distinct r.tab order by r.tab), array[]::text[]) into v_source
  from calc_results r
  where r.definition_id = v_def and r.guild_id = v_guild
    and r.status not in ('match', 'spill_of', 'display_only');

  if not v_staff then
    select coalesce(array_agg(distinct n), array[]::text[]) into v_known from (
      select c.name as n from characters c where c.guild_id = v_guild
      union
      select rc.name from roster_candidates rc where rc.guild_id = v_guild and rc.status = 'pending'
    ) k where n <> '';
  end if;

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
    v_header_row := null;
    v_rows := '[]'::jsonb;
    v_rownums := array[]::int[];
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
        v_rownums := v_rownums || r;
      end if;
    end loop;

    if jsonb_array_length(v_rows) = 0 then continue; end if;
    -- The first row is a header only when it is all text (empty cells aside) and a row follows it.
    if jsonb_array_length(v_rows) > 1 and (
      select bool_and((jsonb_typeof(e) = 'string' and e::text not in ('"TRUE"', '"FALSE"')))
      from jsonb_array_elements(v_rows -> 0) e
    ) then
      v_header := v_rows -> 0;
      v_header_row := v_rownums[1];
      v_rows := (select coalesce(jsonb_agg(t.e order by t.ord), '[]'::jsonb)
                 from jsonb_array_elements(v_rows) with ordinality as t(e, ord) where t.ord > 1);
    end if;

    if not v_staff then
      -- 051: a member gets only their own rows; anything unsure is kept from them and counted.
      if v_name is null
         or guildops_v07.binding_provisional_text(it.tab)
         or exists (
           select 1 from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, greatest(1, it.r1 - 3), it.c1, it.r2, it.c2) t
           where guildops_v07.binding_provisional_text(t.txt)
         ) then
        if not (it.screen = any (v_hidden)) then v_hidden := v_hidden || it.screen; end if;
        continue;
      end if;
      -- A header that holds a known name is a row of names, not labels.
      if v_header_row is not null and exists (
        select 1 from jsonb_array_elements(v_header) e where jsonb_typeof(e) = 'string' and (e #>> '{}') = any (v_known)
      ) then
        v_header := '[]'::jsonb;
        v_header_row := null;
      end if;
      select t.cell_col into v_name_col
      from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, it.c1, it.r2, v_last_c) t
      where t.txt = any (v_known) and t.cell_row is distinct from v_header_row
      group by t.cell_col
      order by count(distinct t.cell_row) desc, t.cell_col
      limit 1;
      if v_name_col is null then
        if not (it.screen = any (v_hidden)) then v_hidden := v_hidden || it.screen; end if;
        continue;
      end if;
      select coalesce(array_agg(distinct t.cell_row order by t.cell_row), array[]::int[]) into v_pick
      from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, v_name_col, it.r2, v_name_col) t
      where t.txt = v_name and t.cell_row is distinct from v_header_row;
      if coalesce(array_length(v_pick, 1), 0) = 0 then
        if not (it.screen = any (v_hidden)) then v_hidden := v_hidden || it.screen; end if;
        continue;
      end if;
      select coalesce(array_agg(distinct x.row order by x.row), array[]::int[]) into v_pick from (
        select unnest(v_pick) as row
        union
        select t.cell_row
        from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, it.c1, it.r2, v_last_c) t
        where guildops_v07.binding_total_label(t.txt) and t.cell_row is distinct from v_header_row
          and not exists (
            select 1 from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, t.cell_row, it.c1, t.cell_row, v_last_c) k
            where k.txt = any (v_known)
          )
      ) x;
      v_rows := '[]'::jsonb;
      foreach r in array v_pick[1:60] loop
        v_row := '[]'::jsonb;
        for c in it.c1 .. v_last_c loop
          v_row := v_row || jsonb_build_array(guildops_v07.binding_cell_value(v_def, v_guild, it.tab, r, c));
        end loop;
        v_rows := v_rows || jsonb_build_array(v_row);
      end loop;
      v_trunc := (it.c2 - it.c1 + 1) > 16 or array_length(v_pick, 1) > 60;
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
    'screens', to_jsonb(v_screens),
    'member_scope', case when v_staff then null
                         else jsonb_build_object('character', v_name is not null, 'hidden_screens', to_jsonb(v_hidden)) end
  );
end;
$$;

revoke all on function guildops_v07.binding_provisional_text(text) from public, anon, authenticated;
revoke all on function guildops_v07.binding_total_label(text) from public, anon, authenticated;
revoke all on function guildops_v07.binding_text_cells(uuid, uuid, text, int, int, int, int) from public, anon, authenticated;
revoke all on function guildops_v07.binding_screen_read(text, uuid, text) from public, anon, authenticated;
grant execute on function guildops_v07.binding_screen_read(text, uuid, text) to guildops_app;
