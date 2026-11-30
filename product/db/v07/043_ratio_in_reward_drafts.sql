-- 043: an approved 참여·전투력 ratio drives reward drafts (QA 2026-11-30 run 4, G3) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent (create or replace, constraint swapped by name). Earlier files stay as applied.
--
-- Before: a guild approved 참여 60% / 전투력 40% (041, origin template, method sheet_formula) and the screen said
-- "지금 적용 중", but nothing in the reward path read it: create_split_draft refuses sheet_formula (036, engine only)
-- and split_template_weights (041) was a hand-off no one called. The next reward draft was still 엔빵.
--
-- Proposed rule (not adopted; wiki/findings.md 2026-11-30 G3, min decides):
--   * The approved ratio applies only to the method 참여·전투력 비율 (reward method id ratio_weights in the app),
--     which exists only while the approved version is a template weights version. 엔빵, 전투력 and 기타 % never read
--     it; 시트 공식 stays the calc engine's (036).
--   * The weights are shares of the pot: 참여 w1% is split equally among the present members, 전투력 w2% by each
--     present member's latest combat power. share_i = floor(B x (w1 x P + w2 x n x p_i) / (100 x n x P)), where n is
--     the number of present members, p_i a member's latest power and P their sum. What does not divide is the guild
--     remainder (a remainder line), never a member's.
--   * The draft takes the version approved when it is made (a new draft, or a roster save that remakes it) and
--     records it: settlement_runs.params {source: ratio, ratio_version, ratio_policy_id, w_participation_pct,
--     w_power_pct}. Drafts already made and posted shares never change when a new version is approved.
--   * A present member without a combat power record (none, or 0) is never counted as 0: no draft is made, the
--     reward's terms wait on the event (040 reward_terms, method ratio_weights), and the answer names who is missing.
--     The next roster save after the power is added makes the draft; confirm_roster (040) refuses until then.
--
-- split_template_weights (041) now uses the same split, so there is one meaning of "참여 60 / 전투력 40".
-- settlement_run_basis gives the screens which method and ratio version made each run. Not applied remotely.

-- 040's terms may now also wait for a 참여·전투력 비율 draft.
alter table guildops_v07.events drop constraint if exists events_reward_terms_check;
alter table guildops_v07.events
  add constraint events_reward_terms_check check (
    reward_terms is null
    or (
      jsonb_typeof(reward_terms) = 'object'
      and reward_terms->>'method' in ('equal_split', 'combat_power', 'ratio_weights')
      and coalesce(reward_terms->>'budget_minor', '') ~ '^[0-9]{1,18}$'
    )
  );

-- The weighted split. Pure arithmetic on whole numbers (numeric div is exact): w1 + w2 = 100, both 0..100.
-- A power is required for every row only when w2 > 0; a null or 0 power is missing_power, never 0.
create or replace function guildops_v07.split_weighted_pools(
  p_budget bigint,
  p_w_participation integer,
  p_w_power integer,
  p_powers bigint[]
)
returns table (idx int, share_minor bigint, remainder_minor bigint)
language plpgsql
immutable
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_n int;
  v_i int;
  v_sum numeric := 0;
  v_den numeric;
  v_share bigint;
  v_shares bigint[] := '{}';
  v_rem bigint;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  if p_w_participation is null or p_w_power is null or p_w_participation < 0 or p_w_power < 0
     or p_w_participation + p_w_power <> 100 then
    raise exception 'pct_not_100';
  end if;
  v_n := coalesce(array_length(p_powers, 1), 0);
  if v_n = 0 then
    raise exception 'participants_required';
  end if;
  if p_w_power > 0 then
    for v_i in 1 .. v_n loop
      if p_powers[v_i] is null or p_powers[v_i] <= 0 then
        raise exception 'missing_power';
      end if;
      v_sum := v_sum + p_powers[v_i];
    end loop;
  else
    v_sum := 1; -- the power term is 0 for everyone; P only keeps the denominator whole
  end if;
  v_den := 100::numeric * v_n * v_sum;
  v_rem := p_budget;
  for v_i in 1 .. v_n loop
    v_share := div(
      p_budget::numeric * (p_w_participation::numeric * v_sum
        + p_w_power::numeric * v_n * coalesce(case when p_w_power > 0 then p_powers[v_i] end, 0)),
      v_den)::bigint;
    v_shares := v_shares || v_share;
    v_rem := v_rem - v_share;
  end loop;
  for v_i in 1 .. v_n loop
    idx := v_i;
    share_minor := v_shares[v_i];
    remainder_minor := v_rem;
    return next;
  end loop;
