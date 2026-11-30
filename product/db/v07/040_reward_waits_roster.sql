-- 040: a reward written before its roster waits for the roster (QA 2026-11-30, F2) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Do not rewrite earlier files (024 stays as applied; this file replaces two of its functions).
--
-- Before: an operator could register a reward (sale price + split method) with no one checked. No draft was made
-- and the sale price was dropped, so saving and confirming the roster later never put anything in front of the
-- approver (반영 대기 stayed empty). Now the reward's terms stay on the event, and the first roster save makes the
-- draft from them (the split itself stays in create_split_draft). A roster with reward terms and no draft cannot
-- be confirmed, so a confirmed reward always has a draft for a different approver.
--
-- Only equal_split and combat_power wait: their amounts follow from the roster alone. custom percentages and the
-- sheet formula need the people first, so the app makes no terms for them (it says so on screen).

alter table guildops_v07.events
  add column if not exists reward_terms jsonb;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'events_reward_terms_check'
      and conrelid = 'guildops_v07.events'::regclass
  ) then
    alter table guildops_v07.events
      add constraint events_reward_terms_check check (
        reward_terms is null
        or (
          jsonb_typeof(reward_terms) = 'object'
          and reward_terms->>'method' in ('equal_split', 'combat_power')
          and coalesce(reward_terms->>'budget_minor', '') ~ '^[0-9]{1,18}$'
        )
      );
  end if;
end
$$;

-- Replace a draft roster. Unapproved settlement drafts of that event are removed and returned so the caller
-- recreates them with the same method and budget. When the event has no settlement run at all and carries reward
-- terms (a reward written before its roster), the terms are returned as the draft to make.
create or replace function guildops_v07.set_roster(
  p_guild text,
  p_actor uuid,
  p_event uuid,
  p_characters uuid[]
) returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_status text;
  v_terms jsonb;
  v_drafts jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  select e.roster_status, e.reward_terms into v_status, v_terms
  from events e where e.id = p_event and e.guild_id = v_guild;
  if v_status is null then
    raise exception 'event_missing';
  end if;
  if v_status = 'confirmed' then
    raise exception 'roster_confirmed';
  end if;
  if coalesce(array_length(p_characters, 1), 0) = 0 then
    raise exception 'participants_required';
  end if;
  if exists (
    select 1 from unnest(p_characters) as x(id)
    where not exists (select 1 from characters c where c.id = x.id and c.guild_id = v_guild)
  ) then
    raise exception 'unknown_character';
  end if;
  if exists (
    select 1 from settlement_runs sr
    where sr.event_id = p_event and sr.status in ('approved', 'posted')
  ) then
    raise exception 'settlement_not_draft';
  end if;
  select coalesce(jsonb_agg(jsonb_build_object('method', sr.method, 'budget_minor', sr.budget_minor)), '[]'::jsonb)
    into v_drafts
  from settlement_runs sr
  where sr.event_id = p_event and sr.status = 'draft';
  if v_drafts = '[]'::jsonb
     and v_terms is not null
     and not exists (select 1 from settlement_runs sr where sr.event_id = p_event) then
    v_drafts := jsonb_build_array(jsonb_build_object(
      'method', v_terms->>'method',
      'budget_minor', (v_terms->>'budget_minor')::bigint,
      'from_terms', true
    ));
  end if;
  delete from settlement_lines sl
  using settlement_runs sr
  where sl.run_id = sr.id and sr.event_id = p_event and sr.status = 'draft';
  delete from settlement_runs sr where sr.event_id = p_event and sr.status = 'draft';
  delete from participations p where p.event_id = p_event;
  insert into participations (guild_id, event_id, character_id, status)
  select v_guild, p_event, x.id, 'present'
  from (select distinct unnest(p_characters) as id) x;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'roster_set', p_event::text, coalesce(array_length(p_characters, 1), 0)::text);
  return v_drafts;
end;
$$;

-- Lock a draft roster. A reward that is still waiting for its roster (terms, no settlement run) is refused:
-- confirming it would lock an empty roster with a sale price that no approver could ever see.
create or replace function guildops_v07.confirm_roster(
  p_guild text,
  p_actor uuid,
  p_event uuid
) returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_terms jsonb;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  select e.reward_terms into v_terms from events e where e.id = p_event and e.guild_id = v_guild;
  if v_terms is not null and not exists (select 1 from settlement_runs sr where sr.event_id = p_event) then
    raise exception 'reward_awaits_roster';
  end if;
  update events
  set roster_status = 'confirmed', roster_confirmed_by = p_actor, roster_confirmed_at = now()
  where id = p_event and guild_id = v_guild and roster_status = 'draft';
  if not found then
    raise exception 'roster_not_draft';
  end if;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'roster_confirm', p_event::text, 'confirmed');
end;
$$;
