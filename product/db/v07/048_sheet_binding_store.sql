-- 048: a confirmed upload fills the guild's screens and roster candidates (2026-12-01) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge).
--
-- Before: a job reached `confirmed`, but nothing wrote the confirmed binding into the database (the only loader,
-- product/service/binding_load.py, is manual and local only). A fresh guild's home, 길드관리 and 은행관리 stayed
-- empty, the guild had no character, and the hosted work server (Modal) lost its run folder with the container.
--
-- Now, right after the job row says confirmed, the work server hands the run's confirmed binding to
-- `ingest_job_store_binding` (one call, ~25k calc rows fit):
--   - calc_definitions (by definition hash), calc_results and calc_inputs (as stored by the run), service_bindings
--     and service_binding_items (decision keep|combine, slot, feature, part, screen, A1 geometry), the same rows
--     binding_load.build_sql writes. The rows of the same binding hash are replaced, never added twice.
--   - the sheet's member names become roster candidates with source 'sheet'. Identity rule (D93, min 2026-12-01):
--     the AI never creates a character. A name is only proposed; the operator's approval creates the character
--     (decide_roster_candidate, or approve_sheet_candidates for all pending sheet names at once). A name that is
--     already a character of the guild, or already pending, is skipped. Nothing is matched by a similar name.
-- After approval, the newest stored sheet's combat power for that name (046 keeps the value of a name that matched
-- no character) is attached to the new character, so 명단 shows the power without a new upload.
--
-- Guild scope: every row is the job's guild; names are compared only among that guild's characters and candidates.
-- No amount is computed here: calc rows are stored as the run computed them.

-- 1. Candidates can come from a sheet, and say which job, tab and cell.
alter table guildops_v07.roster_candidates drop constraint if exists roster_candidates_source_check;
alter table guildops_v07.roster_candidates add constraint roster_candidates_source_check
  check (source in ('screenshot', 'manual', 'sheet'));
alter table guildops_v07.roster_candidates add column if not exists job_id uuid;
alter table guildops_v07.roster_candidates add column if not exists sheet_tab text;
alter table guildops_v07.roster_candidates add column if not exists sheet_cell text;
alter table guildops_v07.roster_candidates drop constraint if exists roster_candidates_job_fk;
alter table guildops_v07.roster_candidates add constraint roster_candidates_job_fk
  foreign key (guild_id, job_id) references guildops_v07.ingest_jobs (guild_id, id);
alter table guildops_v07.roster_candidates drop constraint if exists roster_candidates_sheet_ref;
alter table guildops_v07.roster_candidates add constraint roster_candidates_sheet_ref check (
  case when source = 'sheet' then job_id is not null and sheet_tab is not null and sheet_cell is not null
       else job_id is null and sheet_tab is null and sheet_cell is null end
) not valid;

