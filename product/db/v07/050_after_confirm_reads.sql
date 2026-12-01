-- 050: after a confirmed upload (QA 2026-12-01) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge). 049 is another stream's.
--
-- 1. Distribution ratios are applied by the operator alone (min, 2026-12-01, D95). A second approver for every ratio
--    change was too much repeated work. The operator reviews the ratios and presses 적용해요 once: the work server
--    lifts and applies, then `apply_ratio_draft` records the version (operator only; the operator who made the draft
--    may apply it; an audit line `ratio_applied` keeps who did it). The table check that a version's approver differs
--    from its author (029b) is dropped. Money is unchanged: settlement drafts, bank postings, withdrawals and opening
--    balances still need a different approver (007, 025, 032 untouched). `approve_distribution_version` (035) stays
--    as it was; the face no longer calls it.
-- 2. sheet_power_status: when the guild's newest confirmed sheet had no combat power column (the job summary's
--    power.status is none / ambiguous), 명단 and 내 현황 say so (operator: a link to the 전투력 사진 칸). A member
--    cannot read ingest_jobs (027 RLS is staff only), so this returns the status word alone to any member of the guild:
--    no tab, no column, no names, no values. Read-only.

do $$
declare
  v_name text;
begin
  for v_name in
    select c.conname from pg_constraint c
    where c.conrelid = 'guildops_v07.distribution_policy_versions'::regclass and c.contype = 'c'
      and pg_get_constraintdef(c.oid) like '%approved_by <> created_by%'
  loop
    execute format('alter table guildops_v07.distribution_policy_versions drop constraint %I', v_name);
  end loop;
end
$$;

create or replace function guildops_v07.apply_ratio_draft(p_guild text, p_actor uuid, p_policy bigint)
returns integer
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_draft distribution_policy_versions%rowtype;
  v_params jsonb;
  v_wpow numeric;
  v_wpart numeric;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_actor and m.role = 'operator') then
    raise exception 'not_operator';
  end if;
  select * into v_draft from distribution_policy_versions d where d.guild_id = v_guild and d.id = p_policy for update;
  if v_draft.id is null or v_draft.status <> 'draft' then
    raise exception 'not_a_draft';
  end if;
  -- The same params as 034/035 approve_distribution_version: the applied ratios become the split weights.
  v_params := coalesce(v_draft.params, '{}'::jsonb);
  select (x.value ->> 'value')::numeric into v_wpow from jsonb_array_elements(v_draft.ratios) as x(value)
    where x.value ->> 'role' = 'power' and x.value ->> 'value' is not null limit 1;
  select (x.value ->> 'value')::numeric into v_wpart from jsonb_array_elements(v_draft.ratios) as x(value)
    where x.value ->> 'role' = 'participation' and x.value ->> 'value' is not null limit 1;
  if v_wpow is not null then v_params := jsonb_set(v_params, '{w_power}', to_jsonb(v_wpow)); end if;
  if v_wpart is not null then v_params := jsonb_set(v_params, '{w_participation}', to_jsonb(v_wpart)); end if;
  v_params := jsonb_set(v_params, '{unmirrored}', (
    select coalesce(jsonb_agg(x.value ->> 'key'), '[]'::jsonb)
    from jsonb_array_elements(v_draft.ratios) as x(value)
    where (x.value ->> 'adjustable')::boolean and coalesce(x.value ->> 'group', '') <> 'weights'
  ));
  update distribution_policy_versions set status = 'superseded' where guild_id = v_guild and status = 'approved';
  update distribution_policy_versions set status = 'approved', approved_by = p_actor, approved_at = now(), params = v_params
   where id = v_draft.id;
  insert into guild_policies (guild_id, split_method, params)
  values (v_guild, v_draft.method, v_params)
  on conflict (guild_id) do update set split_method = excluded.split_method, params = excluded.params;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'ratio_applied', 'distribution_policy',
          'v' || v_draft.version || case when v_draft.created_by = p_actor then ' own draft' else ' draft by another operator' end);
  return v_draft.version;
end;
$$;

revoke all on function guildops_v07.apply_ratio_draft(text, uuid, bigint) from public, anon, authenticated;
grant execute on function guildops_v07.apply_ratio_draft(text, uuid, bigint) to guildops_app;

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
