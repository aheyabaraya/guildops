-- 064: record writes wait for a running job, and an unchanged re-upload retries a failed screen store (2026-12-02) on
-- project ax-guildops only. Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge).
--
-- 1. ingest_guild_job_mark(guild slug, runner): what the work server checks before and after a guild record write
--    (/records/calc, /records/restore, /policy/apply, /policy/lift, /recalc). Since #104 a sheet job runs in the Modal
--    job function and commits the work folder (a Modal Volume) at its end, while the web function commits after every
--    record write; Volume files are last-commit-wins, so a write made while a job of the same guild ran could be
--    overwritten by the job's commit (or overwrite the job's new calc store). The server refuses such a write with 409.
--    Answer: {running: a job of this guild for this runner (or with none) is running, mark: text that changes whenever
--    such a job is claimed or finished}. Counts and times only, no value.
-- 2. ingest_job_binding_missing(job): true when the job is confirmed or unchanged, has a confirmed hash, and the guild
--    has no service binding of that hash. A guild whose store failed (or ran before 048/060) could not fix its screens
--    by uploading the same file again: the job ended unchanged and never stored. The worker now asks this after an
--    unchanged job and stores the last confirmed run's binding (no model call, no re-analysis).
-- 3. ingest_job_store_binding: 060 body; an unchanged job is accepted when (2) holds, else refused `binding_present`.
-- 4. ingest_job_binding_failed: the note is written on an unchanged job too.

-- 1. The guild's job mark.
create or replace function guildops_v07.ingest_guild_job_mark(p_guild text, p_runner text)
returns jsonb
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_out jsonb;
begin
  if p_guild is null or char_length(p_guild) not between 1 and 80 then
    raise exception 'bad_guild';
  end if;
  if p_runner is not null and p_runner !~ '^[a-z0-9_-]{1,20}$' then
    raise exception 'bad_runner';
  end if;
  select g.id into v_guild from guilds g where g.slug = p_guild;
  if v_guild is null then
    return jsonb_build_object('running', false, 'mark', 'none');
  end if;
  select jsonb_build_object(
           'running', coalesce(bool_or(j.status = 'running'), false),
           'mark', count(*) filter (where j.status <> 'queued')::text || ':'
                   || coalesce(to_char(max(j.updated_at) filter (where j.status <> 'queued') at time zone 'UTC',
                                       'YYYY-MM-DD"T"HH24:MI:SS.US'), '-'))
    into v_out
  from ingest_jobs j
  where j.guild_id = v_guild and (j.runner is null or j.runner = p_runner);
  return v_out;
end;
$$;

-- 2. Does the guild still lack this job's confirmed binding?
create or replace function guildops_v07.ingest_job_binding_missing(p_job uuid)
returns boolean
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select coalesce((
    select j.status in ('confirmed', 'unchanged') and j.confirmed_hash is not null
           and not exists (
             select 1 from service_bindings b where b.guild_id = j.guild_id and b.binding_hash = j.confirmed_hash
           )
    from ingest_jobs j where j.id = p_job
  ), false);
$$;

-- 3. The store (060 body), an unchanged job accepted when its binding is missing.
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
  -- 064: an unchanged re-upload stores again only when the guild has no binding of its confirmed hash (the earlier
  -- store failed, or ran before 048). One already stored is never stored twice by an unchanged job.
  if v_job.status = 'unchanged' then
    if v_job.confirmed_hash is null or exists (
      select 1 from service_bindings b where b.guild_id = v_job.guild_id and b.binding_hash = v_job.confirmed_hash
    ) then
      raise exception 'binding_present';
    end if;
  elsif v_job.status <> 'confirmed' then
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

-- 4. The failure note, on an unchanged job too.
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
  where id = p_job and status in ('confirmed', 'unchanged');
end;
$$;

revoke all on function guildops_v07.ingest_guild_job_mark(text, text) from public, anon, authenticated;
revoke all on function guildops_v07.ingest_job_binding_missing(uuid) from public, anon, authenticated;
revoke all on function guildops_v07.ingest_job_store_binding(uuid, jsonb) from public, anon, authenticated;
revoke all on function guildops_v07.ingest_job_binding_failed(uuid, text, text) from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    grant execute on function guildops_v07.ingest_guild_job_mark(text, text) to guildops_worker;
    grant execute on function guildops_v07.ingest_job_binding_missing(uuid) to guildops_worker;
    grant execute on function guildops_v07.ingest_job_store_binding(uuid, jsonb) to guildops_worker;
    grant execute on function guildops_v07.ingest_job_binding_failed(uuid, text, text) to guildops_worker;
  end if;
end
$$;
