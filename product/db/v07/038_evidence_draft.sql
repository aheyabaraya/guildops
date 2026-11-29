-- 038: a nomination of the cells a formula number came from (A's POST /rates/evidence, stream A PR #40). A person names
-- the total and distribute cells; the draft keeps the request (`evidence`) and the cut row it would add. The other approver's
-- approval runs the same approval flow as a ratio change: the work server adopts the nomination first (POST /rates/evidence
-- with approved_by), then lifts the derived numbers and applies the ratios, and only then does the store record the approval.
-- Same function names (create or replace). Not applied remotely.

alter table guildops_v07.distribution_policy_versions add column if not exists evidence jsonb;
alter table guildops_v07.distribution_policy_versions drop constraint if exists distribution_policy_versions_evidence_object;
alter table guildops_v07.distribution_policy_versions add constraint distribution_policy_versions_evidence_object
  check (evidence is null or jsonb_typeof(evidence) = 'object');

-- Operator proposes a nomination. p_ratio is the cut row the adoption would add (key, group cut, pct, source). The
-- ratio rows of the current approved version are kept as they are; only the new row is appended.
create or replace function guildops_v07.propose_evidence_draft(
  p_guild text,
  p_actor uuid,
  p_note text,
  p_ratio jsonb,
  p_evidence jsonb
) returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_base distribution_policy_versions%rowtype;
  v_version integer;
  v_id bigint;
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
  if jsonb_typeof(p_ratio) <> 'object' or p_ratio ->> 'group' <> 'cut' or p_ratio ->> 'key' is null then
    raise exception 'bad_evidence';
  end if;
  -- A cut this guild already has (the same key, a cut row) is shared: no new row, the groups just read it.
  -- A different cut under a key that exists is refused.
  if exists (select 1 from jsonb_array_elements(v_base.ratios) b where b.value ->> 'key' = p_ratio ->> 'key') then
    if not exists (select 1 from jsonb_array_elements(v_base.ratios) b
                   where b.value ->> 'key' = p_ratio ->> 'key' and b.value ->> 'group' = 'cut'
                     and (b.value ->> 'value')::numeric = (p_ratio ->> 'value')::numeric) then
      raise exception 'bad_evidence';
    end if;
  end if;
  select coalesce(max(d.version), 0) + 1 into v_version from distribution_policy_versions d where d.guild_id = v_guild;
  insert into distribution_policy_versions (guild_id, version, method, origin, params, ratios, text_conflicts, unresolved, status, note, created_by, evidence)
  values (v_guild, v_version, v_base.method, v_base.origin, v_base.params,
          case when exists (select 1 from jsonb_array_elements(v_base.ratios) b where b.value ->> 'key' = p_ratio ->> 'key')
               then v_base.ratios else v_base.ratios || jsonb_build_array(p_ratio) end,
          v_base.text_conflicts, v_base.unresolved, 'draft', coalesce(p_note, ''), p_actor, p_evidence)
  returning id into v_id;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'ratio_evidence_proposed', 'distribution_policy', 'v' || v_version);
  return v_id;
end;
$$;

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
  v_out := jsonb_build_object(
    'approved', (select jsonb_build_object(
        'version', d.version, 'method', d.method, 'origin', d.origin, 'params', d.params,
        'approved_at', d.approved_at, 'note', d.note,
        'ratios', (select coalesce(jsonb_agg(
            case when v_role in ('operator', 'approver') then r.value
                 else r.value - 'source' end order by r.ordinality), '[]'::jsonb)
          from jsonb_array_elements(d.ratios) with ordinality as r(value, ordinality)),
        'text_conflicts', case when v_role in ('operator', 'approver') then d.text_conflicts else '[]'::jsonb end,
        'unresolved', d.unresolved,
        'remainder', jsonb_build_object('to', 'guild'))
      from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'approved'),
    'draft', case when v_role in ('operator', 'approver') then (
        select jsonb_build_object('id', d.id, 'version', d.version, 'note', d.note,
          'created_by_me', d.created_by = p_actor, 'created_by', d.created_by, 'evidence', d.evidence, 'ratios', d.ratios)
        from distribution_policy_versions d where d.guild_id = v_guild and d.status = 'draft') end,
    'sheet_default', case when v_role in ('operator', 'approver') then (
        select jsonb_build_object('version', d.version, 'ratios', d.ratios)
        from distribution_policy_versions d where d.guild_id = v_guild and d.origin = 'sheet'
        order by d.version limit 1) end,
    'history', case when v_role in ('operator', 'approver') then coalesce((
        select jsonb_agg(jsonb_build_object('version', d.version, 'method', d.method, 'origin', d.origin, 'status', d.status,
                           'adjusted', d.version > (select min(x.version) from distribution_policy_versions x
                                                    where x.guild_id = v_guild and x.origin = 'sheet'),
                           'approved_by', (select u.display_name from users u where u.id = d.approved_by),
                           'approved_at', d.approved_at)
                         order by d.version desc)
        from distribution_policy_versions d where d.guild_id = v_guild), '[]'::jsonb) end);
  return v_out;
end;
$$;

revoke all on function guildops_v07.distribution_policy_read(text, uuid) from public, anon, authenticated;
grant execute on function guildops_v07.distribution_policy_read(text, uuid) to guildops_app;