-- 2. A name the power column had that matched no character keeps its value (or its cell's reason) until it is approved.
alter table guildops_v07.combat_power_sheet_gaps add column if not exists sheet_value bigint;
alter table guildops_v07.combat_power_sheet_gaps add column if not exists cell_reason text;
alter table guildops_v07.combat_power_sheet_gaps drop constraint if exists combat_power_sheet_gaps_value_check;
alter table guildops_v07.combat_power_sheet_gaps add constraint combat_power_sheet_gaps_value_check check (
  (sheet_value is null or (sheet_value > 0 and reason = 'unknown_character' and cell_reason is null))
  and (cell_reason is null or cell_reason in ('blank', 'zero', 'not_number', 'not_whole', 'negative'))
);

-- 046 body, except that an unknown name keeps sheet_value / cell_reason.
create or replace function guildops_v07.ingest_job_store_power(p_job uuid, p_power jsonb)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_job record;
  v_actor uuid;
  v_tab text;
  v_col text;
  v_header text;
  v_row jsonb;
  v_name text;
  v_cell text;
  v_reason text;
  v_value bigint;
  v_ids uuid[];
  v_stored int := 0;
  v_gaps int := 0;
  v_unknown int := 0;
begin
  select j.guild_id, j.status, j.actor into v_job from ingest_jobs j where j.id = p_job;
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
  if exists (select 1 from combat_power_snapshots s where s.guild_id = v_job.guild_id and s.job_id = p_job)
     or exists (select 1 from combat_power_sheet_gaps g where g.guild_id = v_job.guild_id and g.job_id = p_job) then
    raise exception 'already_stored';
  end if;
  if p_power is null or jsonb_typeof(p_power) <> 'object' or jsonb_typeof(p_power -> 'rows') <> 'array'
     or jsonb_array_length(p_power -> 'rows') > 2000 then
    raise exception 'bad_power';
  end if;
  v_tab := nullif(btrim(p_power ->> 'tab'), '');
  v_col := upper(coalesce(p_power ->> 'column', ''));
  v_header := left(nullif(btrim(p_power ->> 'header'), ''), 60);
  if v_tab is null or length(v_tab) > 100 or v_col !~ '^[A-Z]{1,3}$' then
    raise exception 'bad_power';
  end if;

  -- The newest stored sheet decides what is still open; a value stored earlier stays in the history.
  delete from combat_power_sheet_gaps where guild_id = v_job.guild_id;

  for v_row in select value from jsonb_array_elements(p_power -> 'rows') loop
    v_name := btrim(coalesce(v_row ->> 'name', ''));
    v_cell := upper(coalesce(v_row ->> 'cell', ''));
    v_reason := nullif(v_row ->> 'reason', '');
    if v_name = '' or length(v_name) > 100 or v_cell !~ '^[A-Z]{1,3}[1-9][0-9]{0,6}$' or v_cell !~ ('^' || v_col || '[0-9]+$') then
      raise exception 'bad_row';
    end if;
    if v_reason is not null and v_reason not in ('blank', 'zero', 'not_number', 'not_whole', 'negative') then
      raise exception 'bad_row';
    end if;
    v_value := null;
    if v_reason is null then
      if jsonb_typeof(v_row -> 'value') <> 'number' or (v_row ->> 'value') !~ '^[0-9]{1,15}$' then
        raise exception 'bad_row'; -- a value is a whole number written by the work server; anything else is its bug
      end if;
      v_value := (v_row ->> 'value')::bigint;
      if v_value = 0 then
        v_reason := 'zero'; -- a 0 is never a combat power (043 counts <= 0 as missing): keep it open, not stored
      end if;
    end if;

    select coalesce(array_agg(c.id order by c.id), array[]::uuid[]) into v_ids
    from characters c where c.guild_id = v_job.guild_id and c.name = v_name;

    if coalesce(array_length(v_ids, 1), 0) = 0 then
      -- 048: an unknown name keeps its sheet value (or the cell's own reason), so the operator's approval of the
      -- name as a roster candidate attaches the power without a new upload (attach_sheet_power).
      insert into combat_power_sheet_gaps (
        guild_id, job_id, character_id, sheet_name, sheet_tab, sheet_cell, sheet_column, reason, sheet_value, cell_reason
      ) values (
        v_job.guild_id, p_job, null, v_name, v_tab, v_cell, v_header, 'unknown_character',
        case when v_reason is null then v_value end, v_reason
      );
      v_gaps := v_gaps + 1;
      v_unknown := v_unknown + 1;
    elsif array_length(v_ids, 1) > 1 then
      insert into combat_power_sheet_gaps (guild_id, job_id, character_id, sheet_name, sheet_tab, sheet_cell, sheet_column, reason)
      values (v_job.guild_id, p_job, null, v_name, v_tab, v_cell, v_header, 'ambiguous_character');
      v_gaps := v_gaps + 1;
    elsif (select count(*) from jsonb_array_elements(p_power -> 'rows') x where btrim(coalesce(x.value ->> 'name', '')) = v_name) > 1 then
      -- the same character twice in the sheet: neither value is chosen
      insert into combat_power_sheet_gaps (guild_id, job_id, character_id, sheet_name, sheet_tab, sheet_cell, sheet_column, reason)
      values (v_job.guild_id, p_job, v_ids[1], null, v_tab, v_cell, v_header, 'duplicate_row');
      v_gaps := v_gaps + 1;
    elsif v_reason is not null then
      insert into combat_power_sheet_gaps (guild_id, job_id, character_id, sheet_name, sheet_tab, sheet_cell, sheet_column, reason)
      values (v_job.guild_id, p_job, v_ids[1], null, v_tab, v_cell, v_header, v_reason);
      v_gaps := v_gaps + 1;
    else
      insert into combat_power_snapshots (
        guild_id, character_id, value, measured_at, source, confirmed_by, job_id, sheet_tab, sheet_cell, sheet_column
      ) values (
        v_job.guild_id, v_ids[1], v_value, now(), 'sheet', v_actor, p_job, v_tab, v_cell, v_header
      );
      v_stored := v_stored + 1;
    end if;
  end loop;

  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_job.guild_id, v_actor, 'sheet_power', p_job::text, 'stored ' || v_stored || ' gaps ' || v_gaps);
  return jsonb_build_object('stored', v_stored, 'gaps', v_gaps, 'unknown', v_unknown);
end;
$$;

-- 3. The newest stored sheet's power for one name goes to the character the operator just created from it.
-- Internal: called by decide_roster_candidate and approve_sheet_candidates (security definer, no grant), which bind
-- the session actor first; p_decided_by is that operator.
-- One unknown-name row with a value -> a 'sheet' snapshot (the cell it came from, the operator as confirmed_by) and
-- the row is closed. A row without a value -> it becomes that character's gap with the cell's own reason (never 0).
-- The same name twice in the sheet -> no value is chosen; the character gets a duplicate_row gap.
create or replace function guildops_v07.attach_sheet_power(p_guild uuid, p_char uuid, p_name text, p_decided_by uuid)
returns boolean
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_ids bigint[];
  v_gap combat_power_sheet_gaps%rowtype;
begin
  select coalesce(array_agg(g.id order by g.id), array[]::bigint[]) into v_ids
  from combat_power_sheet_gaps g
  where g.guild_id = p_guild and g.character_id is null and g.sheet_name = p_name and g.reason = 'unknown_character';
  if coalesce(array_length(v_ids, 1), 0) = 0 then
    return false;
  end if;
  if array_length(v_ids, 1) > 1 then
    update combat_power_sheet_gaps
    set character_id = p_char, sheet_name = null, reason = 'duplicate_row', sheet_value = null, cell_reason = null
    where id = any (v_ids);
    return false;
  end if;
  select * into v_gap from combat_power_sheet_gaps where id = v_ids[1];
  if v_gap.sheet_value is not null then
    insert into combat_power_snapshots (
      guild_id, character_id, value, measured_at, source, confirmed_by, job_id, sheet_tab, sheet_cell, sheet_column
    ) values (
      p_guild, p_char, v_gap.sheet_value, now(), 'sheet', p_decided_by, v_gap.job_id, v_gap.sheet_tab, v_gap.sheet_cell, v_gap.sheet_column
    );
    delete from combat_power_sheet_gaps where id = v_gap.id;
    return true;
  end if;
  update combat_power_sheet_gaps
  set character_id = p_char, sheet_name = null, reason = coalesce(v_gap.cell_reason, 'blank'), cell_reason = null
  where id = v_gap.id;
  return false;
end;
$$;

-- 4. The work server stores one confirmed job's binding. p_payload (built by product/service/binding_load.py
-- build_payload, plus roster names from ax-agent/pipeline/roster_names.py):
--   {binding_hash, definition_hash, item_count, unplaced,
--    results: [[tab, row, col, kind, num, txt, status]], inputs: [[tab, row, col, kind, num, txt]],
--    items: [{id, type, tab, cells, r1, c1, r2, c2, decision, slot, feature, part, screen}],
--    roster: {source, names: [{name, tab, cell}]} | null}
-- binding_hash must be the job's confirmed hash. Returns {results, inputs, items, unplaced, candidates,
-- skipped_member, skipped_pending, skipped_name} and writes the same object to the job summary's binding_store.
-- Refuses: unknown_job, job_not_confirmed, actor_not_staff, hash_mismatch, bad_payload.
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
  v_unplaced int;
  v_name text;
  v_row jsonb;
  v_cand int := 0;
  v_member int := 0;
  v_pending int := 0;
  v_badname int := 0;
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
     or jsonb_array_length(p_payload -> 'items') > 5000 then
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

  insert into calc_results (guild_id, definition_id, tab, row, col, kind, num, txt, status)
  select v_job.guild_id, v_def, e ->> 0, (e ->> 1)::int, (e ->> 2)::int, e ->> 3, (e ->> 4)::double precision, e ->> 5,
         coalesce(e ->> 6, '')
  from jsonb_array_elements(p_payload -> 'results') e;
  get diagnostics v_results = row_count;
  insert into calc_inputs (guild_id, definition_id, tab, row, col, kind, num, txt)
  select v_job.guild_id, v_def, e ->> 0, (e ->> 1)::int, (e ->> 2)::int, e ->> 3, (e ->> 4)::double precision, e ->> 5
  from jsonb_array_elements(p_payload -> 'inputs') e;
  get diagnostics v_inputs = row_count;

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

  -- Sheet names -> candidates only (D93). An exact name already in the guild, or already pending, is skipped.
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
      insert into roster_candidates (guild_id, name, source, event_id, proposed_by, job_id, sheet_tab, sheet_cell)
      values (v_job.guild_id, v_name, 'sheet', null, v_actor, p_job, v_row ->> 'tab', upper(v_row ->> 'cell'));
      v_cand := v_cand + 1;
    end loop;
  end if;

  v_out := jsonb_build_object(
    'status', 'stored', 'results', v_results, 'inputs', v_inputs, 'items', v_items, 'unplaced', v_unplaced,
    'candidates', v_cand, 'skipped_member', v_member, 'skipped_pending', v_pending, 'skipped_name', v_badname
  );
  update ingest_jobs set summary = coalesce(summary, '{}'::jsonb) || jsonb_build_object('binding_store', v_out)
  where id = p_job;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_job.guild_id, v_actor, 'sheet_binding', p_job::text,
          'items ' || v_items || ' unplaced ' || v_unplaced || ' candidates ' || v_cand);
  return v_out;
