-- 058: side-by-side groups and 근거 for members (2026-12-01, D96)
-- for guildops_v07 on project ax-guildops only. Idempotent. Not applied remotely in this change (the supervisor applies
-- it after merge). Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
--
-- Before (051/056): a member got the whole sheet row of each row whose name column held their name. On the hosted
-- preview (2026-12-01, synthetic guild g-syn-web3) a party table keeps four members on one sheet row, one per group
-- (`캐릭터명 | 스펙(공명방)` four times in one header row, power_shapes.hit2_parties): the member's row also showed the
-- other three parties' names, and its 근거 listed other members. The other groups' names were not yet characters, so a
-- "known names" test alone could not see them.
--
-- Now (binding_screen_read, member side only; staff unchanged):
--   1. Side-by-side groups: the lowest row, from three rows above the table to the row before the name column's first
--      known name, where one label that is no known name sits in two or more columns of the tab, is the label row.
--      The groups are the columns that carry the name column's label in that row; each group keeps the value columns
--      whose label repeats at the same offset in every group (번호, gap and 비고 columns belong to no group). A member
--      gets one row per place their name sits in a group, with that group's cells only (within the item's columns),
--      under the group's labels. No total rows. The same row's other groups never leave the database.
--   2. Fail closed: a label row whose name label is a known name or does not repeat (the groups cannot be told apart)
--      keeps the table from members. Without a label row, a table whose other shown columns hold a known name (a
--      seller and a buyer, groups with no label row) is kept from members too. Kept tables count in hidden_screens.
--   3. 근거: a member's block carries `own: true`, and its `cells` are the cells it shows ('C11:D11, A14:J14', at
--      most ten, then '외 N곳'), written from row and column numbers, never from stored text. Staff keep the item's
--      cells. The face shows a member "내 칸" and no other text.
-- Unchanged: provisional tables and a member without a character get no table; single name-column tables give own
-- rows and guild-total rows; names compare after btrim, exactly. The same rules are in product/service/binding_view.py
-- (local path); product/service/test_binding_parity.py compares the two.

-- A1 letters of a column (1 -> A, 27 -> AA).
create or replace function guildops_v07.binding_col_letters(p_col int)
returns text
language plpgsql
immutable
set search_path = guildops_v07, pg_temp
as $$
declare
  v_out text := '';
  v_col int := p_col;
begin
  while v_col > 0 loop
    v_out := chr(65 + (v_col - 1) % 26) || v_out;
    v_col := (v_col - 1) / 26;
  end loop;
  return v_out;
end;
$$;

-- One row's shown cells as A1 text: 'C11' or 'C11:D11'.
create or replace function guildops_v07.binding_cell_range(p_row int, p_c1 int, p_c2 int)
returns text
language sql
immutable
set search_path = guildops_v07, pg_temp
as $$
  select case when p_c1 = p_c2 then guildops_v07.binding_col_letters(p_c1) || p_row
              else guildops_v07.binding_col_letters(p_c1) || p_row || ':' || guildops_v07.binding_col_letters(p_c2) || p_row end;
$$;

-- A member's 근거: at most ten ranges, then ' 외 N곳'.
create or replace function guildops_v07.binding_own_refs(p_refs text[])
returns text
language sql
immutable
set search_path = guildops_v07, pg_temp
as $$
  select coalesce(array_to_string(p_refs[1:10], ', '), '')
         || case when coalesce(array_length(p_refs, 1), 0) > 10 then ' 외 ' || (array_length(p_refs, 1) - 10) || '곳' else '' end;
$$;

