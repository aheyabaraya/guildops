-- 040: every guild can start a distribution ratio draft (QA 2026-11-30, walkthrough run 2 step 7, run 3 item 4).
-- Before: propose_distribution_version (029b/035) refused with no_policy unless an approved version already existed,
-- and nothing in the app ever wrote the first version (only seeds did), so no guild could start a draft.
-- Now propose_ratio_draft starts from what the guild has:
--   1) an approved sheet version -> adjust it (same rules as 035: adjustable weights 0..100 summing to 100,
--      multipliers any integer >= 0, a cut 0..99, a derived rate refused);
--   2) no approved sheet version, but the work server's sheet policy (GET /policy, read by the app server, never
--      by the browser) has adjustable rows -> the first sheet draft, starting from the sheet values (kept as sheet_pct);
--   3) otherwise (no sheet ratios) -> a template draft from the guild's default method: equal_split or combat_power
--      (no ratio to adjust), or participation/power weights w1 + w2 summing to 100 (method sheet_formula, origin
--      template, the shape of ax-agent/pipeline/policy.py template_policy).
-- An operator drafts; a different approver approves (approve_distribution_version, 035, unchanged); the approval
-- mirrors method and params into guild_policies, which the next reward draft reads as its default method.
-- split_template_weights computes a reward split from an approved template weights version (the hand-off for the
-- reward path, which this migration does not change). distribution_policy_read adds the draft's method/origin, the
-- basis and the reward default. 029b/035/037 functions stay as they were. Not applied remotely.