end;
$$;

-- The approved template weights of a guild, or null (any other approved version, or none).
create or replace function guildops_v07.approved_ratio_weights(p_guild uuid)
returns jsonb
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select jsonb_build_object(
    'policy_id', d.id,
    'version', d.version,
    'w_participation_pct', (select (x.value ->> 'pct')::int from jsonb_array_elements(d.ratios) x
                            where x.value ->> 'role' = 'participation' limit 1),
    'w_power_pct', (select (x.value ->> 'pct')::int from jsonb_array_elements(d.ratios) x
                    where x.value ->> 'role' = 'power' limit 1))
  from distribution_policy_versions d
  where d.guild_id = p_guild and d.status = 'approved' and d.origin = 'template' and d.method = 'sheet_formula'
  limit 1;
$$;

-- A reward draft split by the approved 참여·전투력 ratio. The operator of the event's guild makes it (the session
-- user). Returns {status: ok, run_id, ratio_version} or {status: unresolved, reason: missing_power, missing: [...]}
-- (no draft; the terms wait on the event). Refuses not_template_weights when the approved version is not one.
create or replace function guildops_v07.create_ratio_draft(
  p_event_id uuid,
  p_budget bigint,
  p_author uuid
)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_weights jsonb;
  v_w1 int;
  v_w2 int;
  v_ids uuid[];
  v_powers bigint[] := '{}';
  v_snap_ids bigint[] := '{}';
  v_missing jsonb := '[]'::jsonb;
  v_cid uuid;
  v_sid bigint;
  v_pval bigint;
  v_run uuid;
  v_rem bigint := 0;
  r record;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_author then
    raise exception 'author_mismatch';
  end if;
  select e.guild_id into v_guild from events e where e.id = p_event_id;
  if v_guild is null then
    raise exception 'event_missing';
  end if;
  if not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = p_author and m.role = 'operator') then
    raise exception 'not_operator';
  end if;
  v_weights := approved_ratio_weights(v_guild);
  v_w1 := (v_weights ->> 'w_participation_pct')::int;
  v_w2 := (v_weights ->> 'w_power_pct')::int;
  if v_weights is null or v_w1 is null or v_w2 is null then
    raise exception 'not_template_weights';
  end if;
  select coalesce(array_agg(p.character_id order by p.character_id), array[]::uuid[]) into v_ids
  from participations p where p.event_id = p_event_id and p.status = 'present';
  if coalesce(array_length(v_ids, 1), 0) = 0 then
    raise exception 'participants_required';
  end if;
  foreach v_cid in array v_ids loop
    v_sid := null;
    v_pval := null;
    select s.id, s.value into v_sid, v_pval
    from combat_power_snapshots s
    where s.character_id = v_cid and s.guild_id = v_guild
    order by s.measured_at desc, s.id desc
    limit 1;
    if v_w2 > 0 and (v_pval is null or v_pval <= 0) then
      v_missing := v_missing || jsonb_build_array(jsonb_build_object(
        'character_id', v_cid, 'name', (select c.name from characters c where c.id = v_cid)));
    end if;
    v_powers := v_powers || v_pval;
    if v_sid is not null then
      v_snap_ids := v_snap_ids || v_sid;
    end if;
  end loop;
  if jsonb_array_length(v_missing) > 0 then
    -- No draft and no 0 in its place: the reward waits on the event until the next roster save (040).
    update events
    set reward_terms = jsonb_build_object('method', 'ratio_weights', 'budget_minor', p_budget)
    where id = p_event_id;
    return jsonb_build_object('status', 'unresolved', 'reason', 'missing_power', 'missing', v_missing,
                              'ratio_version', (v_weights ->> 'version')::int);
  end if;

  insert into settlement_runs (
    guild_id, event_id, status, method, budget_minor, remainder_minor, created_by, params, power_snapshot_ids
  ) values (
    v_guild, p_event_id, 'draft', 'sheet_formula', p_budget, 0, p_author,
    jsonb_build_object('source', 'ratio', 'ratio_version', (v_weights ->> 'version')::int,
                       'ratio_policy_id', (v_weights ->> 'policy_id')::bigint,
                       'w_participation_pct', v_w1, 'w_power_pct', v_w2),
    v_snap_ids
  ) returning id into v_run;
  for r in select s.idx, s.share_minor, s.remainder_minor from split_weighted_pools(p_budget, v_w1, v_w2, v_powers) s order by s.idx loop
    insert into settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
    values (v_guild, v_run, v_ids[r.idx], r.share_minor, 'credit');
    v_rem := r.remainder_minor;
  end loop;
  update settlement_runs set remainder_minor = v_rem where id = v_run;
  insert into settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
  values (v_guild, v_run, null, v_rem, 'remainder');
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_author, 'ratio_draft', p_event_id::text, 'v' || (v_weights ->> 'version'));
  return jsonb_build_object('status', 'ok', 'run_id', v_run, 'ratio_version', (v_weights ->> 'version')::int);
