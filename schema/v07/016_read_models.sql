-- 016: write-time read models for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Money columns read posted ledger_entries only. Drafts stay on runs/lines.
-- Day = (timestamptz at time zone 'Asia/Seoul')::date.

create table if not exists guildops_v07.rm_guild_version (
  guild_id uuid not null,
  version bigint not null default 0,
  updated_at timestamptz not null default now(),
  primary key (guild_id),
  foreign key (guild_id) references guildops_v07.guilds (id)
);

create table if not exists guildops_v07.rm_character_day (
  guild_id uuid not null,
  character_id uuid not null,
  day date not null,
  attend_n int not null default 0,
  share_posted_minor bigint not null default 0,
  bank_delta_minor bigint not null default 0,
  primary key (guild_id, character_id, day),
  foreign key (guild_id, character_id)
    references guildops_v07.characters (guild_id, id)
);

create table if not exists guildops_v07.rm_guild_day (
  guild_id uuid not null,
  day date not null,
  events_n int not null default 0,
  posted_minor bigint not null default 0,
  remainder_minor bigint not null default 0,
  bank_delta_minor bigint not null default 0,
  primary key (guild_id, day),
  foreign key (guild_id) references guildops_v07.guilds (id)
);

create table if not exists guildops_v07.rm_character_power (
  guild_id uuid not null,
  character_id uuid not null,
  value bigint not null,
  measured_at timestamptz not null,
  primary key (guild_id, character_id),
  foreign key (guild_id, character_id)
    references guildops_v07.characters (guild_id, id)
);

create table if not exists guildops_v07.rm_character_bank (
  guild_id uuid not null,
  character_id uuid not null,
  balance_minor bigint not null default 0,
  primary key (guild_id, character_id),
  foreign key (guild_id, character_id)
    references guildops_v07.characters (guild_id, id)
);

create index if not exists rm_character_day_guild_day_idx
  on guildops_v07.rm_character_day (guild_id, day);

create index if not exists rm_guild_day_guild_day_idx
  on guildops_v07.rm_guild_day (guild_id, day);

alter table guildops_v07.rm_guild_version enable row level security;
alter table guildops_v07.rm_character_day enable row level security;
alter table guildops_v07.rm_guild_day enable row level security;
alter table guildops_v07.rm_character_power enable row level security;
alter table guildops_v07.rm_character_bank enable row level security;

grant select on
  guildops_v07.rm_guild_version,
  guildops_v07.rm_character_day,
  guildops_v07.rm_guild_day,
  guildops_v07.rm_character_power,
  guildops_v07.rm_character_bank
to guildops_app;

drop policy if exists app_select on guildops_v07.rm_guild_version;
create policy app_select on guildops_v07.rm_guild_version
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists app_select on guildops_v07.rm_character_day;
create policy app_select on guildops_v07.rm_character_day
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists app_select on guildops_v07.rm_guild_day;
create policy app_select on guildops_v07.rm_guild_day
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists app_select on guildops_v07.rm_character_power;
create policy app_select on guildops_v07.rm_character_power
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

drop policy if exists app_select on guildops_v07.rm_character_bank;
create policy app_select on guildops_v07.rm_character_bank
  for select
  to guildops_app
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    or guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
  );

create or replace function guildops_v07.rm_seoul_day(p_ts timestamptz)
returns date
language sql
stable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select (p_ts at time zone 'Asia/Seoul')::date;
$$;

create or replace function guildops_v07.rm_bump_version(p_guild uuid)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_guild is null then
    return;
  end if;
  insert into rm_guild_version (guild_id, version, updated_at)
  values (p_guild, 1, now())
  on conflict (guild_id) do update
    set version = rm_guild_version.version + 1,
        updated_at = now();
end;
$$;

