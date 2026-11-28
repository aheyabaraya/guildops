-- 029b: distribution policy versions (B ratio), shaped by A's distribution-policy contract (v0.1 proposal).
-- A's policy document is the source of the ratio rows (key, label, pct, adjustable). B keeps the
-- approval record: the operator proposes adjustments, a different approver approves, and only then
-- does the work server apply them (POST /policy/apply, called by the app, never by SQL).
-- A does not touch SQL. B mirrors guild_policies.split_method and params on approval.
-- Rules: only adjustable ratios change, each 0..100 integer; the pct-bearing rows must sum to 100;
-- the rounding remainder stays with the guild (remainder to guild, D16/D72 scope is distribution only).
-- for guildops_v07 on project ax-guildops only. Idempotent. Not applied remotely (min confirms first).
-- Numbered 029b on purpose: stream A reserved 030–039.

create table if not exists guildops_v07.distribution_policy_versions (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  version integer not null check (version >= 1),
  method text not null check (method in ('equal_split', 'combat_power', 'sheet_formula', 'custom')),
  origin text not null check (origin in ('sheet', 'template')),
  params jsonb not null default '{}'::jsonb,
  ratios jsonb not null check (jsonb_typeof(ratios) = 'array'),
  text_conflicts jsonb not null default '[]'::jsonb,
  unresolved jsonb not null default '[]'::jsonb,
  status text not null check (status in ('draft', 'approved', 'superseded')),
  note text not null default '' check (char_length(note) <= 200),
  created_by uuid not null references guildops_v07.users(id),
  created_at timestamptz not null default now(),
  approved_by uuid references guildops_v07.users(id),
  approved_at timestamptz,
  unique (guild_id, id),
  unique (guild_id, version),
  check (approved_by is null or approved_by <> created_by),
  -- A draft has no approver; an approved or superseded version keeps who approved it and when.
  check (status = 'draft' and approved_by is null and approved_at is null
         or status in ('approved', 'superseded') and approved_by is not null and approved_at is not null)
);

create unique index if not exists distribution_policy_versions_one_draft
  on guildops_v07.distribution_policy_versions (guild_id) where status = 'draft';
create unique index if not exists distribution_policy_versions_one_approved
  on guildops_v07.distribution_policy_versions (guild_id) where status = 'approved';

alter table guildops_v07.distribution_policy_versions enable row level security;
revoke all on table guildops_v07.distribution_policy_versions from public, anon, authenticated;

drop policy if exists no_direct_rows on guildops_v07.distribution_policy_versions;
create policy no_direct_rows on guildops_v07.distribution_policy_versions for all to guildops_app using (false) with check (false);

-- Operator proposes a draft. p_ratios: [{key, pct}] for adjustable keys only. The sum of pct-bearing
-- rows (proposed adjustable + current fixed rows) must be exactly 100.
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
    if (r.e ->> 'pct')::numeric <> v_pct or v_pct < 0 or v_pct > 100 then
      raise exception 'bad_percent';
    end if;
    select count(*) into v_found
    from jsonb_array_elements(v_base.ratios) b
    where b.value ->> 'key' = r.e ->> 'key' and (b.value ->> 'adjustable')::boolean;
    if v_found = 0 then
      raise exception 'not_adjustable';
    end if;
    v_total := v_total + v_pct;
  end loop;
  -- A's rule: the adjustable pct sum is exactly 100. Fixed rows (formula literals) are not counted.
  if v_total <> 100 then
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

-- Approver approves the draft after the work server applied it (the app calls the server first).
-- Not the proposer. The previous approved version is kept as superseded.
create or replace function guildops_v07.approve_distribution_version(p_guild text, p_actor uuid, p_policy bigint)
returns integer
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_draft distribution_policy_versions%rowtype;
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
  update distribution_policy_versions set status = 'superseded' where guild_id = v_guild and status = 'approved';
  update distribution_policy_versions set status = 'approved', approved_by = p_actor, approved_at = now() where id = v_draft.id;
  insert into guild_policies (guild_id, split_method, params)
  values (v_guild, v_draft.method, v_draft.params)
  on conflict (guild_id) do update set split_method = excluded.split_method, params = excluded.params;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'ratio_approved', 'distribution_policy', 'v' || v_draft.version);
  return v_draft.version;
end;
$$;

-- Read. Members see the approved version without source cells. Staff also see source cells, the draft
-- and the history.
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
          'created_by_me', d.created_by = p_actor, 'ratios', d.ratios)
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

revoke all on function guildops_v07.propose_distribution_version(text, uuid, text, jsonb) from public, anon, authenticated;
revoke all on function guildops_v07.approve_distribution_version(text, uuid, bigint) from public, anon, authenticated;
revoke all on function guildops_v07.distribution_policy_read(text, uuid) from public, anon, authenticated;
grant execute on function guildops_v07.propose_distribution_version(text, uuid, text, jsonb) to guildops_app;
grant execute on function guildops_v07.approve_distribution_version(text, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.distribution_policy_read(text, uuid) to guildops_app;