-- Sheet results for one guild on one screen (or all screens when p_screen is null). 056 body; the member changes are
-- listed at the top of this file. Returns {binding, blocks, source_only_tabs, unplaced, screens, member_scope}.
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
  -- 058
  v_first int;
  v_label_row int;
  v_labels jsonb;
  v_label text;
  v_starts int[];
  v_gap int;
  v_offsets int[];
  v_shown int[];
  v_shape int[];
  v_count int;
  v_refs text[];
  v_cells text;
  pl record;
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
  v_name := nullif(btrim(v_name), '');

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
      select btrim(c.name) as n from characters c where c.guild_id = v_guild
      union
      select btrim(rc.name) from roster_candidates rc where rc.guild_id = v_guild and rc.status = 'pending'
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
    v_name_col := null;
    v_cells := it.cells;
    if it.item_type = 'tab' then
      -- a whole tab: its used range from the stored cells (056: labels too)
      select coalesce(max(x.row), 0), coalesce(max(x.col), 0) into v_last_r, v_last_c from (
        select r.row, r.col from calc_results r where r.definition_id = v_def and r.guild_id = v_guild and r.tab = it.tab
        union all
        select i.row, i.col from calc_inputs i where i.definition_id = v_def and i.guild_id = v_guild and i.tab = it.tab
        union all
        select l.row, l.col from binding_labels l where l.definition_id = v_def and l.guild_id = v_guild and l.tab = it.tab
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
      -- 051/056: a member gets only their own rows; anything unsure is kept from them and counted.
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
        select 1 from jsonb_array_elements(v_header) e where jsonb_typeof(e) = 'string' and btrim(e #>> '{}') = any (v_known)
      ) then
        v_header := '[]'::jsonb;
        v_header_row := null;
      end if;
      -- The name column: among the item's own columns first (051) ...
      select t.cell_col into v_name_col
      from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, it.c1, it.r2, v_last_c) t
      where btrim(t.txt) = any (v_known) and t.cell_row is distinct from v_header_row
      group by t.cell_col
      order by count(distinct t.cell_row) desc, t.cell_col
      limit 1;
      -- ... else (056) among the other columns of the same rows of the tab (a result column's names sit beside it).
      if v_name_col is null then
        select t.cell_col into v_name_col
        from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, 1, it.r2, 16384) t
        where btrim(t.txt) = any (v_known) and t.cell_row is distinct from v_header_row
        group by t.cell_col
        order by count(distinct t.cell_row) desc, t.cell_col
        limit 1;
      end if;
      if v_name_col is null then
        if not (it.screen = any (v_hidden)) then v_hidden := v_hidden || it.screen; end if;
        continue;
      end if;
      -- 058: side-by-side groups, told apart by a label row above the first named row of the name column: the lowest
      -- row (from three rows above the table) where one label that is no known name sits in two or more columns.
      select min(t.cell_row) into v_first
      from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, v_name_col, it.r2, v_name_col) t
      where btrim(t.txt) = any (v_known) and t.cell_row is distinct from v_header_row;
      v_label_row := null;
      select x.cell_row into v_label_row from (
        select t.cell_row
        from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, greatest(1, it.r1 - 3), 1, v_first - 1, 16384) t
        where btrim(t.txt) <> '' and not (btrim(t.txt) = any (v_known))
        group by t.cell_row, btrim(t.txt)
        having count(distinct t.cell_col) > 1
      ) x order by x.cell_row desc limit 1;

      if v_label_row is not null then
        -- The groups: the columns under the name column's label; each keeps the value columns whose label repeats at
        -- the same offset in every group. A member gets one row per place their name sits, that group's cells only.
        select coalesce(jsonb_object_agg(t.cell_col::text, btrim(t.txt)), '{}'::jsonb) into v_labels
        from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, v_label_row, 1, v_label_row, 16384) t
        where btrim(t.txt) <> '';
        v_label := v_labels ->> v_name_col::text;
        v_starts := array[]::int[];
        if v_label is not null and not (v_label = any (v_known)) then
          select coalesce(array_agg(e.k::int order by e.k::int), array[]::int[]) into v_starts
          from jsonb_each_text(v_labels) e(k, v) where e.v = v_label;
        end if;
        if coalesce(array_length(v_starts, 1), 0) < 2 then
          -- the groups cannot be told apart: staff only (fail closed)
          if not (it.screen = any (v_hidden)) then v_hidden := v_hidden || it.screen; end if;
          continue;
        end if;
        select min(v_starts[i + 1] - v_starts[i]) into v_gap
        from generate_subscripts(v_starts, 1) i where i < array_length(v_starts, 1);
        select array[0] || coalesce(array_agg(j order by j), array[]::int[]) into v_offsets
        from generate_series(1, v_gap - 1) j
        where v_labels ? (v_starts[1] + j)::text
          and not exists (
            select 1 from unnest(v_starts) s
            where (v_labels ->> (s + j)::text) is distinct from (v_labels ->> (v_starts[1] + j)::text)
          );
        v_rows := '[]'::jsonb;
        v_header := '[]'::jsonb;
        v_shape := null;
        v_refs := array[]::text[];
        v_count := 0;
        for pl in
          select t.cell_row as r, t.cell_col as s
          from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, v_starts[1], it.r2, v_starts[array_length(v_starts, 1)]) t
          where t.cell_col = any (v_starts) and btrim(t.txt) = v_name
            and t.cell_row is distinct from v_label_row and t.cell_row is distinct from v_header_row
          order by t.cell_row, t.cell_col
        loop
          v_shown := array(select j from unnest(v_offsets) j where pl.s + j between it.c1 and v_last_c order by j);
          if coalesce(array_length(v_shown, 1), 0) = 0 then continue; end if;
          if v_shape is null then
            v_shape := v_shown;
            v_header := (select jsonb_agg(v_labels ->> (v_starts[1] + j)::text order by j) from unnest(v_shape) j);
          elsif v_shape <> v_shown then
            continue;
          end if;
          v_count := v_count + 1;
          if v_count > 60 then continue; end if;
          v_row := '[]'::jsonb;
          foreach c in array v_shape loop
            v_row := v_row || jsonb_build_array(guildops_v07.binding_cell_value(v_def, v_guild, it.tab, pl.r, pl.s + c));
          end loop;
          v_rows := v_rows || jsonb_build_array(v_row);
          v_refs := v_refs || guildops_v07.binding_cell_range(pl.r, pl.s + v_shape[1], pl.s + v_shape[array_length(v_shape, 1)]);
        end loop;
        if v_count = 0 then
          if not (it.screen = any (v_hidden)) then v_hidden := v_hidden || it.screen; end if;
          continue;
        end if;
        v_trunc := v_count > 60;
        v_cells := guildops_v07.binding_own_refs(v_refs);
      else
        -- 058: without a label row, another shown column holding a known name (a seller and a buyer, or groups with no
        -- label row) keeps the table from members.
        if exists (
          select 1
          from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, least(it.c1, v_name_col), it.r2, greatest(v_last_c, v_name_col)) t
          where t.cell_col between it.c1 and v_last_c and t.cell_col <> v_name_col
            and t.cell_row is distinct from v_header_row and btrim(t.txt) = any (v_known)
        ) then
          if not (it.screen = any (v_hidden)) then v_hidden := v_hidden || it.screen; end if;
          continue;
        end if;
        select coalesce(array_agg(distinct t.cell_row order by t.cell_row), array[]::int[]) into v_pick
        from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, v_name_col, it.r2, v_name_col) t
        where btrim(t.txt) = v_name and t.cell_row is distinct from v_header_row;
        if coalesce(array_length(v_pick, 1), 0) = 0 then
          if not (it.screen = any (v_hidden)) then v_hidden := v_hidden || it.screen; end if;
          continue;
        end if;
        -- Guild-total rows: a total label in the item's columns or the name column, and no known name there.
        select coalesce(array_agg(distinct x.row order by x.row), array[]::int[]) into v_pick from (
          select unnest(v_pick) as row
          union
          select t.cell_row
          from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, it.r1, least(it.c1, v_name_col), it.r2, greatest(v_last_c, v_name_col)) t
          where (t.cell_col between it.c1 and v_last_c or t.cell_col = v_name_col)
            and guildops_v07.binding_total_label(t.txt) and t.cell_row is distinct from v_header_row
            and not exists (
              select 1
              from guildops_v07.binding_text_cells(v_def, v_guild, it.tab, t.cell_row, least(it.c1, v_name_col), t.cell_row, greatest(v_last_c, v_name_col)) k
              where (k.cell_col between it.c1 and v_last_c or k.cell_col = v_name_col) and btrim(k.txt) = any (v_known)
            )
        ) x;
        v_rows := '[]'::jsonb;
        v_refs := array[]::text[];
        foreach r in array v_pick[1:60] loop
          v_row := '[]'::jsonb;
          for c in it.c1 .. v_last_c loop
            v_row := v_row || jsonb_build_array(guildops_v07.binding_cell_value(v_def, v_guild, it.tab, r, c));
          end loop;
          v_rows := v_rows || jsonb_build_array(v_row);
          v_refs := v_refs || guildops_v07.binding_cell_range(r, it.c1, v_last_c);
        end loop;
        v_trunc := (it.c2 - it.c1 + 1) > 16 or array_length(v_pick, 1) > 60;
        v_cells := guildops_v07.binding_own_refs(v_refs);
      end if;
    end if;

    v_blocks := v_blocks || jsonb_build_array(jsonb_build_object(
      'id', it.item_id,
      'screen', it.screen,
      'decision', it.decision,
      'slot', it.slot,
      'feature', it.feature,
      'part', it.part,
      'tab', it.tab,
      'cells', v_cells,   -- 058: a member's 근거 is the cells they are shown, from geometry only
      'header', v_header,
      'rows', v_rows,
      'truncated', v_trunc
    ) || case when v_staff then '{}'::jsonb else jsonb_build_object('own', true) end);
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

revoke all on function guildops_v07.binding_col_letters(int) from public, anon, authenticated;
revoke all on function guildops_v07.binding_cell_range(int, int, int) from public, anon, authenticated;
revoke all on function guildops_v07.binding_own_refs(text[]) from public, anon, authenticated;
revoke all on function guildops_v07.binding_screen_read(text, uuid, text) from public, anon, authenticated;
grant execute on function guildops_v07.binding_screen_read(text, uuid, text) to guildops_app;
