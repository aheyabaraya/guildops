-- 035: approved ratio shapes (A's ratio cases, PR #35). Three changes, all in SQL:
-- 1) propose: the sum-100 rule and the 0..100 cap apply to weights only; multipliers (group factors) are pct = value * 100, any integer >= 0.
-- 2) approve: params.unmirrored lists the adjustable non-weight keys (lifted multipliers).
-- 3) create_split_draft (sheet_formula): refuses with ratio_needs_calc when unmirrored is not empty, instead of splitting with the weights alone.
-- Same function names (create or replace). Not applied remotely.

create or replace function guildops_v07.propose_distribution_version(
  p_guild text,
  p_actor uuid,
  p_note text,
  p_ratios jsonb
) returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_base distribution_policy_versions%rowtype;
  v_total integer := 0;
  v_version integer;
  v_id bigint;
  v_doc jsonb;
  r record;
  v_pct integer;
  v_found integer;
  v_group text;
  v_weight_rows integer := 0;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_actor and m.role = 'operator') then
    raise exception 'not_operator';
  end if;
  select * into v_base from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'approved';
  if v_base.id is null then
    raise exception 'no_policy';
  end if;
  if exists (select 1 from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'draft') then
    raise exception 'draft_exists';
  end if;
  if jsonb_typeof(p_ratios) <> 'array' or jsonb_array_length(p_ratios) = 0 then
    raise exception 'ratios_missing';
  end if;
  for r in select value as e from jsonb_array_elements(p_ratios) as x(value) loop
    if jsonb_typeof(r.e -> 'pct') <> 'number' then
      raise exception 'bad_percent';
    end if;
    v_pct := (r.e ->> 'pct')::numeric::int;
    if (r.e ->> 'pct')::numeric <> v_pct or v_pct < 0 then
      raise exception 'bad_percent';
    end if;
    select count(*) into v_found
    from jsonb_array_elements(v_base.ratios) b
    where b.value ->> 'key' = r.e ->> 'key' and (b.value ->> 'adjustable')::boolean;
    if v_found = 0 then
      raise exception 'not_adjustable';
    end if;
    select b.value ->> 'group' into v_group from jsonb_array_elements(v_base.ratios) b where b.value ->> 'key' = r.e ->> 'key' limit 1;
    if v_group = 'weights' then
      if v_pct > 100 then
        raise exception 'bad_percent';
      end if;
      v_total := v_total + v_pct;
      v_weight_rows := v_weight_rows + 1;
    end if;
    -- 035: multipliers (group factors) are not a sum-100 group; pct = value * 100, any integer >= 0.
  end loop;
  -- A's rule: the adjustable WEIGHT pct sum is exactly 100 (weights only; multipliers are not counted).
  if v_weight_rows > 0 and v_total <> 100 then
    raise exception 'pct_not_100';
  end if;
  -- The document: the current ratios with the proposed pct written in.
  select coalesce(jsonb_agg(
    case when (b.value ->> 'adjustable')::boolean and exists (
      select 1 from jsonb_array_elements(p_ratios) as x(value) where x.value ->> 'key' = b.value ->> 'key')
    then jsonb_set(jsonb_set(b.value, '{pct}', (select x.value -> 'pct' from jsonb_array_elements(p_ratios) as x(value) where x.value ->> 'key' = b.value ->> 'key')),
                   '{value}', to_jsonb(round(((select x.value ->> 'pct' from jsonb_array_elements(p_ratios) as x(value) where x.value ->> 'key' = b.value ->> 'key')::numeric / 100), 6)))
    else b.value end
    order by b.ordinality), '[]'::jsonb) into v_doc
  from jsonb_array_elements(v_base.ratios) with ordinality as b(value, ordinality);
  select coalesce(max(d.version), 0) + 1 into v_version from distribution_policy_versions d where d.guild_id = v_guild;
  insert into distribution_policy_versions (guild_id, version, method, origin, params, ratios, text_conflicts, unresolved, status, note, created_by)
  values (v_guild, v_version, v_base.method, v_base.origin, v_base.params, v_doc, v_base.text_conflicts, v_base.unresolved,
          'draft', coalesce(p_note, ''), p_actor)
  returning id into v_id;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'ratio_proposed', 'distribution_policy', 'v' || v_version);
  return v_id;
end;
$$;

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
  -- 035: adjustable keys that are not weights (lifted multipliers) cannot be split in SQL; the sheet split refuses them.
  v_params := jsonb_set(v_params, '{unmirrored}', (
    select coalesce(jsonb_agg(x.value ->> 'key'), '[]'::jsonb)
    from jsonb_array_elements(v_draft.ratios) as x(value)
    where (x.value ->> 'adjustable')::boolean and coalesce(x.value ->> 'group', '') <> 'weights'
  ));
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
    if v_params = '{}'::jsonb then
      v_formula := coalesce(
        (select gp.params from guild_policies gp where gp.guild_id = v_guild),
        '{}'::jsonb
      );
    elsif v_params ? 'params' then
      v_formula := v_params->'params';
    else
      v_formula := v_params;
    end if;
    v_params := v_formula;
    -- 035: an approved multiplier the SQL split cannot apply (lifted factor). Refuse; never split with the weights alone.
    if jsonb_typeof(v_formula -> 'unmirrored') = 'array' and jsonb_array_length(v_formula -> 'unmirrored') > 0 then
      raise exception 'ratio_needs_calc';
    end if;
    for v_i in 1 .. v_n loop
      v_pval := null;
      select s.value into v_pval
      from combat_power_snapshots s
      where s.character_id = v_ids[v_i] and s.guild_id = v_guild
      order by s.measured_at desc, s.id desc
      limit 1;
      v_rows := v_rows || jsonb_build_array(
        jsonb_build_object(
          'character_id', v_ids[v_i],
          'participation', 1,
          'power', v_pval
        )
      );
    end loop;
    select array_agg(s.share_minor order by s.idx), max(s.remainder_minor)
      into v_shares, v_rem
    from split_sheet_formula(p_budget, v_formula, v_rows) s;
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
