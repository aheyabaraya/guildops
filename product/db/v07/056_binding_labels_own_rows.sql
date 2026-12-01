-- 056: the confirmed sheet keeps the text of the rows it shows, so a member finds their own row (2026-12-01, D96)
-- for guildops_v07 on project ax-guildops only. Idempotent. Not applied remotely in this change (the supervisor applies
-- it after merge). Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
--
-- Before (048/051/053): the binding store kept calc_results and calc_inputs as the run stored them, and those hold the
-- cells the formulas need: numbers. A name, a header, a "합계" or a "잠정" note is no formula input and was never
-- stored. On the hosted preview (2026-12-01) a member who owns a character got no own row on 원본 보기: 051 found no
-- name column in any table and kept every table from them. Staff tables had no names either, and 051's provisional
-- check could not see a "잠정" note.
--
-- Now:
--   1. binding_labels: the text cells of the rows each kept or combined item shows (any column of the tab, so a result
--      column finds its row's name beside it) and of the three rows above it, as the run read them
--      (ax-agent/pipeline/sheet_labels.py -> payload `labels` [[tab, row, col, text]], text 1..200 chars). Replaced
--      with the calc rows of the same definition on every store, so another upload's names never stay behind.
--   2. ingest_job_store_binding: 053 body, plus the labels (a malformed label row is skipped and counted, never stored).
--   3. binding_cell_value / binding_text_cells: a stored result wins, then an input, then the label (as before for
--      results and inputs). Staff tables now show the names; the staff rules are unchanged.
--   4. binding_screen_read: 051 body, with these member changes only:
--      - names compare after trimming (btrim) on both sides, exactly; nothing similar matches.
--      - the name column is looked for in the item's own columns first (051); when none of them holds a known name
--        (a result column such as 분배 C2:C5), in the other columns of the same rows of the tab. Ties: the leftmost.
--      - a guild-total row may carry its 합계 label in that name column.
--      Unchanged: provisional tables and a member without a character get no table; operators and approvers see
--      every row; another member's row is never sent.
-- The same rules are in product/service/binding_view.py (local path); product/service/test_binding_parity.py compares
-- the two.

-- 1. The text of the shown rows.
create table if not exists guildops_v07.binding_labels (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  definition_id uuid not null,
  tab text not null check (char_length(tab) between 1 and 100),
  row integer not null check (row >= 1),
  col integer not null check (col >= 1),
  txt text not null check (char_length(txt) between 1 and 200),
  unique (definition_id, tab, row, col),
  foreign key (guild_id, definition_id) references guildops_v07.calc_definitions (guild_id, id) on delete cascade
);
create index if not exists binding_labels_def_tab_row_idx on guildops_v07.binding_labels (definition_id, tab, row);

alter table guildops_v07.binding_labels enable row level security;
revoke all on table guildops_v07.binding_labels from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_app') then
    revoke all on table guildops_v07.binding_labels from guildops_app;
  end if;
end
$$;
drop policy if exists no_direct_rows on guildops_v07.binding_labels;
create policy no_direct_rows on guildops_v07.binding_labels for all using (false) with check (false);

-- 2. 053 body, plus the labels.
create or replace function guildops_v07.ingest_job_store_binding(p_job uuid, p_payload jsonb)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_job record;
  v_actor uuid;
  v_hash text;
  v_def_hash text;
  v_def uuid;
  v_bind uuid;
  v_results int;
  v_inputs int;
  v_items int;
  v_labels int := 0;
  v_label_rows int := 0;
  v_unplaced int;
  v_name text;
  v_row jsonb;
  v_cand int := 0;
  v_member int := 0;
  v_pending int := 0;
  v_badname int := 0;
  v_excluded int := 0;
  v_out jsonb;
begin
  select j.guild_id, j.status, j.actor, j.confirmed_hash into v_job from ingest_jobs j where j.id = p_job;
  if not found then
    raise exception 'unknown_job';
  end if;
  if v_job.status <> 'confirmed' then
    raise exception 'job_not_confirmed';
  end if;
  if v_job.actor !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
    raise exception 'actor_not_staff';
  end if;
  v_actor := v_job.actor::uuid;
  if not exists (
    select 1 from memberships m
    where m.guild_id = v_job.guild_id and m.user_id = v_actor and m.role in ('operator', 'approver')
  ) then
    raise exception 'actor_not_staff';
  end if;
  if p_payload is null or jsonb_typeof(p_payload) <> 'object'
     or jsonb_typeof(p_payload -> 'results') <> 'array' or jsonb_typeof(p_payload -> 'inputs') <> 'array'
     or jsonb_typeof(p_payload -> 'items') <> 'array'
     or jsonb_array_length(p_payload -> 'results') + jsonb_array_length(p_payload -> 'inputs') > 200000
     or jsonb_array_length(p_payload -> 'items') > 5000
     or coalesce(jsonb_typeof(p_payload -> 'labels'), 'array') <> 'array'
     or jsonb_array_length(coalesce(p_payload -> 'labels', '[]'::jsonb)) > 100000 then
    raise exception 'bad_payload';
  end if;
  v_hash := coalesce(p_payload ->> 'binding_hash', '');
  v_def_hash := coalesce(p_payload ->> 'definition_hash', '');
  if v_hash !~ '^[0-9a-f]{64}$' or v_def_hash !~ '^[0-9a-f]{64}$' then
    raise exception 'bad_payload';
  end if;
  if v_hash is distinct from v_job.confirmed_hash then
    raise exception 'hash_mismatch';
  end if;
  v_unplaced := coalesce((p_payload ->> 'unplaced')::int, 0);
  if v_unplaced < 0 or coalesce((p_payload ->> 'item_count')::int, 0) < 0 then
    raise exception 'bad_payload';
  end if;

  -- The same binding again replaces its rows (the items go with the binding row).
  delete from service_bindings where guild_id = v_job.guild_id and binding_hash = v_hash;
  insert into calc_definitions (guild_id, definition_hash, definition_json, confirmed_by, confirmed_at)
  values (v_job.guild_id, v_def_hash, '{}', v_job.actor, now())
  on conflict (guild_id, definition_hash) do update set confirmed_by = excluded.confirmed_by, confirmed_at = excluded.confirmed_at
  returning id into v_def;
  delete from calc_results where guild_id = v_job.guild_id and definition_id = v_def;
  delete from calc_inputs where guild_id = v_job.guild_id and definition_id = v_def;
  delete from binding_labels where guild_id = v_job.guild_id and definition_id = v_def; -- 056: never an older upload's names

  insert into calc_results (guild_id, definition_id, tab, row, col, kind, num, txt, status)
  select v_job.guild_id, v_def, e ->> 0, (e ->> 1)::int, (e ->> 2)::int, e ->> 3, (e ->> 4)::double precision, e ->> 5,
         coalesce(e ->> 6, '')
  from jsonb_array_elements(p_payload -> 'results') e;
  get diagnostics v_results = row_count;
  insert into calc_inputs (guild_id, definition_id, tab, row, col, kind, num, txt)
  select v_job.guild_id, v_def, e ->> 0, (e ->> 1)::int, (e ->> 2)::int, e ->> 3, (e ->> 4)::double precision, e ->> 5
  from jsonb_array_elements(p_payload -> 'inputs') e;
  get diagnostics v_inputs = row_count;

  -- 056: the text of the shown rows. A malformed row is skipped and counted (skipped_label), never stored.
  v_label_rows := jsonb_array_length(coalesce(p_payload -> 'labels', '[]'::jsonb));
  insert into binding_labels (guild_id, definition_id, tab, row, col, txt)
  select v_job.guild_id, v_def, e ->> 0, (e ->> 1)::int, (e ->> 2)::int, e ->> 3
  from jsonb_array_elements(coalesce(p_payload -> 'labels', '[]'::jsonb)) e
  where jsonb_typeof(e) = 'array' and jsonb_array_length(e) = 4
    and jsonb_typeof(e -> 0) = 'string' and char_length(e ->> 0) between 1 and 100
    and jsonb_typeof(e -> 1) = 'number' and (e ->> 1) ~ '^[1-9][0-9]{0,6}$'
    and jsonb_typeof(e -> 2) = 'number' and (e ->> 2) ~ '^[1-9][0-9]{0,4}$'
    and jsonb_typeof(e -> 3) = 'string' and char_length(e ->> 3) between 1 and 200
  on conflict (definition_id, tab, row, col) do nothing;
  get diagnostics v_labels = row_count;

  insert into service_bindings (guild_id, binding_hash, definition_hash, item_count, unplaced, confirmed_by)
  values (v_job.guild_id, v_hash, v_def_hash, coalesce((p_payload ->> 'item_count')::int, 0), v_unplaced, v_job.actor)
  returning id into v_bind;
  if exists (
    select 1 from jsonb_array_elements(p_payload -> 'items') e
    where coalesce(e ->> 'screen', '') !~ '^[a-z][a-z/_]{0,39}$' or coalesce(e ->> 'id', '') = ''
       or coalesce(e ->> 'decision', '') not in ('keep', 'combine')
  ) then
    raise exception 'bad_payload';
  end if;
  insert into service_binding_items (
    guild_id, binding_id, item_id, item_type, tab, cells, r1, c1, r2, c2, decision, slot, feature, part, screen
  )
  select v_job.guild_id, v_bind, e ->> 'id',
         case when e ->> 'type' in ('tab', 'input_range', 'family', 'reference_table') then e ->> 'type' else 'input_range' end,
         coalesce(e ->> 'tab', ''), coalesce(e ->> 'cells', ''),
         (e ->> 'r1')::int, (e ->> 'c1')::int, (e ->> 'r2')::int, (e ->> 'c2')::int,
         e ->> 'decision', e ->> 'slot', e ->> 'feature', e ->> 'part', e ->> 'screen'
  from jsonb_array_elements(p_payload -> 'items') e;
  get diagnostics v_items = row_count;

  -- Sheet names -> candidates only (D93). An exact name already in the guild, already pending, or excluded by the
  -- operator before (D97, 053) is skipped.
  if jsonb_typeof(p_payload -> 'roster') = 'object' and jsonb_typeof(p_payload -> 'roster' -> 'names') = 'array' then
    if jsonb_array_length(p_payload -> 'roster' -> 'names') > 500 then
      raise exception 'bad_payload';
    end if;
    for v_row in select value from jsonb_array_elements(p_payload -> 'roster' -> 'names') loop
      v_name := btrim(coalesce(v_row ->> 'name', ''));
      if char_length(v_name) < 1 or char_length(v_name) > 40
         or coalesce(v_row ->> 'tab', '') = '' or length(v_row ->> 'tab') > 100
         or upper(coalesce(v_row ->> 'cell', '')) !~ '^[A-Z]{1,3}[1-9][0-9]{0,6}$' then
        v_badname := v_badname + 1;
        continue;
      end if;
      if exists (select 1 from characters c where c.guild_id = v_job.guild_id and c.name = v_name) then
        v_member := v_member + 1;
        continue;
      end if;
      if exists (select 1 from roster_candidates rc where rc.guild_id = v_job.guild_id and rc.name = v_name and rc.status = 'pending') then
        v_pending := v_pending + 1;
        continue;
      end if;
      if exists (
        select 1 from roster_candidates rc
        where rc.guild_id = v_job.guild_id and rc.name = v_name and rc.source = 'sheet' and rc.status = 'rejected'
      ) then
        v_excluded := v_excluded + 1;
        continue;
      end if;
      insert into roster_candidates (guild_id, name, source, event_id, proposed_by, job_id, sheet_tab, sheet_cell)
      values (v_job.guild_id, v_name, 'sheet', null, v_actor, p_job, v_row ->> 'tab', upper(v_row ->> 'cell'));
      v_cand := v_cand + 1;
    end loop;
  end if;

  v_out := jsonb_build_object(
    'status', 'stored', 'results', v_results, 'inputs', v_inputs, 'items', v_items, 'unplaced', v_unplaced,
    'labels', v_labels, 'skipped_label', v_label_rows - v_labels,
    'candidates', v_cand, 'skipped_member', v_member, 'skipped_pending', v_pending,
    'skipped_excluded', v_excluded, 'skipped_name', v_badname
  );
  update ingest_jobs set summary = coalesce(summary, '{}'::jsonb) || jsonb_build_object('binding_store', v_out)
  where id = p_job;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_job.guild_id, v_actor, 'sheet_binding', p_job::text,
          'items ' || v_items || ' unplaced ' || v_unplaced || ' candidates ' || v_cand || ' excluded ' || v_excluded);
  return v_out;