end;
$$;

-- 5. A store that failed leaves the job confirmed and says so on the job row (the panel reads summary.binding_store).
create or replace function guildops_v07.ingest_job_binding_failed(p_job uuid, p_code text)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_code is null or p_code !~ '^[a-z_]{1,40}$' then
    raise exception 'bad_code';
  end if;
  update ingest_jobs
  set summary = coalesce(summary, '{}'::jsonb) || jsonb_build_object('binding_store', jsonb_build_object('status', 'failed', 'code', p_code))
  where id = p_job and status = 'confirmed';
end;
$$;

-- 6. 024 decide_roster_candidate, plus the sheet power of the approved name (attach_sheet_power).
create or replace function guildops_v07.decide_roster_candidate(
  p_guild text,
  p_actor uuid,
  p_candidate bigint,
  p_approve boolean
) returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_game uuid;
  v_role text;
  v_name text;
  v_event uuid;
  v_status text;
  v_char uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  select rc.name, rc.event_id, rc.status into v_name, v_event, v_status
  from roster_candidates rc
  where rc.id = p_candidate and rc.guild_id = v_guild;
  if v_status is distinct from 'pending' then
    raise exception 'candidate_not_pending';
  end if;
  if not p_approve then
    update roster_candidates
    set status = 'rejected', decided_by = p_actor, decided_at = now()
    where id = p_candidate;
    insert into audit_events (guild_id, actor_id, action, target, detail)
    values (v_guild, p_actor, 'candidate_reject', p_candidate::text, 'rejected');
    return null;
  end if;
  if exists (select 1 from characters c where c.guild_id = v_guild and c.name = v_name) then
    raise exception 'candidate_already_member';
  end if;
  select g.game_id into v_game from guilds g where g.id = v_guild;
  insert into characters (game_id, guild_id, name)
  values (v_game, v_guild, v_name)
  returning id into v_char;
  update roster_candidates
  set status = 'approved', decided_by = p_actor, decided_at = now(), character_id = v_char
  where id = p_candidate;
  perform attach_sheet_power(v_guild, v_char, v_name, p_actor);
  -- Adding the new member to a draft event roster goes through set_roster
  -- (the caller), which also recreates any unapproved settlement draft.
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'candidate_approve', p_candidate::text, 'approved');
  return v_char;