create or replace function guildops_v07.rm_touch_character_day(
  p_guild uuid,
  p_character uuid,
  p_day date,
  p_attend int,
  p_share bigint,
  p_bank bigint
)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_guild is null or p_character is null or p_day is null then
    return;
  end if;
  if p_attend = 0 and p_share = 0 and p_bank = 0 then
    return;
  end if;
  insert into rm_character_day (
    guild_id, character_id, day, attend_n, share_posted_minor, bank_delta_minor
  ) values (
    p_guild, p_character, p_day, p_attend, p_share, p_bank
  )
  on conflict (guild_id, character_id, day) do update
    set attend_n = rm_character_day.attend_n + excluded.attend_n,
        share_posted_minor = rm_character_day.share_posted_minor + excluded.share_posted_minor,
        bank_delta_minor = rm_character_day.bank_delta_minor + excluded.bank_delta_minor;
end;
$$;

create or replace function guildops_v07.rm_touch_guild_day(
  p_guild uuid,
  p_day date,
  p_events int,
  p_posted bigint,
  p_remainder bigint,
  p_bank bigint
)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_guild is null or p_day is null then
    return;
  end if;
  if p_events = 0 and p_posted = 0 and p_remainder = 0 and p_bank = 0 then
    return;
  end if;
  insert into rm_guild_day (
    guild_id, day, events_n, posted_minor, remainder_minor, bank_delta_minor
  ) values (
    p_guild, p_day, p_events, p_posted, p_remainder, p_bank
  )
  on conflict (guild_id, day) do update
    set events_n = rm_guild_day.events_n + excluded.events_n,
        posted_minor = rm_guild_day.posted_minor + excluded.posted_minor,
        remainder_minor = rm_guild_day.remainder_minor + excluded.remainder_minor,
        bank_delta_minor = rm_guild_day.bank_delta_minor + excluded.bank_delta_minor;
end;
$$;

create or replace function guildops_v07.rm_touch_character_bank(
  p_guild uuid,
  p_character uuid,
  p_delta bigint
)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_guild is null or p_character is null or p_delta = 0 then
    return;
  end if;
  insert into rm_character_bank (guild_id, character_id, balance_minor)
  values (p_guild, p_character, p_delta)
  on conflict (guild_id, character_id) do update
    set balance_minor = rm_character_bank.balance_minor + excluded.balance_minor;
end;
$$;

create or replace function guildops_v07.rm_refresh_character_power(
  p_guild uuid,
  p_character uuid
)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_guild is null or p_character is null then
    return;
  end if;
  delete from rm_character_power
  where guild_id = p_guild
    and character_id = p_character;
  insert into rm_character_power (guild_id, character_id, value, measured_at)
  select s.guild_id, s.character_id, s.value, s.measured_at
  from combat_power_snapshots s
  where s.guild_id = p_guild
    and s.character_id = p_character
  order by s.measured_at desc, s.id desc
  limit 1;
end;
$$;

create or replace function guildops_v07.rm_ledger_share(p_kind text, p_amount bigint)
returns bigint
language sql
immutable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select case when p_kind = 'credit' then coalesce(p_amount, 0) else 0 end;
$$;

create or replace function guildops_v07.rm_ledger_char_bank(p_kind text, p_amount bigint)
returns bigint
language sql
immutable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select case
    when p_kind in ('credit', 'adjustment', 'payment') then coalesce(p_amount, 0)
    else 0
  end;
$$;

create or replace function guildops_v07.rm_ledger_remainder(p_kind text, p_amount bigint)
returns bigint
language sql
immutable
security definer
set search_path = guildops_v07, pg_temp
as $$
  select case when p_kind = 'remainder' then coalesce(p_amount, 0) else 0 end;
$$;

create or replace function guildops_v07.trg_rm_participations()
returns trigger
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_old_day date;
  v_new_day date;
begin
  if TG_OP = 'DELETE' then
    v_guild := OLD.guild_id;
    if OLD.status = 'present' then
      select rm_seoul_day(e.happened_at) into v_old_day
      from events e
      where e.id = OLD.event_id;
      perform rm_touch_character_day(OLD.guild_id, OLD.character_id, v_old_day, -1, 0, 0);
    end if;
    perform rm_bump_version(v_guild);
    return OLD;
  end if;

  v_guild := NEW.guild_id;
  if TG_OP = 'UPDATE' and OLD.status = 'present' then
    select rm_seoul_day(e.happened_at) into v_old_day
    from events e
    where e.id = OLD.event_id;
    perform rm_touch_character_day(OLD.guild_id, OLD.character_id, v_old_day, -1, 0, 0);
  end if;
  if NEW.status = 'present' then
    select rm_seoul_day(e.happened_at) into v_new_day
    from events e
    where e.id = NEW.event_id;
    perform rm_touch_character_day(NEW.guild_id, NEW.character_id, v_new_day, 1, 0, 0);
  end if;
  perform rm_bump_version(v_guild);
  return NEW;