end;
$$;

-- 041's hand-off now gives the same split as the reward draft (shares of the pot, not the sheet score).
create or replace function guildops_v07.split_template_weights(p_guild text, p_event_id uuid, p_budget bigint)
returns table (member_id uuid, member_share bigint, guild_remainder bigint)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_actor uuid;
  v_weights jsonb;
  v_ids uuid[];
  v_powers bigint[] := '{}';
  v_i int;
  v_pval bigint;
begin
  v_actor := nullif(current_setting('app.user_id', true), '')::uuid;
  v_guild := guild_uuid(p_guild);
  if v_actor is null or not exists (select 1 from memberships m where m.guild_id = v_guild and m.user_id = v_actor and m.role in ('operator', 'approver')) then
    raise exception 'not_staff';
  end if;
  v_weights := approved_ratio_weights(v_guild);
  if v_weights is null then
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
    v_pval := null;
    select s.value into v_pval from combat_power_snapshots s
    where s.character_id = v_ids[v_i] and s.guild_id = v_guild
    order by s.measured_at desc, s.id desc limit 1;
    v_powers := v_powers || v_pval;
  end loop;
  return query
    select v_ids[s.idx], s.share_minor, s.remainder_minor
    from split_weighted_pools(p_budget, (v_weights ->> 'w_participation_pct')::int, (v_weights ->> 'w_power_pct')::int, v_powers) s
    order by s.idx;
end;
$$;

-- Which method and ratio version made each run, for the screens (정산 내역, 반영 대기, 계산 결과).
-- Members get posted runs only (the settlement_runs RLS rule); staff get every run of the guild.
create or replace function guildops_v07.settlement_run_basis(p_guild text, p_actor uuid, p_runs uuid[])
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
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null then
    return '[]'::jsonb;
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object(
      'run_id', sr.id::text,
      'method', sr.method,
      'source', nullif(sr.params ->> 'source', ''),
      'ratio_version', (sr.params ->> 'ratio_version')::int,
      'w_participation_pct', (sr.params ->> 'w_participation_pct')::int,
      'w_power_pct', (sr.params ->> 'w_power_pct')::int))
    from settlement_runs sr
    where sr.guild_id = v_guild
      and sr.id = any(coalesce(p_runs, '{}'::uuid[]))
      and (sr.status = 'posted' or v_role in ('operator', 'approver'))
  ), '[]'::jsonb);
end;
$$;

revoke all on function guildops_v07.split_weighted_pools(bigint, integer, integer, bigint[]) from public, anon, authenticated;
revoke all on function guildops_v07.approved_ratio_weights(uuid) from public, anon, authenticated;
revoke all on function guildops_v07.create_ratio_draft(uuid, bigint, uuid) from public, anon, authenticated;
revoke all on function guildops_v07.split_template_weights(text, uuid, bigint) from public, anon, authenticated;
revoke all on function guildops_v07.settlement_run_basis(text, uuid, uuid[]) from public, anon, authenticated;
grant execute on function guildops_v07.split_weighted_pools(bigint, integer, integer, bigint[]) to guildops_app;
grant execute on function guildops_v07.create_ratio_draft(uuid, bigint, uuid) to guildops_app;
grant execute on function guildops_v07.split_template_weights(text, uuid, bigint) to guildops_app;
grant execute on function guildops_v07.settlement_run_basis(text, uuid, uuid[]) to guildops_app;
