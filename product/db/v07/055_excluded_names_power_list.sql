-- 055: names the operator excluded (D97, 053) stay out of 명단's "시트의 전투력 열에 있지만 명단에 없는 이름" too
-- (2026-12-01 walkthrough #6: an excluded name was still listed there).
-- for guildops_v07 on project ax-guildops only. Idempotent. Not applied remotely in this change (the supervisor applies
-- it after merge). Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
--
-- combat_power_roster is 046's body with one change: the staff-only `unmatched` list skips a sheet name that has a
-- rejected sheet candidate (excluded on 명단, 053) and no pending one. 다시 후보로 makes the name pending again, and
-- it is listed again. Characters, powers and gaps of characters are unchanged. Read-only.

create or replace function guildops_v07.combat_power_roster(p_guild text, p_actor uuid)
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
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null then
    raise exception 'not_member';
  end if;
  return jsonb_build_object(
    'characters', coalesce((
      select jsonb_agg(x.rec order by x.name, x.id)
      from (
        select c.id, c.name, jsonb_build_object(
          'character_id', c.id::text,
          'value', s.value,
          'source', s.source,
          'measured_at', s.measured_at,
          'sheet_tab', s.sheet_tab,
          'sheet_cell', s.sheet_cell,
          'sheet_column', s.sheet_column,
          'job_id', s.job_id::text,
          'gap', (
            select jsonb_build_object('reason', g.reason, 'sheet_tab', g.sheet_tab, 'sheet_cell', g.sheet_cell)
            from combat_power_sheet_gaps g
            where g.guild_id = v_guild and g.character_id = c.id
            order by g.id desc limit 1
          )
        ) as rec
        from characters c
        left join lateral (
          select s.value, s.source, s.measured_at, s.sheet_tab, s.sheet_cell, s.sheet_column, s.job_id
          from combat_power_snapshots s
          where s.guild_id = v_guild and s.character_id = c.id
          order by s.measured_at desc, s.id desc
          limit 1
        ) s on true
        where c.guild_id = v_guild
      ) x
    ), '[]'::jsonb),
    'unmatched', case when v_role in ('operator', 'approver') then coalesce((
      select jsonb_agg(jsonb_build_object('sheet_name', g.sheet_name, 'sheet_tab', g.sheet_tab, 'sheet_cell', g.sheet_cell,
                                          'reason', g.reason) order by g.id)
      from combat_power_sheet_gaps g
      where g.guild_id = v_guild and g.character_id is null
        -- 055 (D97): a name the operator excluded stays out of this list too, until 다시 후보로 makes it pending
        and not (
          exists (select 1 from roster_candidates rc
                  where rc.guild_id = v_guild and rc.source = 'sheet' and rc.status = 'rejected' and rc.name = g.sheet_name)
          and not exists (select 1 from roster_candidates rp
                          where rp.guild_id = v_guild and rp.status = 'pending' and rp.name = g.sheet_name)
        )
    ), '[]'::jsonb) else '[]'::jsonb end
  );
end;
$$;

revoke all on function guildops_v07.combat_power_roster(text, uuid) from public;
grant execute on function guildops_v07.combat_power_roster(text, uuid) to guildops_app;