create or replace function guildops_v07.propose_ratio_draft(
  p_guild text,
  p_actor uuid,
  p_note text,
  p_method text,
  p_ratios jsonb,
  p_sheet jsonb
) returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_base distribution_policy_versions%rowtype;
  v_origin text;
  v_method text;
  v_params jsonb;
  v_doc jsonb;
  v_text jsonb := '[]'::jsonb;
  v_unres jsonb := '[]'::jsonb;
  v_ratios jsonb := coalesce(p_ratios, '[]'::jsonb);
  v_total integer := 0;
  v_weight_rows integer := 0;
  v_row jsonb;
  v_pct integer;
  v_w1 integer;
  v_w2 integer;
  v_version integer;
  v_id bigint;
  r record;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_actor and m.role = 'operator') then
    raise exception 'not_operator';
  end if;
  if exists (select 1 from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'draft') then
    raise exception 'draft_exists';
  end if;
  if jsonb_typeof(v_ratios) <> 'array' then
    raise exception 'ratios_missing';
  end if;
  -- One entry per key, each a whole number.
  if (select count(*) from jsonb_array_elements(v_ratios) x) <> (select count(distinct x.value ->> 'key') from jsonb_array_elements(v_ratios) x) then
    raise exception 'duplicate_key';
  end if;
  for r in select x.value as e from jsonb_array_elements(v_ratios) as x(value) loop
    if jsonb_typeof(r.e) <> 'object' or jsonb_typeof(r.e -> 'key') <> 'string' or jsonb_typeof(r.e -> 'pct') is distinct from 'number' then
      raise exception 'bad_percent';
    end if;
    if (r.e ->> 'pct')::numeric <> trunc((r.e ->> 'pct')::numeric) or (r.e ->> 'pct')::numeric < 0 then
      raise exception 'bad_percent';
    end if;
  end loop;

  select * into v_base from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'approved';
  if v_base.id is not null and v_base.origin = 'sheet' then
    v_origin := 'sheet';
    v_method := v_base.method;
    v_params := v_base.params;
    v_doc := v_base.ratios;
    v_text := v_base.text_conflicts;
    v_unres := v_base.unresolved;
  elsif jsonb_typeof(p_sheet) = 'object' and jsonb_typeof(p_sheet -> 'ratios') = 'array'
        and exists (select 1 from jsonb_array_elements(p_sheet -> 'ratios') x
                    where jsonb_typeof(x.value) = 'object' and coalesce((x.value ->> 'adjustable')::boolean, false)) then
    if exists (select 1 from jsonb_array_elements(p_sheet -> 'ratios') x
               where jsonb_typeof(x.value) <> 'object' or jsonb_typeof(x.value -> 'key') <> 'string') then
      raise exception 'bad_sheet';
    end if;
    v_origin := 'sheet';
    v_method := coalesce(nullif(p_sheet ->> 'method', ''), 'sheet_formula');
    if v_method not in ('equal_split', 'combat_power', 'sheet_formula', 'custom') then
      raise exception 'method_unknown';
    end if;
    v_params := case when jsonb_typeof(p_sheet -> 'params') = 'object' then p_sheet -> 'params' else '{}'::jsonb end;
    -- The sheet's own value of each row is kept as sheet_pct, so the sheet default stays readable after the change.
    select coalesce(jsonb_agg(x.value || jsonb_build_object('sheet_pct', x.value -> 'pct') order by x.ordinality), '[]'::jsonb)
      into v_doc
    from jsonb_array_elements(p_sheet -> 'ratios') with ordinality as x(value, ordinality);
    v_text := case when jsonb_typeof(p_sheet -> 'text_conflicts') = 'array' then p_sheet -> 'text_conflicts' else '[]'::jsonb end;
    v_unres := case when jsonb_typeof(p_sheet -> 'unresolved') = 'array' then p_sheet -> 'unresolved' else '[]'::jsonb end;
  else
    v_origin := 'template';
  end if;

  if v_origin = 'sheet' then
    -- The sheet decides the method; the draft adjusts its ratios only.
    if nullif(p_method, '') is not null and p_method <> v_method then
      raise exception 'method_fixed_by_sheet';
    end if;
    if jsonb_array_length(v_ratios) = 0 then
      raise exception 'ratios_missing';
    end if;
    for r in select x.value as e from jsonb_array_elements(v_ratios) as x(value) loop
      v_pct := (r.e ->> 'pct')::int;
      select b.value into v_row from jsonb_array_elements(v_doc) b where b.value ->> 'key' = r.e ->> 'key' limit 1;
      if v_row is null or not coalesce((v_row ->> 'adjustable')::boolean, false) then
        raise exception 'not_adjustable';
      end if;
      if coalesce(v_row ->> 'derived_by', '') <> '' then
        raise exception 'derived_rate';
      end if;
      -- A row without a group is a weight (the v0.1 contract shape had weights only).
      if coalesce(v_row ->> 'group', 'weights') = 'weights' then
        if v_pct > 100 then
          raise exception 'bad_percent';
        end if;
        v_total := v_total + v_pct;
        v_weight_rows := v_weight_rows + 1;
      elsif v_row ->> 'group' = 'cut' and v_pct >= 100 then
        raise exception 'bad_percent';
      end if;
      v_row := null;
    end loop;
    -- All adjustable weights must be given, and they must sum to exactly 100.
    if v_weight_rows <> (select count(*) from jsonb_array_elements(v_doc) b
                         where coalesce((b.value ->> 'adjustable')::boolean, false) and coalesce(b.value ->> 'group', 'weights') = 'weights'
                           and coalesce(b.value ->> 'derived_by', '') = '') then
      raise exception 'ratios_missing';
    end if;
    if v_weight_rows > 0 and v_total <> 100 then
      raise exception 'pct_not_100';
    end if;
    select coalesce(jsonb_agg(
      case when x.value is not null
        then jsonb_set(jsonb_set(b.value, '{pct}', x.value -> 'pct'), '{value}', to_jsonb(round((x.value ->> 'pct')::numeric / 100, 6)))
        else b.value end
      order by b.ordinality), '[]'::jsonb) into v_doc
    from jsonb_array_elements(v_doc) with ordinality as b(value, ordinality)
    left join lateral (select y.value from jsonb_array_elements(v_ratios) y where y.value ->> 'key' = b.value ->> 'key' limit 1) x on true;
  else
    -- No sheet ratios: the guild's default method. custom (기타 %) is a per-record list, never a guild ratio.
    v_method := coalesce(nullif(p_method, ''), 'equal_split');
    if v_method not in ('equal_split', 'combat_power', 'sheet_formula') then
      raise exception 'method_unknown';
    end if;
    if v_method in ('equal_split', 'combat_power') then
      if jsonb_array_length(v_ratios) > 0 then
        raise exception 'not_adjustable';
      end if;
      v_doc := '[]'::jsonb;
      v_params := '{}'::jsonb;
    else
      for r in select x.value as e from jsonb_array_elements(v_ratios) as x(value) loop
        v_pct := (r.e ->> 'pct')::int;
        if v_pct > 100 then
          raise exception 'bad_percent';
        end if;
        if r.e ->> 'key' = 'w1' then
          v_w1 := v_pct;
        elsif r.e ->> 'key' = 'w2' then
          v_w2 := v_pct;
        else
          raise exception 'not_adjustable';
        end if;
      end loop;
      if v_w1 is null or v_w2 is null then
        raise exception 'ratios_missing';
      end if;
      if v_w1 + v_w2 <> 100 then
        raise exception 'pct_not_100';
      end if;
      v_doc := jsonb_build_array(
        jsonb_build_object('key', 'w1', 'role', 'participation', 'group', 'weights', 'label', '참여 비율',
          'value', round(v_w1::numeric / 100, 6), 'pct', v_w1, 'adjustable', true,
          'source', jsonb_build_object('kind', 'template', 'tab_index', null, 'cell', null)),
        jsonb_build_object('key', 'w2', 'role', 'power', 'group', 'weights', 'label', '전투력 비율',
          'value', round(v_w2::numeric / 100, 6), 'pct', v_w2, 'adjustable', true,
          'source', jsonb_build_object('kind', 'template', 'tab_index', null, 'cell', null)));
      v_params := jsonb_build_object('w_participation', round(v_w1::numeric / 100, 6), 'w_power', round(v_w2::numeric / 100, 6));
    end if;
  end if;

  select coalesce(max(d.version), 0) + 1 into v_version from distribution_policy_versions d where d.guild_id = v_guild;
  insert into distribution_policy_versions (guild_id, version, method, origin, params, ratios, text_conflicts, unresolved, status, note, created_by)
  values (v_guild, v_version, v_method, v_origin, v_params, v_doc, v_text, v_unres, 'draft', left(coalesce(p_note, ''), 200), p_actor)
  returning id into v_id;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'ratio_proposed', 'distribution_policy', 'v' || v_version || ' ' || v_origin || ' ' || v_method);
  return v_id;
