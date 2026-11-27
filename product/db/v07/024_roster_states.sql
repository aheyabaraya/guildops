-- 024: roster states and new-member candidates (D84 ②) for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change. Do not rewrite earlier files.
-- 명단 기록 has two states: draft (작성 중, editable) and confirmed (확정, locked).
-- A settlement can be approved or posted only after its event roster is confirmed,
-- so a posted distribution never has an editable roster.
-- New members are candidates until an operator approves them. No name similarity
-- merge: an exact same name already in the guild is refused.

-- Existing events keep working: they become confirmed once; new events start as draft.
alter table guildops_v07.events
  add column if not exists roster_status text not null default 'confirmed';
alter table guildops_v07.events
  alter column roster_status set default 'draft';
alter table guildops_v07.events
  add column if not exists roster_confirmed_by uuid references guildops_v07.users(id);
alter table guildops_v07.events
  add column if not exists roster_confirmed_at timestamptz;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'events_roster_status_check'
      and conrelid = 'guildops_v07.events'::regclass
  ) then
    alter table guildops_v07.events
      add constraint events_roster_status_check check (roster_status in ('draft', 'confirmed'));
  end if;
end
$$;

create table if not exists guildops_v07.roster_candidates (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  name text not null check (char_length(name) between 1 and 40),
  source text not null check (source in ('screenshot', 'manual')),
  event_id uuid,
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  proposed_by uuid not null references guildops_v07.users(id),
  proposed_at timestamptz not null default now(),
  decided_by uuid references guildops_v07.users(id),
  decided_at timestamptz,
  character_id uuid,
  unique (guild_id, id),
  foreign key (guild_id, event_id) references guildops_v07.events(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

create unique index if not exists roster_candidates_pending_name
  on guildops_v07.roster_candidates (guild_id, name)
  where status = 'pending';

alter table guildops_v07.roster_candidates enable row level security;

drop policy if exists app_select on guildops_v07.roster_candidates;
create policy app_select on guildops_v07.roster_candidates
  for select to guildops_app
  using (
    exists (
      select 1 from guildops_v07.memberships m
      where m.guild_id = roster_candidates.guild_id
        and m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  );

grant select on guildops_v07.roster_candidates to guildops_app;

-- Guard 1: a confirmed roster is locked. AFTER, so the tenancy foreign keys
-- (RI triggers fire first by name) still report a cross-guild row as foreign_key_violation.
create or replace function guildops_v07.trg_participations_roster_lock()
returns trigger
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_status text;
begin
  select e.roster_status into v_status
  from events e
  where e.id = coalesce(NEW.event_id, OLD.event_id);
  if v_status = 'confirmed' then
    raise exception 'roster_confirmed';
  end if;
  if TG_OP = 'DELETE' then
    return OLD;
  end if;
  return NEW;
end;
$$;

drop trigger if exists participations_roster_lock on guildops_v07.participations;
create trigger participations_roster_lock
  after insert or update or delete on guildops_v07.participations
  for each row execute function guildops_v07.trg_participations_roster_lock();

-- Guard 2: approve or post only after the roster is confirmed.
create or replace function guildops_v07.trg_settlement_roster_confirmed()
returns trigger
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_status text;
begin
  if NEW.status in ('approved', 'posted') and NEW.status <> OLD.status then
    select e.roster_status into v_status from events e where e.id = NEW.event_id;
    if v_status is distinct from 'confirmed' then
      raise exception 'roster_not_confirmed';
    end if;
  end if;
  return NEW;
end;
$$;

drop trigger if exists settlement_roster_confirmed on guildops_v07.settlement_runs;
create trigger settlement_roster_confirmed
  before update on guildops_v07.settlement_runs
  for each row execute function guildops_v07.trg_settlement_roster_confirmed();

-- Replace a draft roster. Unapproved settlement drafts of that event are removed and
-- returned so the caller recreates them with the same method and budget (the split
-- itself stays in create_split_draft; this function computes no amount).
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
  select e.roster_status into v_status from events e where e.id = p_event and e.guild_id = v_guild;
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
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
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

create or replace function guildops_v07.propose_roster_candidate(
  p_guild text,
  p_actor uuid,
  p_name text,
  p_source text,
  p_event uuid
) returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_role text;
  v_name text := btrim(coalesce(p_name, ''));
  v_id bigint;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role not in ('operator', 'approver') or v_role is null then
    raise exception 'not_staff';
  end if;
  if char_length(v_name) < 1 or char_length(v_name) > 40 then
    raise exception 'candidate_name_invalid';
  end if;
  if exists (select 1 from characters c where c.guild_id = v_guild and c.name = v_name) then
    raise exception 'candidate_already_member';
  end if;
  select id into v_id from roster_candidates
  where guild_id = v_guild and name = v_name and status = 'pending';
  if v_id is not null then
    return v_id;
  end if;
  insert into roster_candidates (guild_id, name, source, event_id, proposed_by)
  values (v_guild, v_name, p_source, p_event, p_actor)
  returning id into v_id;
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'candidate_propose', v_id::text, p_source);
  return v_id;
end;
$$;

-- Operator approval is the only way a new member enters the guild roster.
create or replace function guildops_v07.decide_roster_candidate(
  p_guild text,
  p_actor uuid,
  p_candidate bigint,
  p_approve boolean
) returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_game uuid;
  v_role text;
  v_name text;
  v_event uuid;
  v_status text;
  v_char uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  select role into v_role from memberships where user_id = p_actor and guild_id = v_guild;
  if v_role is distinct from 'operator' then
    raise exception 'not_operator';
  end if;
  select rc.name, rc.event_id, rc.status into v_name, v_event, v_status
  from roster_candidates rc
  where rc.id = p_candidate and rc.guild_id = v_guild;
  if v_status is distinct from 'pending' then
    raise exception 'candidate_not_pending';
  end if;
  if not p_approve then
    update roster_candidates
    set status = 'rejected', decided_by = p_actor, decided_at = now()
    where id = p_candidate;
    insert into audit_events (guild_id, actor_id, action, target, detail)
    values (v_guild, p_actor, 'candidate_reject', p_candidate::text, 'rejected');
    return null;
  end if;
  if exists (select 1 from characters c where c.guild_id = v_guild and c.name = v_name) then
    raise exception 'candidate_already_member';
  end if;
  select g.game_id into v_game from guilds g where g.id = v_guild;
  insert into characters (game_id, guild_id, name)
  values (v_game, v_guild, v_name)
  returning id into v_char;
  update roster_candidates
  set status = 'approved', decided_by = p_actor, decided_at = now(), character_id = v_char
  where id = p_candidate;
  -- Adding the new member to a draft event roster goes through set_roster
  -- (the caller), which also recreates any unapproved settlement draft.
  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_guild, p_actor, 'candidate_approve', p_candidate::text, 'approved');
  return v_char;
end;
$$;

-- face_read: 023 body plus roster_status on guild raids rows and staff pending runs,
-- and pending new-member candidates for operator/approver on the guild raids tab.

create or replace function guildops_v07.face_read(
  p_token_hash bytea,
  p_guild text,
  p_area text,
  p_tab text,
  p_period text,
  p_today date default (now() at time zone 'Asia/Seoul')::date
)
returns jsonb
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_user uuid;
  v_guild uuid;
  v_role text;
  v_slug text;
  v_name text;
  v_game text;
  v_demo boolean;
  v_area text;
  v_tab text;
  v_period text;
  v_start date;
  v_end date;
  v_me_id uuid;
  v_me_name text;
  v_version bigint;
  v_data jsonb;
  v_guild_json jsonb;
  v_me_json jsonb;
  v_can_draft boolean;
  v_attend_of int;
  v_from timestamptz;
  v_to timestamptz;
  v_staff jsonb;
begin
  if current_user <> 'guildops_app' then
    raise exception 'app_role_required';
  end if;
  v_area := case
    when p_area in ('home', 'guild', 'bank', 'memo') then p_area
    else 'home'
  end;
  v_period := case
    when p_period in ('1d', '7d', '30d') then p_period
    else '7d'
  end;
  v_end := coalesce(p_today, (now() at time zone 'Asia/Seoul')::date);
  v_start := case v_period
    when '1d' then v_end
    when '30d' then v_end - 29
    else v_end - 6
  end;
  v_tab := case v_area
    when 'guild' then
      case when p_tab in ('roster', 'raids', 'contribution', 'source') then p_tab else 'roster' end
    when 'bank' then
      case when p_tab in ('split', 'sales', 'ledger', 'support', 'checks', 'warehouse') then p_tab else 'split' end
    else null
  end;
  v_from := (v_start::timestamp at time zone 'Asia/Seoul');
  v_to := ((v_end + 1)::timestamp at time zone 'Asia/Seoul');

  v_user := null;
  if p_token_hash is not null then
    select s.user_id into v_user
    from find_session(p_token_hash) s
    limit 1;
  end if;
  perform set_config('app.user_id', coalesce(v_user::text, ''), true);

  v_guild := guild_uuid(p_guild);
  v_slug := null;
  v_name := null;
  v_game := null;
  v_demo := false;
  if v_guild is not null then
    select g.slug, g.name, gm.slug, g.is_demo
      into v_slug, v_name, v_game, v_demo
    from guilds g
    join games gm on gm.id = g.game_id
    where g.id = v_guild;
  end if;

  v_role := null;
  if v_user is null then
    if v_slug is not null and coalesce(v_demo, false) then
      v_role := 'member';
    else
      return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 401,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
    end if;
  else
    if v_guild is null or v_slug is null then
      return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 404,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
    end if;
    select m.role into v_role
    from memberships m
    where m.user_id = v_user
      and m.guild_id = v_guild;
    if v_role is null then
      if coalesce(v_demo, false) then
        v_role := 'member';
      else
        return jsonb_build_object(
        'v', 2,
        'ok', false,
        'status', 404,
        'role', null,
        'guild', null,
        'me', null,
        'version', 0,
        'area', v_area,
        'tab', v_tab,
        'period', v_period,
        'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
        'data', null,
        'staff', null
      );
      end if;
    end if;
  end if;

  v_can_draft := v_role in ('operator', 'approver');

  if v_role in ('operator', 'approver') then
    v_staff := jsonb_build_object(
      'split_method_default', coalesce((
        select gp.split_method
        from guild_policies gp
        where gp.guild_id = v_guild
      ), 'equal_split'),
      'pending_runs', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'run_id', sr.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', coalesce(e.boss, ''),
            'content_kind', e.content_kind,
            'roster_status', e.roster_status,
            'method', sr.method,
            'state', case
              when sr.status = 'approved' then 'calculated'
              else 'pending'
            end,
            'total_minor', sr.budget_minor,
            'remainder_minor', sr.remainder_minor,
            'created_by_me', (sr.created_by is not distinct from v_user)
          ) as rec
          from settlement_runs sr
          join events e on e.id = sr.event_id
          where sr.guild_id = v_guild
            and sr.status in ('draft', 'approved')
          order by e.happened_at desc, sr.id
          limit 50
        ) x
      ), '[]'::jsonb)
    );
  else
    v_staff := null;
  end if;

  v_guild_json := jsonb_build_object(
    'slug', coalesce(v_slug, ''),
    'name', coalesce(v_name, ''),
    'game', v_game,
    'is_demo', coalesce(v_demo, false)
  );

  select c.id, c.name
    into v_me_id, v_me_name
  from characters c
  where c.guild_id = v_guild
    and v_user is not null
    and c.owner_user_id = v_user
  order by c.id
  limit 1;

  if v_me_id is null then
    v_me_json := null;
  else
    v_me_json := jsonb_build_object(
      'character_id', v_me_id::text,
      'name', coalesce(v_me_name, '')
    );
  end if;

  select coalesce(v.version, 0) into v_version
  from rm_guild_version v
  where v.guild_id = v_guild;
  v_version := coalesce(v_version, 0);

  if v_area = 'home' then
    v_data := jsonb_build_object(
      'kind', 'home',
      'chips', jsonb_build_object(
        'share_minor', coalesce((
          select sum(d.share_posted_minor)::bigint
          from rm_character_day d
          where d.guild_id = v_guild
            and d.character_id = v_me_id
            and d.day between v_start and v_end
        ), 0),
        'bank_minor', coalesce((
          select b.balance_minor
          from rm_character_bank b
          where b.guild_id = v_guild
            and b.character_id = v_me_id
        ), 0),
        'attend_count', coalesce((
          select sum(d.attend_n)::int
          from rm_character_day d
          where d.guild_id = v_guild
            and d.character_id = v_me_id
            and d.day between v_start and v_end
        ), 0),
        'open_bids', coalesce((
          select count(*)::int
          from bids bd
          join auctions a on a.id = bd.auction_id
          where bd.character_id = v_me_id
            and bd.withdrawn = false
            and a.status in ('open', 'sealed')
            and a.closed_at is null
        ), 0)
      ),
      'combat', coalesce((
        select jsonb_build_object(
          'value', p.value,
          'measured_at', p.measured_at
        )
        from rm_character_power p
        where p.guild_id = v_guild
          and p.character_id = v_me_id
      ), jsonb_build_object('value', null, 'measured_at', null)),
      'raids', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'event_id', e.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', e.boss,
            'attended', exists (
              select 1 from participations p
              where p.event_id = e.id
                and p.character_id = v_me_id
                and p.status = 'present'
            ),
            'state', case
              when exists (
                select 1
                from ledger_entries le
                join settlement_runs sr on sr.id = le.run_id
                where sr.event_id = e.id
                  and le.character_id = v_me_id
                  and le.kind = 'credit'
              ) then 'posted'
              when exists (
                select 1 from settlement_runs sr
                where sr.event_id = e.id
                  and sr.status in ('draft', 'approved')
              ) then 'calculated'
              else 'pending'
            end,
            'share_minor', (
              select le.amount_minor
              from ledger_entries le
              join settlement_runs sr on sr.id = le.run_id
              where sr.event_id = e.id
                and le.character_id = v_me_id
                and le.kind = 'credit'
              limit 1
            )
          ) as rec
          from events e
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
          order by e.happened_at desc, e.id
          limit 50
        ) x
      ), '[]'::jsonb),
      'items', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'auction_id', a.id::text,
            'item', a.item_name,
            'grade', lr.grade,
            'status', case
              when a.status in ('open', 'sealed') or a.closed_at is null then 'open'
              when exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.character_id = v_me_id
                  and r.rank = 1
                  and not r.cancelled
              ) then 'won'
              when exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.decided_by = 'draw'
              ) then 'drawn_lost'
              else 'lost'
            end,
            'price_minor', (
              select r.price_minor
              from auction_results r
              where r.auction_id = a.id
                and r.character_id = v_me_id
                and r.rank = 1
                and not r.cancelled
              limit 1
            )
          ) as rec
          from auctions a
          left join loot_records lr on lr.id = a.loot_record_id
          where a.guild_id = v_guild
            and v_me_id is not null
            and (
              exists (
                select 1 from bids b
                where b.auction_id = a.id
                  and b.character_id = v_me_id
                  and b.withdrawn = false
              )
              or exists (
                select 1 from auction_results r
                where r.auction_id = a.id
                  and r.character_id = v_me_id
              )
            )
          order by a.closes_at desc nulls last, a.id
          limit 20
        ) x
      ), '[]'::jsonb),
      'bank_lines', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
            'label', le.kind,
            'amount_minor', le.amount_minor
          ) as rec
          from ledger_entries le
          where le.guild_id = v_guild
            and le.character_id = v_me_id
            and le.created_at >= v_from and le.created_at < v_to
          order by le.created_at desc, le.id desc
          limit 50
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'roster' then
    select count(*)::int into v_attend_of
    from events e
    where e.guild_id = v_guild
      and e.happened_at >= v_from and e.happened_at < v_to;
    v_attend_of := coalesce(v_attend_of, 0);
    v_data := jsonb_build_object(
      'kind', 'guild_roster',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'character_id', c.id::text,
            'name', c.name,
            'class', gc.name,
            'role', gc.role,
            'power', p.value,
            'attend_n', coalesce((
              select sum(d.attend_n)::int
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0),
            'attend_of', v_attend_of
          ) as rec
          from characters c
          left join game_classes gc on gc.id = c.class_id
          left join rm_character_power p
            on p.guild_id = c.guild_id and p.character_id = c.id
          where c.guild_id = v_guild
          order by c.name, c.id
          limit 300
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'raids' then
    v_data := jsonb_build_object(
      'kind', 'guild_raids',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'event_id', e.id::text,
            'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
            'boss', e.boss,
            'content_kind', e.content_kind,
            'roster_status', e.roster_status,
            'attendees', (
              select count(*)::int
              from participations p
              where p.event_id = e.id
                and p.status = 'present'
            ),
            'attended_me', case
              when v_me_id is null then null
              else exists (
                select 1 from participations p
                where p.event_id = e.id
                  and p.character_id = v_me_id
                  and p.status = 'present'
              )
            end,
            -- roster names: operator/approver only (명단 기록). Members get null.
            'roster', case
              when v_role in ('operator', 'approver') then coalesce((
                select jsonb_agg(jsonb_build_object('character_id', c.id::text, 'name', c.name) order by c.name)
                from participations p
                join characters c on c.id = p.character_id and c.guild_id = p.guild_id
                where p.event_id = e.id
                  and p.status = 'present'
              ), '[]'::jsonb)
              else null
            end
          ) as rec
          from events e
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
          order by e.happened_at desc, e.id
          limit 100
        ) x
      ), '[]'::jsonb),
      -- 신규 인원 후보: operator/approver only. Members get null.
      'candidates', case
        when v_role in ('operator', 'approver') then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'candidate_id', rc.id,
              'name', rc.name,
              'source', rc.source,
              'event_id', rc.event_id::text,
              'proposed_at', ((rc.proposed_at at time zone 'Asia/Seoul')::date)::text
            ) as rec
            from roster_candidates rc
            where rc.guild_id = v_guild
              and rc.status = 'pending'
            order by rc.proposed_at, rc.id
            limit 100
          ) x
        ), '[]'::jsonb)
        else null
      end,
      -- 참여 내역 summary: this period and all time. Counts only.
      'summary', jsonb_build_object(
        'events', (
          select count(*)::int from events e
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
        ),
        'attended_me', case when v_me_id is null then null else (
          select count(*)::int
          from events e
          join participations p on p.event_id = e.id
          where e.guild_id = v_guild
            and e.happened_at >= v_from and e.happened_at < v_to
            and p.character_id = v_me_id
            and p.status = 'present'
        ) end,
        'events_all', (
          select count(*)::int from events e where e.guild_id = v_guild
        ),
        'attended_me_all', case when v_me_id is null then null else (
          select count(*)::int
          from events e
          join participations p on p.event_id = e.id
          where e.guild_id = v_guild
            and p.character_id = v_me_id
            and p.status = 'present'
        ) end
      )
    );
  elsif v_area = 'guild' and v_tab = 'contribution' then
    v_data := jsonb_build_object(
      'kind', 'guild_contribution',
      'rows', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'character_id', c.id::text,
            'name', c.name,
            'attend_n', coalesce((
              select sum(d.attend_n)::int
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0),
            'share_minor', coalesce((
              select sum(d.share_posted_minor)::bigint
              from rm_character_day d
              where d.guild_id = c.guild_id
                and d.character_id = c.id
                and d.day between v_start and v_end
            ), 0)
          ) as rec
          from characters c
          where c.guild_id = v_guild
          order by c.name, c.id
          limit 300
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'guild' and v_tab = 'source' then
    v_data := jsonb_build_object(
      'kind', 'guild_source',
      'tabs', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'tab_id', st.id,
            'name', st.tab_name,
            'area', st.area,
            'calc_role', st.calc_role
          ) as rec
          from sheet_tabs st
          join sheet_intakes si on si.id = st.intake_id
          where st.guild_id = v_guild
            and si.status = 'committed'
          order by st.tab_index, st.id
          limit 200
        ) x
      ), '[]'::jsonb)
    );
  elsif v_area = 'bank' then
    v_data := jsonb_build_object(
      'kind', 'bank',
      'tab', v_tab,
      'totals', jsonb_build_object(
        'guild_bank_minor', coalesce((
          select sum(b.balance_minor)::bigint
          from rm_character_bank b
          where b.guild_id = v_guild
        ), 0),
        'remainder_minor', coalesce((
          select sum(d.remainder_minor)::bigint
          from rm_guild_day d
          where d.guild_id = v_guild
        ), 0),
        'posted_in_range_minor', coalesce((
          select sum(d.posted_minor)::bigint
          from rm_guild_day d
          where d.guild_id = v_guild
            and d.day between v_start and v_end
        ), 0),
        'pending_runs', coalesce((
          select count(*)::int
          from settlement_runs sr
          join events e on e.id = sr.event_id
          where sr.guild_id = v_guild
            and sr.status in ('draft', 'approved')
            and e.happened_at >= v_from and e.happened_at < v_to
        ), 0)
      ),
      'rows', case v_tab
        when 'split' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', sr.id::text,
              'date', ((e.happened_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(e.boss, sr.method),
              'content_kind', e.content_kind,
              'state', case when sr.status = 'posted' then 'posted' else 'calculated' end,
              'amount_minor', case
                when sr.status = 'posted' or v_can_draft then sr.budget_minor
                else null
              end,
              'method', sr.method,
              'note', null
            ) as rec
            from settlement_runs sr
            join events e on e.id = sr.event_id
            where sr.guild_id = v_guild
              and e.happened_at >= v_from and e.happened_at < v_to
            order by e.happened_at desc, sr.id
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'sales' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', a.id::text,
              'date', (coalesce(
                (a.closed_at at time zone 'Asia/Seoul')::date,
                (a.closes_at at time zone 'Asia/Seoul')::date,
                v_end
              ))::text,
              'label', a.item_name,
              'state', case
                when a.closed_at is not null or a.status = 'closed' then 'posted'
                else 'pending'
              end,
              'amount_minor', case
                when a.closed_at is not null or a.status = 'closed' or v_can_draft then (
                  select r.price_minor
                  from auction_results r
                  where r.auction_id = a.id
                    and r.rank = 1
                  order by r.id
                  limit 1
                )
                else null
              end,
              'method', a.rule,
              'note', null
            ) as rec
            from auctions a
            where a.guild_id = v_guild
              and (
                coalesce(
                  (a.closed_at at time zone 'Asia/Seoul')::date,
                  (a.closes_at at time zone 'Asia/Seoul')::date,
                  v_end
                ) between v_start and v_end
                or a.closed_at is null
              )
            order by a.closes_at desc nulls last, a.id
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'ledger' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(c.name, le.kind),
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            left join characters c on c.id = le.character_id and c.guild_id = le.guild_id
            where le.guild_id = v_guild
              and le.kind = 'credit'
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'support' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', coalesce(c.name, le.kind),
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            left join characters c on c.id = le.character_id and c.guild_id = le.guild_id
            where le.guild_id = v_guild
              and le.kind = 'adjustment'
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        when 'warehouse' then coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', le.id::text,
              'date', ((le.created_at at time zone 'Asia/Seoul')::date)::text,
              'label', le.kind,
              'state', 'posted',
              'amount_minor', le.amount_minor,
              'method', le.kind,
              'note', null
            ) as rec
            from ledger_entries le
            where le.guild_id = v_guild
              and le.kind = 'remainder'
              and le.created_at >= v_from and le.created_at < v_to
            order by le.created_at desc, le.id desc
            limit 100
          ) x
        ), '[]'::jsonb)
        else coalesce((
          select jsonb_agg(x.rec)
          from (
            select jsonb_build_object(
              'id', st.id::text,
              'date', (coalesce((si.committed_at at time zone 'Asia/Seoul')::date, v_end))::text,
              'label', st.tab_name,
              'state', 'pending',
              'amount_minor', null,
              'method', st.calc_role,
              'note', null
            ) as rec
            from sheet_tabs st
            join sheet_intakes si on si.id = st.intake_id
            where st.guild_id = v_guild
              and st.calc_role = 'result'
              and si.status = 'committed'
            order by st.tab_index, st.id
            limit 100
          ) x
        ), '[]'::jsonb)
      end
    );
  else
    v_data := jsonb_build_object(
      'kind', 'memo',
      'notes', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'title', st.tab_name,
            'visibility', 'public'
          ) as rec
          from sheet_tabs st
          join sheet_intakes si on si.id = st.intake_id
          where st.guild_id = v_guild
            and st.area = 'memo'
            and si.status = 'committed'
          order by st.tab_index, st.id
          limit 100
        ) x
      ), '[]'::jsonb),
      'reviews', coalesce((
        select jsonb_agg(x.rec)
        from (
          select jsonb_build_object(
            'title', vi.code,
            'severity', case
              when vi.code ilike '%block%' then 'blocked'
              when vi.status = 'open' then 'check'
              else 'info'
            end
          ) as rec
          from validation_issues vi
          where vi.guild_id = v_guild
          order by vi.id
          limit 100
        ) x
      ), '[]'::jsonb)
    );
  end if;

  return jsonb_build_object(
    'v', 2,
    'ok', true,
    'status', 200,
    'role', v_role,
    'guild', v_guild_json,
    'me', v_me_json,
    'version', v_version,
    'area', v_area,
    'tab', v_tab,
    'period', v_period,
    'range', jsonb_build_object('start', v_start::text, 'end', v_end::text),
    'data', v_data,
    'staff', v_staff
  );
end;
$$;



revoke all on function guildops_v07.face_read(bytea, text, text, text, text, date) from public;
grant execute on function guildops_v07.face_read(bytea, text, text, text, text, date) to guildops_app;

revoke all on function guildops_v07.trg_participations_roster_lock() from public;
revoke all on function guildops_v07.trg_settlement_roster_confirmed() from public;
revoke all on function guildops_v07.set_roster(text, uuid, uuid, uuid[]) from public;
revoke all on function guildops_v07.confirm_roster(text, uuid, uuid) from public;
revoke all on function guildops_v07.propose_roster_candidate(text, uuid, text, text, uuid) from public;
revoke all on function guildops_v07.decide_roster_candidate(text, uuid, bigint, boolean) from public;

grant execute on function guildops_v07.set_roster(text, uuid, uuid, uuid[]) to guildops_app;
grant execute on function guildops_v07.confirm_roster(text, uuid, uuid) to guildops_app;
grant execute on function guildops_v07.propose_roster_candidate(text, uuid, text, text, uuid) to guildops_app;
grant execute on function guildops_v07.decide_roster_candidate(text, uuid, bigint, boolean) to guildops_app;
