-- 036: 시트 공식(sheet_formula) 분배는 SQL로 만들지 않는다 (min 결정, 2026-11-29: 엔진으로 옮기기).
-- 계산 엔진(031 create_calc_draft, 작업 서버 계산 저장소)만 시트 공식 몫을 낸다.
-- SQL의 시트 공식 항은 시트 정답과 다르므로(참여 항, 035 확인) 거절한다. 엔빵·전투력·기타 %는 그대로.
-- 승인 비율의 SQL 미러(034·035 params)는 기록으로만 남는다. create or replace, 원격에는 적용하지 않았다.

create or replace function guildops_v07.create_split_draft(
  p_event_id uuid,
  p_method text,
  p_budget bigint,
  p_author uuid,
  p_extra jsonb default '{}'::jsonb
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
  v_n int;
  v_i int;
  v_each bigint;
  v_rem bigint := 0;
  v_ids uuid[] := '{}';
  v_powers bigint[] := '{}';
  v_pcts numeric[] := '{}';
  v_shares bigint[] := '{}';
  v_snap_ids bigint[] := '{}';
  v_params jsonb := coalesce(p_extra, '{}'::jsonb);
  v_formula jsonb;
  v_rows jsonb := '[]'::jsonb;
  v_cid uuid;
  v_sid bigint;
  v_pval bigint;
  v_share bigint;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  if p_method is null or p_method not in ('equal_split', 'combat_power', 'sheet_formula', 'custom') then
    raise exception 'method_unknown';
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

  if p_method = 'equal_split' then
    select s.each_minor, s.remainder_minor into v_each, v_rem
    from split_equal(p_budget, v_n) s;
    for v_i in 1 .. v_n loop
      v_shares := v_shares || v_each;
    end loop;
  elsif p_method = 'combat_power' then
    foreach v_cid in array v_ids loop
      v_sid := null;
      v_pval := null;
      select s.id, s.value into v_sid, v_pval
      from combat_power_snapshots s
      where s.character_id = v_cid and s.guild_id = v_guild
      order by s.measured_at desc, s.id desc
      limit 1;
      v_powers := v_powers || v_pval;
      if v_sid is not null then
        v_snap_ids := v_snap_ids || v_sid;
      end if;
    end loop;
    select array_agg(s.share_minor order by s.idx), max(s.remainder_minor)
      into v_shares, v_rem
    from split_by_power(p_budget, v_powers) s;
  elsif p_method = 'custom' then
    if jsonb_typeof(v_params->'pcts') is distinct from 'array' then
      raise exception 'pct_not_100';
    end if;
    select coalesce(array_agg(x::numeric), array[]::numeric[])
      into v_pcts
    from jsonb_array_elements_text(v_params->'pcts') as x;
    if coalesce(array_length(v_pcts, 1), 0) <> v_n then
      raise exception 'pct_not_100';
    end if;
    select array_agg(s.share_minor order by s.idx), max(s.remainder_minor)
      into v_shares, v_rem
    from split_custom_pct(p_budget, v_pcts) s;
  else
    -- 036: the sheet formula is computed by the calc engine (B1b, record_layout), never in SQL.
    -- SQL cannot reproduce a sheet's formula (the participation term differs), so it refuses instead of
    -- writing a draft with other amounts.
    raise exception 'ratio_needs_calc';
  end if;

  insert into settlement_runs (
    guild_id, event_id, status, method, budget_minor, remainder_minor,
    created_by, params, power_snapshot_ids
  ) values (
    v_guild, p_event_id, 'draft', p_method, p_budget, coalesce(v_rem, 0),
    p_author, coalesce(v_params, '{}'::jsonb), coalesce(v_snap_ids, '{}')
  ) returning id into v_run;

  for v_i in 1 .. v_n loop
    v_share := v_shares[v_i];
    insert into settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
    values (v_guild, v_run, v_ids[v_i], v_share, 'credit');
  end loop;
  insert into settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
  values (v_guild, v_run, null, coalesce(v_rem, 0), 'remainder');
  return v_run;
end;
$$;