end;
$$;

-- A reward split from the approved template weights (participation w1, power w2). Every present member has
-- participation 1; power is the member's latest snapshot. split_sheet_formula (007) gives the shares and the guild
-- residue. Refuses unless the approved version is a template weights version. Staff only. The reward path
-- (recordAttendance -> create_split_draft) does not call this yet: see the 040 hand-off in the PR.
create or replace function guildops_v07.split_template_weights(p_guild text, p_event_id uuid, p_budget bigint)
returns table (member_id uuid, member_share bigint, guild_remainder bigint)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_actor uuid;
  v_ver distribution_policy_versions%rowtype;
  v_ids uuid[];
  v_rows jsonb := '[]'::jsonb;
  v_i int;
  v_pval bigint;
begin
  v_actor := nullif(current_setting('app.user_id', true), '')::uuid;
  v_guild := guild_uuid(p_guild);
  if v_actor is null or not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = v_actor and m.role in ('operator', 'approver')) then
    raise exception 'not_staff';
  end if;
  select * into v_ver from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'approved';
  if v_ver.id is null or v_ver.origin <> 'template' or v_ver.method <> 'sheet_formula' then
    raise exception 'not_template_weights';
  end if;
  if not exists (select 1 from events e where e.id = p_event_id and e.guild_id = v_guild) then
    raise exception 'event_missing';
  end if;
  select coalesce(array_agg(p.character_id order by p.character_id), array[]::uuid[]) into v_ids
  from participations p where p.event_id = p_event_id and p.status = 'present';
  if coalesce(array_length(v_ids, 1), 0) = 0 then
    raise exception 'participants_required';
  end if;
  for v_i in 1 .. array_length(v_ids, 1) loop
    select s.value into v_pval from combat_power_snapshots s
    where s.character_id = v_ids[v_i] and s.guild_id = v_guild
    order by s.measured_at desc, s.id desc limit 1;
    v_rows := v_rows || jsonb_build_array(jsonb_build_object('character_id', v_ids[v_i], 'participation', 1, 'power', v_pval));
    v_pval := null;
  end loop;
  return query
    select v_ids[s.idx], s.share_minor, s.remainder_minor
    from split_sheet_formula(p_budget, v_ver.params, v_rows) s
    order by s.idx;