end;
$$;

-- 7. 모두 추가: the operator approves every pending sheet candidate at once (one audit line per candidate and one
-- for the batch). A name that became a character meanwhile stays pending and is counted (never merged).
-- Returns {approved, skipped_member, power_attached}.
create or replace function guildops_v07.approve_sheet_candidates(p_guild text, p_actor uuid)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_game uuid;
  v_role text;
  v_cand record;
  v_char uuid;
  v_approved int := 0;
  v_member int := 0;
  v_power int := 0;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  select g.game_id into v_game from guilds g where g.id = v_guild;
  for v_cand in
    select rc.id, rc.name from roster_candidates rc
    where rc.guild_id = v_guild and rc.status = 'pending' and rc.source = 'sheet'
    order by rc.id
    for update
  loop
    if exists (select 1 from characters c where c.guild_id = v_guild and c.name = v_cand.name) then
      v_member := v_member + 1;
      continue;
    end if;
    insert into characters (game_id, guild_id, name) values (v_game, v_guild, v_cand.name) returning id into v_char;
    update roster_candidates
    set status = 'approved', decided_by = p_actor, decided_at = now(), character_id = v_char
    where id = v_cand.id;
    if attach_sheet_power(v_guild, v_char, v_cand.name, p_actor) then
      v_power := v_power + 1;
    end if;
    insert into audit_events (guild_id, actor_id, action, target, detail)
    values (v_guild, p_actor, 'candidate_approve', v_cand.id::text, 'approved_all');
    v_approved := v_approved + 1;
  end loop;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'candidate_approve_all', 'sheet',
          'approved ' || v_approved || ' skipped ' || v_member || ' power ' || v_power);
  return jsonb_build_object('approved', v_approved, 'skipped_member', v_member, 'power_attached', v_power);
end;
$$;

revoke all on function guildops_v07.attach_sheet_power(uuid, uuid, text, uuid) from public;
revoke all on function guildops_v07.ingest_job_store_binding(uuid, jsonb) from public;
revoke all on function guildops_v07.ingest_job_binding_failed(uuid, text) from public;
revoke all on function guildops_v07.approve_sheet_candidates(text, uuid) from public;
revoke all on function guildops_v07.ingest_job_store_power(uuid, jsonb) from public;
revoke all on function guildops_v07.decide_roster_candidate(text, uuid, bigint, boolean) from public;
grant execute on function guildops_v07.ingest_job_store_binding(uuid, jsonb) to guildops_worker;
grant execute on function guildops_v07.ingest_job_binding_failed(uuid, text) to guildops_worker;
grant execute on function guildops_v07.ingest_job_store_power(uuid, jsonb) to guildops_worker;
grant execute on function guildops_v07.approve_sheet_candidates(text, uuid) to guildops_app;
grant execute on function guildops_v07.decide_roster_candidate(text, uuid, bigint, boolean) to guildops_app;