end;
$$;

create or replace function guildops_v07.trg_rm_ledger_entries()
returns trigger
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_day date;
begin
  if TG_OP = 'DELETE' then
    v_guild := OLD.guild_id;
    v_day := rm_seoul_day(OLD.created_at);
    perform rm_touch_character_day(
      OLD.guild_id,
      OLD.character_id,
      v_day,
      0,
      -rm_ledger_share(OLD.kind, OLD.amount_minor),
      -rm_ledger_char_bank(OLD.kind, OLD.amount_minor)
    );
    perform rm_touch_guild_day(
      OLD.guild_id,
      v_day,
      0,
      -rm_ledger_share(OLD.kind, OLD.amount_minor),
      -rm_ledger_remainder(OLD.kind, OLD.amount_minor),
      -coalesce(OLD.amount_minor, 0)
    );
    perform rm_touch_character_bank(
      OLD.guild_id,
      OLD.character_id,
      -rm_ledger_char_bank(OLD.kind, OLD.amount_minor)
    );
    perform rm_bump_version(v_guild);
    return OLD;
  end if;

  if TG_OP = 'UPDATE' then
    v_day := rm_seoul_day(OLD.created_at);
    perform rm_touch_character_day(
      OLD.guild_id,
      OLD.character_id,
      v_day,
      0,
      -rm_ledger_share(OLD.kind, OLD.amount_minor),
      -rm_ledger_char_bank(OLD.kind, OLD.amount_minor)
    );
    perform rm_touch_guild_day(
      OLD.guild_id,
      v_day,
      0,
      -rm_ledger_share(OLD.kind, OLD.amount_minor),
      -rm_ledger_remainder(OLD.kind, OLD.amount_minor),
      -coalesce(OLD.amount_minor, 0)
    );
    perform rm_touch_character_bank(
      OLD.guild_id,
      OLD.character_id,
      -rm_ledger_char_bank(OLD.kind, OLD.amount_minor)
    );
  end if;

  v_guild := NEW.guild_id;
  v_day := rm_seoul_day(NEW.created_at);
  perform rm_touch_character_day(
    NEW.guild_id,
    NEW.character_id,
    v_day,
    0,
    rm_ledger_share(NEW.kind, NEW.amount_minor),
    rm_ledger_char_bank(NEW.kind, NEW.amount_minor)
  );
  perform rm_touch_guild_day(
    NEW.guild_id,
    v_day,
    0,
    rm_ledger_share(NEW.kind, NEW.amount_minor),
    rm_ledger_remainder(NEW.kind, NEW.amount_minor),
    coalesce(NEW.amount_minor, 0)
  );
  perform rm_touch_character_bank(
    NEW.guild_id,
    NEW.character_id,
    rm_ledger_char_bank(NEW.kind, NEW.amount_minor)
  );
  perform rm_bump_version(v_guild);
  return NEW;
end;
$$;

create or replace function guildops_v07.trg_rm_events()
returns trigger
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_old_day date;
  v_new_day date;
  rec record;
