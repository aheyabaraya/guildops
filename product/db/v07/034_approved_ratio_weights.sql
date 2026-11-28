-- 034: approved ratios reach the sheet_formula split (found 2026-11-28, ratio trace).
-- Before: propose copied the base version's params, approve mirrored them into guild_policies unchanged,
-- so an approved 70/30 never changed split_sheet_formula (it kept 50/50).
-- Now the approved ratio rows (role power / participation, value 0..1) are written into params
-- (w_power, w_participation) on the approved version and in guild_policies. Same function name (create or replace).

create or replace function guildops_v07.approve_distribution_version(p_guild text, p_actor uuid, p_policy bigint)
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
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_actor and m.role = 'approver') then
    raise exception 'not_approver';
  end if;
  select * into v_draft from distribution_policy_versions d where d.guild_id = v_guild and d.id = p_policy for update;
  if v_draft.id is null or v_draft.status <> 'draft' then
    raise exception 'not_a_draft';
  end if;
  if v_draft.created_by = p_actor then
    raise exception 'approver_must_differ';
  end if;
  -- 034: the approved ratios become the weights the sheet_formula split reads (w_power, w_participation).
  -- The draft's params were copied from the base version; before 034 they were never updated.
  v_params := coalesce(v_draft.params, '{}'::jsonb);
  select (x.value ->> 'value')::numeric into v_wpow from jsonb_array_elements(v_draft.ratios) as x(value)
    where x.value ->> 'role' = 'power' and x.value ->> 'value' is not null limit 1;
  select (x.value ->> 'value')::numeric into v_wpart from jsonb_array_elements(v_draft.ratios) as x(value)
    where x.value ->> 'role' = 'participation' and x.value ->> 'value' is not null limit 1;
  if v_wpow is not null then v_params := jsonb_set(v_params, '{w_power}', to_jsonb(v_wpow)); end if;
  if v_wpart is not null then v_params := jsonb_set(v_params, '{w_participation}', to_jsonb(v_wpart)); end if;
  update distribution_policy_versions set status = 'superseded' where guild_id = v_guild and status = 'approved';
  update distribution_policy_versions set status = 'approved', approved_by = p_actor, approved_at = now(), params = v_params where id = v_draft.id;
  insert into guild_policies (guild_id, split_method, params)
  values (v_guild, v_draft.method, v_params)
  on conflict (guild_id) do update set split_method = excluded.split_method, params = excluded.params;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'ratio_approved', 'distribution_policy', 'v' || v_draft.version);
  return v_draft.version;
end;
$$;
