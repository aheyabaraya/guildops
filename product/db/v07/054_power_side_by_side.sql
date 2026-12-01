-- 054: combat power from side-by-side groups of one sheet table (2026-12-01, Hit2) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge). 052 and 053 are other
-- streams'.
--
-- A guild sheet can keep its members in parties side by side: one header row with `닉네임 | 스펙(공명방)` four times
-- (columns C/D, F/G, J/K, M/N). ax-agent now reads that as one member table (the groups' rows together) and hands the
-- work server one payload whose rows sit in four power columns. 046/048 accepted a row only in the payload's one
-- `column`, so the call was refused (bad_row) and nothing was stored. This replaces `ingest_job_store_power` with the
-- 048 body plus one change: an optional `columns` array (distinct letters, the first equal to `column`); a row's cell
-- must be in one of them. A payload without `columns` is checked exactly as before. Names, duplicates, guild scope,
-- gaps and the refusal codes are unchanged; no amount is computed here.

-- 048 body, except that a row's cell may be in any of `columns`.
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
  v_cols text[];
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
  -- 054: side-by-side groups (one member table in several columns of one header row). `columns` lists them; `column`
  -- is the first. Without `columns` the table is the one `column` (046).
  if p_power ? 'columns' then
    if jsonb_typeof(p_power -> 'columns') <> 'array' or jsonb_array_length(p_power -> 'columns') not between 1 and 26 then
      raise exception 'bad_power';
    end if;
    select array_agg(upper(coalesce(x.value #>> '{}', '')) order by x.ordinality) into v_cols
    from jsonb_array_elements(p_power -> 'columns') with ordinality x;
    if exists (select 1 from unnest(v_cols) c where c !~ '^[A-Z]{1,3}$') or v_cols[1] <> v_col
       or (select count(distinct c) from unnest(v_cols) c) <> array_length(v_cols, 1) then
      raise exception 'bad_power';
    end if;
  else
    v_cols := array[v_col];
  end if;

  -- The newest stored sheet decides what is still open; a value stored earlier stays in the history.
  delete from combat_power_sheet_gaps where guild_id = v_job.guild_id;

  for v_row in select value from jsonb_array_elements(p_power -> 'rows') loop
    v_name := btrim(coalesce(v_row ->> 'name', ''));
    v_cell := upper(coalesce(v_row ->> 'cell', ''));
    v_reason := nullif(v_row ->> 'reason', '');
    if v_name = '' or length(v_name) > 100 or v_cell !~ '^[A-Z]{1,3}[1-9][0-9]{0,6}$' or not (regexp_replace(v_cell, '[0-9]+$', '') = any (v_cols)) then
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

revoke all on function guildops_v07.ingest_job_store_power(uuid, jsonb) from public;
grant execute on function guildops_v07.ingest_job_store_power(uuid, jsonb) to guildops_worker;