end;
$$;

-- 3. One cell: a stored result, else an input, else the label (056), else '' (FALSE in a checkbox column).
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
    (select to_jsonb(l.txt)
     from binding_labels l
     where l.definition_id = p_def and l.guild_id = p_guild and l.tab = p_tab and l.row = p_row and l.col = p_col),
    case when exists (
      select 1 from calc_inputs i2 where i2.definition_id = p_def and i2.guild_id = p_guild
        and i2.tab = p_tab and i2.col = p_col and i2.kind = 'bool'
    ) then to_jsonb('FALSE'::text) else to_jsonb(''::text) end
  );
$$;

-- The text cells of one tab's rectangle: a result's text, else an input's, else the label's (056).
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
    )
  union all
  select l.row, l.col, l.txt
  from binding_labels l
  where l.definition_id = p_def and l.guild_id = p_guild and l.tab = p_tab
    and l.row between p_r1 and p_r2 and l.col between p_c1 and p_c2
    and not exists (
      select 1 from calc_results r3
      where r3.definition_id = p_def and r3.guild_id = p_guild and r3.tab = p_tab and r3.row = l.row and r3.col = l.col
    )
    and not exists (
      select 1 from calc_inputs i3
      where i3.definition_id = p_def and i3.guild_id = p_guild and i3.tab = p_tab and i3.row = l.row and i3.col = l.col
    );
$$;

-- 4. Sheet results for one guild on one screen (or all screens when p_screen is null). 051 body; the member changes
-- are listed at the top of this file. Returns {binding, blocks, source_only_tabs, unplaced, screens, member_scope}.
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

revoke all on function guildops_v07.ingest_job_store_binding(uuid, jsonb) from public, anon, authenticated;
revoke all on function guildops_v07.binding_cell_value(uuid, uuid, text, int, int) from public, anon, authenticated;
revoke all on function guildops_v07.binding_text_cells(uuid, uuid, text, int, int, int, int) from public, anon, authenticated;
revoke all on function guildops_v07.binding_screen_read(text, uuid, text) from public, anon, authenticated;
grant execute on function guildops_v07.binding_screen_read(text, uuid, text) to guildops_app;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    grant execute on function guildops_v07.ingest_job_store_binding(uuid, jsonb) to guildops_worker;
  end if;
end
$$;
