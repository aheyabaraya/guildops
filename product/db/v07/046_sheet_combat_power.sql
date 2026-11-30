-- 046: combat power from the guild sheet (H1, 2026-11-30). Rules are a proposal until min adopts them.
-- Scope: guildops_v07 only. Forbidden target: aheyabaraya_prod. Idempotent. Not applied remotely.
--
-- The guild workbook keeps each member's equipment score (장비 점수, 전투력, CP ...) on the member tab, and that
-- number is the member's combat power. ax-agent finds the column from its header (rules, then the model on headers
-- only, D86) and, after the job is confirmed (D82), the work server hands the column's rows to
-- `ingest_job_store_power`. Each matched character gets a combat_power_snapshots row with source 'sheet', the tab,
-- cell and column header it came from, and the job id. A later screenshot reading adds a newer row (source
-- 'screenshot_read'); the history keeps both and the newest one is the current power (016 rm_character_power,
-- 043 create_ratio_draft).
--
-- A blank, zero, non-number, negative or fractional cell, a sheet name that matches no character of the job's guild
-- (or more than one), and a character listed twice in the sheet are never stored as a power and never as 0: they
-- become rows of combat_power_sheet_gaps, shown on the roster (길드관리 › 명단) until a newer sheet or a screenshot
-- gives a value. The newest stored job's gaps replace the older ones.
--
-- Guild scope: the guild is the job's guild. Names are matched only among that guild's characters, every row
-- carries (guild_id, job_id) and (guild_id, character_id) composite keys, so a power of one guild never lands on,
-- or is read for, another guild.

alter table guildops_v07.combat_power_snapshots add column if not exists job_id uuid;
alter table guildops_v07.combat_power_snapshots add column if not exists sheet_tab text;
alter table guildops_v07.combat_power_snapshots add column if not exists sheet_cell text;
alter table guildops_v07.combat_power_snapshots add column if not exists sheet_column text;

alter table guildops_v07.combat_power_snapshots drop constraint if exists combat_power_snapshots_job_fk;
alter table guildops_v07.combat_power_snapshots add constraint combat_power_snapshots_job_fk
  foreign key (guild_id, job_id) references guildops_v07.ingest_jobs (guild_id, id);

-- A sheet power always says where it came from; other sources never carry a sheet reference.
-- NOT VALID: rows written before 046 are left as they were; every new row is checked.
alter table guildops_v07.combat_power_snapshots drop constraint if exists combat_power_snapshots_sheet_ref;
alter table guildops_v07.combat_power_snapshots add constraint combat_power_snapshots_sheet_ref check (
  case when source = 'sheet'
    then job_id is not null and sheet_tab is not null and sheet_cell is not null
    else job_id is null and sheet_tab is null and sheet_cell is null and sheet_column is null
  end
) not valid;

create index if not exists combat_power_snapshots_job_idx
  on guildops_v07.combat_power_snapshots (guild_id, job_id) where job_id is not null;

create table if not exists guildops_v07.combat_power_sheet_gaps (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  job_id uuid not null,
  character_id uuid,
  sheet_name text, -- the sheet's own text when it matches no character (tenant data; never logged or returned to members)
  sheet_tab text not null,
  sheet_cell text not null,
  sheet_column text,
  reason text not null check (reason in (
    'blank', 'zero', 'not_number', 'not_whole', 'negative', 'unknown_character', 'ambiguous_character', 'duplicate_row')),
  created_at timestamptz not null default now(),
  -- gaps are the state of one job: they go with it. Stored powers keep their job (no cascade): history is not erased.
  foreign key (guild_id, job_id) references guildops_v07.ingest_jobs (guild_id, id) on delete cascade,
  foreign key (guild_id, character_id) references guildops_v07.characters (guild_id, id)
);

create index if not exists combat_power_sheet_gaps_guild_idx on guildops_v07.combat_power_sheet_gaps (guild_id, job_id);

alter table guildops_v07.combat_power_sheet_gaps enable row level security;
revoke all on table guildops_v07.combat_power_sheet_gaps from public, anon, authenticated;
-- No table grant to guildops_app: the roster reads gaps through combat_power_roster below.