begin
  if TG_OP = 'DELETE' then
    v_guild := OLD.guild_id;
    v_old_day := rm_seoul_day(OLD.happened_at);
    perform rm_touch_guild_day(OLD.guild_id, v_old_day, -1, 0, 0, 0);
    perform rm_bump_version(v_guild);
    return OLD;
  end if;

  if TG_OP = 'UPDATE' then
    v_old_day := rm_seoul_day(OLD.happened_at);
    v_new_day := rm_seoul_day(NEW.happened_at);
    if v_old_day is distinct from v_new_day then
      perform rm_touch_guild_day(OLD.guild_id, v_old_day, -1, 0, 0, 0);
      perform rm_touch_guild_day(NEW.guild_id, v_new_day, 1, 0, 0, 0);
      for rec in
        select p.character_id
        from participations p
        where p.event_id = NEW.id
          and p.status = 'present'
      loop
        perform rm_touch_character_day(OLD.guild_id, rec.character_id, v_old_day, -1, 0, 0);
        perform rm_touch_character_day(NEW.guild_id, rec.character_id, v_new_day, 1, 0, 0);
      end loop;
    end if;
    perform rm_bump_version(NEW.guild_id);
    return NEW;
  end if;

  v_guild := NEW.guild_id;
  v_new_day := rm_seoul_day(NEW.happened_at);
  perform rm_touch_guild_day(NEW.guild_id, v_new_day, 1, 0, 0, 0);
  perform rm_bump_version(v_guild);
  return NEW;
end;
$$;

create or replace function guildops_v07.trg_rm_settlement_runs()
returns trigger
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if TG_OP = 'DELETE' then
    perform rm_bump_version(OLD.guild_id);
    return OLD;
  end if;
  perform rm_bump_version(NEW.guild_id);
  return NEW;
end;
$$;

create or replace function guildops_v07.trg_rm_combat_power_snapshots()
returns trigger
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if TG_OP = 'DELETE' then
    perform rm_refresh_character_power(OLD.guild_id, OLD.character_id);
    perform rm_bump_version(OLD.guild_id);
    return OLD;
  end if;
  if TG_OP = 'UPDATE' then
    perform rm_refresh_character_power(OLD.guild_id, OLD.character_id);
    if (NEW.character_id, NEW.guild_id) is distinct from (OLD.character_id, OLD.guild_id) then
      perform rm_refresh_character_power(NEW.guild_id, NEW.character_id);
    end if;
    perform rm_bump_version(NEW.guild_id);
    return NEW;
  end if;
  perform rm_refresh_character_power(NEW.guild_id, NEW.character_id);
  perform rm_bump_version(NEW.guild_id);
  return NEW;
end;
$$;

drop trigger if exists trg_rm_participations on guildops_v07.participations;
create trigger trg_rm_participations
  after insert or update or delete on guildops_v07.participations
  for each row
  execute function guildops_v07.trg_rm_participations();

drop trigger if exists trg_rm_ledger_entries on guildops_v07.ledger_entries;
create trigger trg_rm_ledger_entries
  after insert or update or delete on guildops_v07.ledger_entries
  for each row
  execute function guildops_v07.trg_rm_ledger_entries();

drop trigger if exists trg_rm_events on guildops_v07.events;
create trigger trg_rm_events
  after insert or update or delete on guildops_v07.events
  for each row
  execute function guildops_v07.trg_rm_events();

drop trigger if exists trg_rm_settlement_runs on guildops_v07.settlement_runs;
create trigger trg_rm_settlement_runs
  after insert or update or delete on guildops_v07.settlement_runs
  for each row
  execute function guildops_v07.trg_rm_settlement_runs();

drop trigger if exists trg_rm_combat_power_snapshots on guildops_v07.combat_power_snapshots;
create trigger trg_rm_combat_power_snapshots
  after insert or update or delete on guildops_v07.combat_power_snapshots
  for each row
  execute function guildops_v07.trg_rm_combat_power_snapshots();