end;
$$;

-- Read (037 plus): the draft's method, origin and params; the basis of the approved version (sheet | template | none);
-- and the reward default the next draft starts from (guild_policies). Members still see the approved version only.
create or replace function guildops_v07.distribution_policy_read(p_guild text, p_actor uuid)
returns jsonb
language plpgsql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_staff boolean;
  v_out jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null then
    return null;
  end if;
  v_staff := v_role in ('operator', 'approver');
  v_out := jsonb_build_object(
    'approved', (select jsonb_build_object(
        'version', d.version, 'method', d.method, 'origin', d.origin, 'params', d.params,
        'approved_at', d.approved_at, 'note', d.note,
        'ratios', (select coalesce(jsonb_agg(
            case when v_staff then r.value else r.value - 'source' - 'sheet_pct' end order by r.ordinality), '[]'::jsonb)
          from jsonb_array_elements(d.ratios) with ordinality as r(value, ordinality)),
        'text_conflicts', case when v_staff then d.text_conflicts else '[]'::jsonb end,
        'unresolved', d.unresolved,
        'remainder', jsonb_build_object('to', 'guild'))
      from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'approved'),
    'basis', coalesce((select d.origin from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'approved'), 'none'),
    'draft', case when v_staff then (
        select jsonb_build_object('id', d.id, 'version', d.version, 'note', d.note, 'method', d.method, 'origin', d.origin,
          'params', d.params, 'created_by_me', d.created_by = p_actor, 'created_by', d.created_by, 'ratios', d.ratios)
        from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'draft') end,
    -- The sheet default is the sheet's own value (sheet_pct when the first sheet version was itself an adjustment).
    'sheet_default', case when v_staff then (
        select jsonb_build_object('version', d.version, 'ratios', (
            select coalesce(jsonb_agg(
                case when r.value ? 'sheet_pct' then jsonb_set(r.value, '{pct}', r.value -> 'sheet_pct') - 'sheet_pct' else r.value end
                order by r.ordinality), '[]'::jsonb)
            from jsonb_array_elements(d.ratios) with ordinality as r(value, ordinality)))
        from distribution_policy_versions d where d.guild_id = v_guild and d.origin = 'sheet'
        order by d.version limit 1) end,
    'split_default', case when v_staff then coalesce((
        select jsonb_build_object('method', gp.split_method, 'params', gp.params)
        from guild_policies gp where gp.guild_id = v_guild), jsonb_build_object('method', 'equal_split', 'params', '{}'::jsonb)) end,
    'history', case when v_staff then coalesce((
        select jsonb_agg(jsonb_build_object('version', d.version, 'method', d.method, 'origin', d.origin, 'status', d.status,
                           'adjusted', d.version > (select min(x.version) from distribution_policy_versions x
                                                    where x.guild_id = v_guild and x.origin = 'sheet')
                                       or (d.origin = 'sheet' and exists (
                                           select 1 from jsonb_array_elements(d.ratios) q
                                           where q.value ? 'sheet_pct' and q.value -> 'sheet_pct' is distinct from q.value -> 'pct')),
                           'approved_by', (select u.display_name from users u where u.id = d.approved_by),
                           'approved_at', d.approved_at)
                         order by d.version desc)
        from distribution_policy_versions d where d.guild_id = v_guild), '[]'::jsonb) end);
  return v_out;
end;
$$;

revoke all on function guildops_v07.propose_ratio_draft(text, uuid, text, text, jsonb, jsonb) from public, anon, authenticated;
revoke all on function guildops_v07.split_template_weights(text, uuid, bigint) from public, anon, authenticated;
revoke all on function guildops_v07.distribution_policy_read(text, uuid) from public, anon, authenticated;
grant execute on function guildops_v07.propose_ratio_draft(text, uuid, text, text, jsonb, jsonb) to guildops_app;
grant execute on function guildops_v07.split_template_weights(text, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.distribution_policy_read(text, uuid) to guildops_app;
