-- 053: a sheet name the operator excluded stays excluded on later uploads (2026-12-01, D97) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge).
--
-- Before (048): a confirmed upload proposes the sheet's member names as roster candidates and skips a name that is
-- already a character of the guild or already pending. A name the operator had excluded (제외 -> status 'rejected')
-- was neither, so the next upload of the same sheet proposed it again and the operator had to exclude it again.
--
-- Now (D97, min 2026-12-01 "반영해 두자"):
--   - ingest_job_store_binding also skips a name that has a rejected SHEET candidate in the same guild. Exact name
--     after trimming (the stored name is already trimmed); nothing is matched by a similar name. The summary keeps
--     048's counts and adds skipped_excluded; the audit line says how many were left out.
--   - excluded_sheet_names: the operator sees those names (one row per name: the newest rejected sheet candidate),
--     except a name that is a character or pending again.
--   - restore_roster_candidate (다시 후보로): the operator puts one excluded name back to pending. It is a candidate
--     again, nothing more: only the operator's approval creates the character (D93 unchanged). Audited.
-- A name excluded from 명단 기록 by hand (source manual or screenshot) is not part of this rule.
-- Guild scope: names are compared only within the job's guild.

create index if not exists roster_candidates_rejected_sheet_name
  on guildops_v07.roster_candidates (guild_id, name)
  where status = 'rejected' and source = 'sheet';

-- 1. 048 body, plus the excluded-name skip and the skipped_excluded count.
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
      -- 053 (D97): a sheet name the operator excluded (제외) before stays out until the operator brings it back.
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

-- 2. The names the operator excluded from the sheet candidates (operator only, like the decision itself).
-- Returns [{candidate_id, name, sheet_tab, sheet_cell, decided_at}], newest decision first. A name that is a character
-- or pending again is not listed (it is no longer excluded).
create or replace function guildops_v07.excluded_sheet_names(p_guild text, p_actor uuid)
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
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object(
             'candidate_id', x.id, 'name', x.name, 'sheet_tab', x.sheet_tab, 'sheet_cell', x.sheet_cell,
             'decided_at', x.decided_at
           ) order by x.decided_at desc nulls last, x.id desc)
    from (
      select distinct on (rc.name) rc.id, rc.name, rc.sheet_tab, rc.sheet_cell, rc.decided_at
      from roster_candidates rc
      where rc.guild_id = v_guild and rc.source = 'sheet' and rc.status = 'rejected'
        and not exists (select 1 from characters c where c.guild_id = v_guild and c.name = rc.name)
        and not exists (
          select 1 from roster_candidates p where p.guild_id = v_guild and p.name = rc.name and p.status = 'pending'
        )
      order by rc.name, rc.id desc
      limit 500
    ) x
  ), '[]'::jsonb);
end;
$$;

-- 3. 다시 후보로: the operator puts one excluded sheet name back to pending (operator only, audited). The row keeps
-- its job, tab and cell; the decision fields are cleared because nothing is decided any more. It never creates a
-- character. Refuses: actor_mismatch, not_operator, candidate_not_excluded (unknown, other guild, not a sheet
-- candidate, or not rejected), candidate_already_member, candidate_already_pending.
create or replace function guildops_v07.restore_roster_candidate(p_guild text, p_actor uuid, p_candidate bigint)
returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_name text;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  select rc.name into v_name
  from roster_candidates rc
  where rc.id = p_candidate and rc.guild_id = v_guild and rc.source = 'sheet' and rc.status = 'rejected'
  for update;
  if not found then
    raise exception 'candidate_not_excluded';
  end if;
  if exists (select 1 from characters c where c.guild_id = v_guild and c.name = v_name) then
    raise exception 'candidate_already_member';
  end if;
  if exists (select 1 from roster_candidates p where p.guild_id = v_guild and p.name = v_name and p.status = 'pending') then
    raise exception 'candidate_already_pending';
  end if;
  update roster_candidates
  set status = 'pending', decided_by = null, decided_at = null
  where id = p_candidate;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'candidate_restore', p_candidate::text, 'pending');
  return p_candidate;
end;
$$;

revoke all on function guildops_v07.ingest_job_store_binding(uuid, jsonb) from public;
revoke all on function guildops_v07.excluded_sheet_names(text, uuid) from public;
revoke all on function guildops_v07.restore_roster_candidate(text, uuid, bigint) from public;
grant execute on function guildops_v07.ingest_job_store_binding(uuid, jsonb) to guildops_worker;
grant execute on function guildops_v07.excluded_sheet_names(text, uuid) to guildops_app;
grant execute on function guildops_v07.restore_roster_candidate(text, uuid, bigint) to guildops_app;