create or replace function guildops_v07.rebuild_read_models(p_guild uuid)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_guild is null then
    return;
  end if;

  delete from rm_character_day where guild_id = p_guild;
  delete from rm_guild_day where guild_id = p_guild;
  delete from rm_character_power where guild_id = p_guild;
  delete from rm_character_bank where guild_id = p_guild;

  insert into rm_character_day (
    guild_id, character_id, day, attend_n, share_posted_minor, bank_delta_minor
  )
  select
    p.guild_id,
    p.character_id,
    rm_seoul_day(e.happened_at),
    count(*)::int,
    0,
    0
  from participations p
  join events e on e.id = p.event_id
  where p.guild_id = p_guild
    and p.status = 'present'
  group by p.guild_id, p.character_id, rm_seoul_day(e.happened_at);

  insert into rm_character_day (
    guild_id, character_id, day, attend_n, share_posted_minor, bank_delta_minor
  )
  select
    le.guild_id,
    le.character_id,
    rm_seoul_day(le.created_at),
    0,
    coalesce(sum(rm_ledger_share(le.kind, le.amount_minor)), 0),
    coalesce(sum(rm_ledger_char_bank(le.kind, le.amount_minor)), 0)
  from ledger_entries le
  where le.guild_id = p_guild
    and le.character_id is not null
  group by le.guild_id, le.character_id, rm_seoul_day(le.created_at)
  on conflict (guild_id, character_id, day) do update
    set share_posted_minor = excluded.share_posted_minor,
        bank_delta_minor = excluded.bank_delta_minor;

  insert into rm_guild_day (
    guild_id, day, events_n, posted_minor, remainder_minor, bank_delta_minor
  )
  select
    e.guild_id,
    rm_seoul_day(e.happened_at),
    count(*)::int,
    0,
    0,
    0
  from events e
  where e.guild_id = p_guild
  group by e.guild_id, rm_seoul_day(e.happened_at);

  insert into rm_guild_day (
    guild_id, day, events_n, posted_minor, remainder_minor, bank_delta_minor
  )
  select
    le.guild_id,
    rm_seoul_day(le.created_at),
    0,
    coalesce(sum(rm_ledger_share(le.kind, le.amount_minor)), 0),
    coalesce(sum(rm_ledger_remainder(le.kind, le.amount_minor)), 0),
    coalesce(sum(le.amount_minor), 0)
  from ledger_entries le
  where le.guild_id = p_guild
  group by le.guild_id, rm_seoul_day(le.created_at)
  on conflict (guild_id, day) do update
    set posted_minor = excluded.posted_minor,
        remainder_minor = excluded.remainder_minor,
        bank_delta_minor = excluded.bank_delta_minor;

  insert into rm_character_power (guild_id, character_id, value, measured_at)
  select s.guild_id, s.character_id, s.value, s.measured_at
  from (
    select distinct on (cps.character_id)
      cps.guild_id, cps.character_id, cps.value, cps.measured_at
    from combat_power_snapshots cps
    where cps.guild_id = p_guild
    order by cps.character_id, cps.measured_at desc, cps.id desc
  ) s;

  insert into rm_character_bank (guild_id, character_id, balance_minor)
  select
    le.guild_id,
    le.character_id,
    coalesce(sum(rm_ledger_char_bank(le.kind, le.amount_minor)), 0)
  from ledger_entries le
  where le.guild_id = p_guild
    and le.character_id is not null
  group by le.guild_id, le.character_id;

  perform rm_bump_version(p_guild);
end;
$$;

revoke all on function guildops_v07.rm_seoul_day(timestamptz) from public;
revoke all on function guildops_v07.rm_bump_version(uuid) from public;
revoke all on function guildops_v07.rm_touch_character_day(uuid, uuid, date, int, bigint, bigint) from public;
revoke all on function guildops_v07.rm_touch_guild_day(uuid, date, int, bigint, bigint, bigint) from public;
revoke all on function guildops_v07.rm_touch_character_bank(uuid, uuid, bigint) from public;
revoke all on function guildops_v07.rm_refresh_character_power(uuid, uuid) from public;
revoke all on function guildops_v07.rm_ledger_share(text, bigint) from public;
revoke all on function guildops_v07.rm_ledger_char_bank(text, bigint) from public;
revoke all on function guildops_v07.rm_ledger_remainder(text, bigint) from public;
revoke all on function guildops_v07.trg_rm_participations() from public;
revoke all on function guildops_v07.trg_rm_ledger_entries() from public;
revoke all on function guildops_v07.trg_rm_events() from public;
revoke all on function guildops_v07.trg_rm_settlement_runs() from public;
revoke all on function guildops_v07.trg_rm_combat_power_snapshots() from public;
revoke all on function guildops_v07.rebuild_read_models(uuid) from public;

do $$
declare
  g uuid;
begin
  for g in select id from guildops_v07.guilds
  loop
    perform guildops_v07.rebuild_read_models(g);
  end loop;
end
$$;
