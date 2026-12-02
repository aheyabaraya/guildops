-- 060: every later confirmed upload of a guild stores its binding, or fails with a named code (2026-12-02) on project
-- ax-guildops only. Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge).
--
-- Seen on the deployed preview (Modal work server, 2026-12-02): the synthetic guild g-syn-web3 received three different
-- synthetic workbooks in a row. Jobs 1 and 2 stored; job 3 was confirmed but its store failed with a bare unique
-- violation (summary binding_store.code `error__duplicate_key_value_violates_uniq`, cut at 40 characters, the log line
-- dropped the code), and the panel still said 확정됨.
--
-- Cause (work server, fixed in product/service/binding_load.py build_payload): the guild folder's calc.sqlite keeps
-- every definition the folder ever ran, and the payload read every row of it. Job 2 already carried job 1's cells; job
-- 3 shared job 2's tabs, so one payload held the same (tab, row, col) twice and calc_results'
-- (definition_id, tab, row, col) key refused the whole call. The payload now holds only the confirmed definition's rows.
--
-- This file:
--   1. ingest_job_store_binding: 056 body. Before anything is written, a payload that holds the same cell twice in its
--      results or inputs is refused with `duplicate_cell`, and the same item id twice with `duplicate_item` (a named
--      refusal instead of a unique violation; a work server older than the fix gets it too). Nothing is deduplicated:
--      two values for one cell are two definitions mixed, and choosing one could store another workbook's numbers.
--      A later upload of a guild adds its binding as the newest one (binding_screen_read reads the newest by
--      confirmed_at); the same binding hash again replaces its own rows; the same definition again replaces its calc
--      rows and labels. Roster candidates, excluded names, characters and power history are never deleted here.
--   2. ingest_job_binding_failed: the job summary keeps the whole failure code (up to 80 characters: letters, digits,
--      `_ : . -`, such as `db_sql:duplicate_key_value_violates_unique_constraint`) and, from a new work server, the
--      constraint's name (a schema identifier, never a value). The 048 two-argument call keeps working.

-- 1. The store, with the duplicate guard.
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
  -- 060: one cell twice (two definitions mixed in one payload) or one item id twice is refused by name, before any
  -- row is touched. Never deduplicated: either value could be another workbook's.
  if exists (
    select 1 from jsonb_array_elements(p_payload -> 'results') e
    group by e ->> 0, e ->> 1, e ->> 2 having count(*) > 1
  ) or exists (
    select 1 from jsonb_array_elements(p_payload -> 'inputs') e
    group by e ->> 0, e ->> 1, e ->> 2 having count(*) > 1
  ) then
    raise exception 'duplicate_cell';
  end if;
  if exists (
    select 1 from jsonb_array_elements(p_payload -> 'items') e
    group by e ->> 'id' having count(*) > 1
  ) then
    raise exception 'duplicate_item';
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
  -- a stored binding replaces an earlier failed attempt's note for this job
  update ingest_jobs set summary = coalesce(summary, '{}'::jsonb) || jsonb_build_object('binding_store', v_out)
  where id = p_job;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_job.guild_id, v_actor, 'sheet_binding', p_job::text,
          'items ' || v_items || ' unplaced ' || v_unplaced || ' candidates ' || v_cand || ' excluded ' || v_excluded);
  return v_out;
end;
$$;

-- 2. The failure note keeps the whole code, and the constraint's name when there is one.
create or replace function guildops_v07.ingest_job_binding_failed(p_job uuid, p_code text, p_constraint text)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_code is null or p_code !~ '^[a-z0-9_:.-]{1,80}$' then
    raise exception 'bad_code';
  end if;
  if p_constraint is not null and p_constraint !~ '^[a-z0-9_]{1,63}$' then
    raise exception 'bad_code';
  end if;
  update ingest_jobs
  set summary = coalesce(summary, '{}'::jsonb) || jsonb_build_object('binding_store',
        jsonb_strip_nulls(jsonb_build_object('status', 'failed', 'code', p_code, 'constraint', p_constraint)))
  where id = p_job and status = 'confirmed';
end;
$$;

create or replace function guildops_v07.ingest_job_binding_failed(p_job uuid, p_code text)
returns void
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  select guildops_v07.ingest_job_binding_failed(p_job, p_code, null::text);
$$;

revoke all on function guildops_v07.ingest_job_store_binding(uuid, jsonb) from public, anon, authenticated;
revoke all on function guildops_v07.ingest_job_binding_failed(uuid, text) from public, anon, authenticated;
revoke all on function guildops_v07.ingest_job_binding_failed(uuid, text, text) from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    grant execute on function guildops_v07.ingest_job_store_binding(uuid, jsonb) to guildops_worker;
    grant execute on function guildops_v07.ingest_job_binding_failed(uuid, text) to guildops_worker;
    grant execute on function guildops_v07.ingest_job_binding_failed(uuid, text, text) to guildops_worker;
  end if;
end
$$;
