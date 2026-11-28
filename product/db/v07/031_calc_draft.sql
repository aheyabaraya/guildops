-- 031: a draft whose amounts come from the sheet calc (B1b on the platform).
-- The face runs the calc (record_calc) and passes each present member's amount. This writes the draft the
-- same way create_split_draft does: author check, present participants only, one line per member, and the
-- remainder line (budget minus the sum). Whole minor units; the sum may not exceed the budget.
-- Synthetic tests only until min applies it; no remote apply from here.

-- p_calc keeps what a later roster change and a rejection need: the record written and the restore token.
drop function if exists guildops_v07.create_calc_draft(uuid, bigint, uuid, jsonb);

create or replace function guildops_v07.create_calc_draft(
  p_event_id uuid,
  p_budget bigint,
  p_author uuid,
  p_lines jsonb,
  p_calc jsonb default '{}'::jsonb
)
returns uuid
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_run uuid;
  v_session uuid;
  v_ids uuid[];
  v_n int;
  v_i int;
  v_cid uuid;
  v_amount bigint;
  v_sum bigint := 0;
  v_share bigint;
  v_rem bigint;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  if jsonb_typeof(p_lines) is distinct from 'array' then
    raise exception 'lines_invalid';
  end if;
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_author then
    raise exception 'author_mismatch';
  end if;
  select e.guild_id into v_guild from events e where e.id = p_event_id;
  if v_guild is null then
    raise exception 'event_missing';
  end if;
  select coalesce(array_agg(p.character_id order by p.character_id), array[]::uuid[])
    into v_ids
  from participations p
  where p.event_id = p_event_id and p.status = 'present';
  v_n := coalesce(array_length(v_ids, 1), 0);
  if v_n = 0 then
    raise exception 'participants_required';
  end if;
  if (select count(distinct x.value->>'character_id') from jsonb_array_elements(p_lines) as x(value))
     <> jsonb_array_length(p_lines) then
    raise exception 'line_duplicate';
  end if;
  for v_i in 0 .. jsonb_array_length(p_lines) - 1 loop
    v_cid := (p_lines -> v_i ->> 'character_id')::uuid;
    v_amount := (p_lines -> v_i ->> 'amount')::bigint;
    if v_cid is null or not (v_cid = any(v_ids)) then
      raise exception 'line_not_participant';
    end if;
    if v_amount is null or v_amount < 0 then
      raise exception 'amount_invalid';
    end if;
    v_sum := v_sum + v_amount;
  end loop;
  if v_sum > p_budget then
    raise exception 'amount_over_budget';
  end if;
  v_rem := p_budget - v_sum;

  insert into settlement_runs (
    guild_id, event_id, status, method, budget_minor, remainder_minor,
    created_by, params, power_snapshot_ids
  ) values (
    v_guild, p_event_id, 'draft', 'sheet_formula', p_budget, v_rem,
    p_author, jsonb_build_object('source', 'calc') || coalesce(p_calc, '{}'::jsonb), '{}'
  ) returning id into v_run;

  for v_i in 1 .. v_n loop
    select coalesce(sum((x.value ->> 'amount')::bigint), 0) into v_share
    from jsonb_array_elements(p_lines) as x(value)
    where (x.value ->> 'character_id')::uuid = v_ids[v_i];
    insert into settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
    values (v_guild, v_run, v_ids[v_i], v_share, 'credit');
  end loop;
  insert into settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
  values (v_guild, v_run, null, v_rem, 'remainder');
  return v_run;
end;
$$;

revoke all on function guildops_v07.create_calc_draft(uuid, bigint, uuid, jsonb, jsonb) from public;
grant execute on function guildops_v07.create_calc_draft(uuid, bigint, uuid, jsonb, jsonb) to guildops_app;
