-- 033: CSV 정리 (2026-11-28 종단 추적에서 발견).
-- 1) 반려된 초안이 staff 분배 CSV에서 '계산됨'으로 나오던 것을 '반려됨'으로 쓴다.
-- 2) 길드 잔여(remainder) 줄을 staff 원장 CSV에 넣는다. 구성원에게는 여전히 보이지 않는다.
-- 028의 export_rows를 같은 이름으로 다시 만든다(create or replace). 원격에는 아직 적용하지 않았다.

create or replace function guildops_v07.export_rows(p_guild text, p_actor uuid, p_kind text, p_period text)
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
  v_staff boolean;
  v_since timestamptz;
  v_out jsonb := '[]'::jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  if p_kind not in ('participation', 'splits', 'ledger', 'balances') then
    raise exception 'bad_export_kind';
  end if;
  v_guild := guild_uuid(p_guild);
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null then
    return null;
  end if;
  v_staff := v_role in ('operator', 'approver');
  select c.id into v_char from characters c
   where c.guild_id = v_guild and c.owner_user_id = p_actor order by c.id limit 1;
  v_since := case p_period when '1d' then now() - interval '1 day' when '7d' then now() - interval '7 days'
                           when '30d' then now() - interval '30 days' else null end;

  if p_kind = 'participation' then
    select coalesce(jsonb_agg(jsonb_build_object(
      'date', to_char(e.happened_at at time zone 'Asia/Seoul', 'YYYY-MM-DD'),
      'content', case when e.content_kind = 'siege' then '공성' else '보탐' end,
      'boss', e.boss,
      'character', c.name,
      'present', 1
    ) order by e.happened_at, c.name), '[]'::jsonb) into v_out
    from participations p
    join events e on e.guild_id = p.guild_id and e.id = p.event_id
    join characters c on c.guild_id = p.guild_id and c.id = p.character_id
    where p.guild_id = v_guild and e.roster_status = 'confirmed'
      and (v_since is null or e.happened_at >= v_since)
      and (v_staff or p.character_id = v_char);
  elsif p_kind = 'splits' then
    select coalesce(jsonb_agg(row_j order by row_j->>'date', row_j->>'character'), '[]'::jsonb) into v_out
    from (
      select jsonb_build_object(
        'date', to_char(e.happened_at at time zone 'Asia/Seoul', 'YYYY-MM-DD'),
        'content', case when e.content_kind = 'siege' then '공성' else '보탐' end,
        'boss', e.boss,
        'method', r.method,
        'character', c.name,
        'amount', sl.amount_minor,
        'status', case when r.status = 'posted' then '반영됨' when r.status = 'rejected' then '반려됨' else '계산됨' end
      ) as row_j
      from settlement_lines sl
      join settlement_runs r on r.guild_id = sl.guild_id and r.id = sl.run_id
      join events e on e.guild_id = r.guild_id and e.id = r.event_id
      join characters c on c.guild_id = sl.guild_id and c.id = sl.character_id
      where sl.guild_id = v_guild
        and (v_staff or (sl.character_id = v_char and r.status = 'posted'))
        and (v_staff or r.status = 'posted')
    ) x;
  elsif p_kind = 'ledger' then
    select coalesce(jsonb_agg(jsonb_build_object(
      'date', to_char(le.created_at at time zone 'Asia/Seoul', 'YYYY-MM-DD'),
      'kind', le.kind,
      'character', coalesce(c.name, '길드 잔여'),
      'amount', le.amount_minor,
      'confirmed', ''
    ) order by le.created_at, le.id), '[]'::jsonb) into v_out
    from ledger_entries le
    left join characters c on c.guild_id = le.guild_id and c.id = le.character_id
    where le.guild_id = v_guild and le.kind in ('credit', 'adjustment', 'withdrawal', 'opening', 'remainder')
      and (v_staff or (le.character_id = v_char and le.kind <> 'remainder'));
  else
    select coalesce(jsonb_agg(jsonb_build_object(
      'character', c.name,
      'balance', guildops_v07.personal_balance(v_guild, c.id),
      'requested', coalesce((
        select sum(w.amount_minor) from withdrawal_requests w
        where w.guild_id = v_guild and w.character_id = c.id and w.status = 'requested'), 0)
    ) order by c.name), '[]'::jsonb) into v_out
    from characters c
    where c.guild_id = v_guild and (v_staff or c.id = v_char);
  end if;
  return v_out;
end;
$$;