-- The work server stores one confirmed job's power column. p_power: {tab, column, header, rows: [{name, cell, value,
-- reason}]} where value is a whole number > 0 or null and reason is null or one of the cell reasons above (the work
-- server reads the cell; this function decides names, duplicates and guild). Returns {stored, gaps, unknown}.
-- Refuses: unknown_job, job_not_confirmed, actor_not_staff (the upload's actor must be the guild's operator or
-- approver: the snapshot's confirmed_by), already_stored, bad_power, bad_row.
create or replace function guildops_v07.ingest_job_store_power(p_job uuid, p_power jsonb)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_job record;
  v_actor uuid;
  v_tab text;
  v_col text;
  v_header text;
  v_row jsonb;
  v_name text;
  v_cell text;
  v_reason text;
  v_value bigint;
  v_ids uuid[];
  v_stored int := 0;
  v_gaps int := 0;
  v_unknown int := 0;
begin
  select j.guild_id, j.status, j.actor into v_job from ingest_jobs j where j.id = p_job;
  if not found then
    raise exception 'unknown_job';
  end if;
  if v_job.status <> 'confirmed' then
    raise exception 'job_not_confirmed';
  end if;
  if v_job.actor !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
    raise exception 'actor_not_staff';
  end if;
  v_actor := v_job.actor::uuid;
  if not exists (
    select 1 from memberships m
    where m.guild_id = v_job.guild_id and m.user_id = v_actor and m.role in ('operator', 'approver')
  ) then
    raise exception 'actor_not_staff';
  end if;
  if exists (select 1 from combat_power_snapshots s where s.guild_id = v_job.guild_id and s.job_id = p_job)
     or exists (select 1 from combat_power_sheet_gaps g where g.guild_id = v_job.guild_id and g.job_id = p_job) then
    raise exception 'already_stored';
  end if;
  if p_power is null or jsonb_typeof(p_power) <> 'object' or jsonb_typeof(p_power -> 'rows') <> 'array'
     or jsonb_array_length(p_power -> 'rows') > 2000 then
    raise exception 'bad_power';
  end if;
  v_tab := nullif(btrim(p_power ->> 'tab'), '');
  v_col := upper(coalesce(p_power ->> 'column', ''));
  v_header := left(nullif(btrim(p_power ->> 'header'), ''), 60);
  if v_tab is null or length(v_tab) > 100 or v_col !~ '^[A-Z]{1,3}$' then
    raise exception 'bad_power';
  end if;

  -- The newest stored sheet decides what is still open; a value stored earlier stays in the history.
  delete from combat_power_sheet_gaps where guild_id = v_job.guild_id;

  for v_row in select value from jsonb_array_elements(p_power -> 'rows') loop
    v_name := btrim(coalesce(v_row ->> 'name', ''));
    v_cell := upper(coalesce(v_row ->> 'cell', ''));
    v_reason := nullif(v_row ->> 'reason', '');
    if v_name = '' or length(v_name) > 100 or v_cell !~ '^[A-Z]{1,3}[1-9][0-9]{0,6}$' or v_cell !~ ('^' || v_col || '[0-9]+$') then
      raise exception 'bad_row';
    end if;
    if v_reason is not null and v_reason not in ('blank', 'zero', 'not_number', 'not_whole', 'negative') then
      raise exception 'bad_row';
    end if;
    v_value := null;
    if v_reason is null then
      if jsonb_typeof(v_row -> 'value') <> 'number' or (v_row ->> 'value') !~ '^[0-9]{1,15}$' then
        raise exception 'bad_row'; -- a value is a whole number written by the work server; anything else is its bug
      end if;
      v_value := (v_row ->> 'value')::bigint;
      if v_value = 0 then
        v_reason := 'zero'; -- a 0 is never a combat power (043 counts <= 0 as missing): keep it open, not stored
      end if;
    end if;

    select coalesce(array_agg(c.id order by c.id), array[]::uuid[]) into v_ids
    from characters c where c.guild_id = v_job.guild_id and c.name = v_name;

    if coalesce(array_length(v_ids, 1), 0) = 0 then
      insert into combat_power_sheet_gaps (guild_id, job_id, character_id, sheet_name, sheet_tab, sheet_cell, sheet_column, reason)
      values (v_job.guild_id, p_job, null, v_name, v_tab, v_cell, v_header, 'unknown_character');
      v_gaps := v_gaps + 1;
      v_unknown := v_unknown + 1;
    elsif array_length(v_ids, 1) > 1 then
      insert into combat_power_sheet_gaps (guild_id, job_id, character_id, sheet_name, sheet_tab, sheet_cell, sheet_column, reason)
      values (v_job.guild_id, p_job, null, v_name, v_tab, v_cell, v_header, 'ambiguous_character');
      v_gaps := v_gaps + 1;
    elsif (select count(*) from jsonb_array_elements(p_power -> 'rows') x where btrim(coalesce(x.value ->> 'name', '')) = v_name) > 1 then
      -- the same character twice in the sheet: neither value is chosen
      insert into combat_power_sheet_gaps (guild_id, job_id, character_id, sheet_name, sheet_tab, sheet_cell, sheet_column, reason)
      values (v_job.guild_id, p_job, v_ids[1], null, v_tab, v_cell, v_header, 'duplicate_row');
      v_gaps := v_gaps + 1;
    elsif v_reason is not null then
      insert into combat_power_sheet_gaps (guild_id, job_id, character_id, sheet_name, sheet_tab, sheet_cell, sheet_column, reason)
      values (v_job.guild_id, p_job, v_ids[1], null, v_tab, v_cell, v_header, v_reason);
      v_gaps := v_gaps + 1;
    else
      insert into combat_power_snapshots (
        guild_id, character_id, value, measured_at, source, confirmed_by, job_id, sheet_tab, sheet_cell, sheet_column
      ) values (
        v_job.guild_id, v_ids[1], v_value, now(), 'sheet', v_actor, p_job, v_tab, v_cell, v_header
      );
      v_stored := v_stored + 1;
    end if;
  end loop;

  insert into audit_events (guild_id, actor_id, action, target, detail)
  values (v_job.guild_id, v_actor, 'sheet_power', p_job::text, 'stored ' || v_stored || ' gaps ' || v_gaps);
  return jsonb_build_object('stored', v_stored, 'gaps', v_gaps, 'unknown', v_unknown);
end;
$$;

-- The roster's power column: each character's current power and where it came from, and what the newest sheet left
-- open. Any member of the guild reads their guild's characters; names the sheet had that match no character are for
-- the guild's operator and approver only. p_actor must be the session user (app.user_id).
create or replace function guildops_v07.combat_power_roster(p_guild text, p_actor uuid)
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
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null then
    raise exception 'not_member';
  end if;
  return jsonb_build_object(
    'characters', coalesce((
      select jsonb_agg(x.rec order by x.name, x.id)
      from (
        select c.id, c.name, jsonb_build_object(
          'character_id', c.id::text,
          'value', s.value,
          'source', s.source,
          'measured_at', s.measured_at,
          'sheet_tab', s.sheet_tab,
          'sheet_cell', s.sheet_cell,
          'sheet_column', s.sheet_column,
          'job_id', s.job_id::text,
          'gap', (
            select jsonb_build_object('reason', g.reason, 'sheet_tab', g.sheet_tab, 'sheet_cell', g.sheet_cell)
            from combat_power_sheet_gaps g
            where g.guild_id = v_guild and g.character_id = c.id
            order by g.id desc limit 1
          )
        ) as rec
        from characters c
        left join lateral (
          select s.value, s.source, s.measured_at, s.sheet_tab, s.sheet_cell, s.sheet_column, s.job_id
          from combat_power_snapshots s
          where s.guild_id = v_guild and s.character_id = c.id
          order by s.measured_at desc, s.id desc
          limit 1
        ) s on true
        where c.guild_id = v_guild
      ) x
    ), '[]'::jsonb),
    'unmatched', case when v_role in ('operator', 'approver') then coalesce((
      select jsonb_agg(jsonb_build_object('sheet_name', g.sheet_name, 'sheet_tab', g.sheet_tab, 'sheet_cell', g.sheet_cell,
                                          'reason', g.reason) order by g.id)
      from combat_power_sheet_gaps g
      where g.guild_id = v_guild and g.character_id is null
    ), '[]'::jsonb) else '[]'::jsonb end
  );
end;
$$;

revoke all on function guildops_v07.ingest_job_store_power(uuid, jsonb) from public;
revoke all on function guildops_v07.combat_power_roster(text, uuid) from public;
grant execute on function guildops_v07.ingest_job_store_power(uuid, jsonb) to guildops_worker;
grant execute on function guildops_v07.combat_power_roster(text, uuid) to guildops_app;
