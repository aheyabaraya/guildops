-- 037: the draft carries who made it (created_by, a user id), so the approval can name the proposer when it asks the
-- work server to lift the numbers a derived ratio needs (POST /policy/lift actor = proposer, approved_by = approver).
-- Same function as 029b, with one key added to the draft. Nothing else changes. Not applied remotely.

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
          'created_by_me', d.created_by = p_actor, 'created_by', d.created_by, 'ratios', d.ratios)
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
