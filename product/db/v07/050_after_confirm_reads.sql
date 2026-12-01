-- 050: two small reads for the screens after a confirmed upload (QA 2026-12-01) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge). Read-only: no table,
-- no column and no earlier function changes. The face works without it (each read falls back when the function is
-- missing), it only says less.
--
-- 1. ratio_draft_brief: 반영 대기 listed settlement drafts only and said "대기 중인 초안이 없어요" while a
--    distribution-ratio draft waited. The desk now lists the waiting draft with its version, method, who made it and
--    when. distribution_policy_read (041) gives neither the proposer's name nor the time. Staff only; a member gets
--    null.
-- 2. sheet_power_status: when the guild's newest confirmed sheet had no combat power column (the job summary's
--    power.status is none / ambiguous), 명단 and 내 현황 say so (operator: a link to the 전투력 사진 칸). A member
--    cannot read ingest_jobs (027 RLS is staff only), so this returns the status word alone to any member of the guild:
--    no tab, no column, no names, no values.

create or replace function guildops_v07.ratio_draft_brief(p_guild text, p_actor uuid)
returns jsonb
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_out jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null or v_role not in ('operator', 'approver') then
    return null;
  end if;
  select jsonb_build_object(
           'id', d.id, 'version', d.version, 'method', d.method, 'origin', d.origin, 'created_at', d.created_at,
           'created_by_me', d.created_by = p_actor,
           'proposer', (select u.display_name from users u where u.id = d.created_by))
    into v_out
    from distribution_policy_versions d
   where d.guild_id = v_guild and d.status = 'draft'
   order by d.version desc
   limit 1;
  return v_out;
end;
$$;

revoke all on function guildops_v07.ratio_draft_brief(text, uuid) from public, anon, authenticated;
grant execute on function guildops_v07.ratio_draft_brief(text, uuid) to guildops_app;

create or replace function guildops_v07.sheet_power_status(p_guild text, p_actor uuid)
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
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_actor) then
    return null;
  end if;
  select jsonb_build_object('status', j.summary -> 'power' ->> 'status', 'confirmed_at', j.updated_at)
    into v_out
    from ingest_jobs j
   where j.guild_id = v_guild and j.status = 'confirmed'
   order by j.created_at desc, j.id desc
   limit 1;
  return v_out;
end;
$$;

revoke all on function guildops_v07.sheet_power_status(text, uuid) from public, anon, authenticated;
grant execute on function guildops_v07.sheet_power_status(text, uuid) to guildops_app;
