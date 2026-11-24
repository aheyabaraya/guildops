-- Sheet intake tabs for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Parsed cells are immutable. Unplaced tabs cannot commit.

create table if not exists guildops_v07.sheet_intakes (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  workbook_hash bytea not null,
  file_name text not null,
  status text not null check (status in ('preview','committed')),
  created_by uuid not null,
  created_at timestamptz not null default now(),
  committed_at timestamptz,
  unique (guild_id, id)
);

create table if not exists guildops_v07.sheet_tabs (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  intake_id uuid not null,
  tab_index int not null,
  tab_name text not null,
  area text not null check (area in ('guild','bank','memo','source','unplaced')),
  proposed_area text not null,
  cells jsonb not null,
  tab_hash bytea not null,
  unique (intake_id, tab_index),
  foreign key (guild_id, intake_id) references guildops_v07.sheet_intakes(guild_id, id)
);

create table if not exists guildops_v07.roster_proposals (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  intake_id uuid not null,
  name text not null,
  status text not null check (status in ('proposed','accepted','rejected')),
  decided_by uuid,
  foreign key (guild_id, intake_id) references guildops_v07.sheet_intakes(guild_id, id)
);

create index if not exists sheet_intakes_guild_status_idx
  on guildops_v07.sheet_intakes (guild_id, status);

create index if not exists sheet_tabs_guild_intake_idx
  on guildops_v07.sheet_tabs (guild_id, intake_id);

create index if not exists roster_proposals_guild_intake_idx
  on guildops_v07.roster_proposals (guild_id, intake_id);

alter table guildops_v07.sheet_intakes enable row level security;
alter table guildops_v07.sheet_tabs enable row level security;
alter table guildops_v07.roster_proposals enable row level security;

grant select, insert on guildops_v07.sheet_intakes to guildops_app;
grant select, insert on guildops_v07.sheet_tabs to guildops_app;
grant select, insert on guildops_v07.roster_proposals to guildops_app;
grant update (status, committed_at) on guildops_v07.sheet_intakes to guildops_app;
grant update (area) on guildops_v07.sheet_tabs to guildops_app;
grant update (status, decided_by) on guildops_v07.roster_proposals to guildops_app;
grant insert on guildops_v07.characters to guildops_app;
grant insert, update on guildops_v07.guild_policies to guildops_app;
grant usage, select on all sequences in schema guildops_v07 to guildops_app;

revoke update (cells, tab_hash) on guildops_v07.sheet_tabs from guildops_app;

create or replace function guildops_v07.sheet_tabs_immutable_cells()
returns trigger
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
begin
  if new.cells is distinct from old.cells or new.tab_hash is distinct from old.tab_hash then
    raise exception 'sheet_tab_immutable';
  end if;
  return new;
end;
$$;

drop trigger if exists sheet_tabs_immutable_cells on guildops_v07.sheet_tabs;
create trigger sheet_tabs_immutable_cells
  before update on guildops_v07.sheet_tabs
  for each row
  execute function guildops_v07.sheet_tabs_immutable_cells();

create or replace function guildops_v07.intake_set_area(
  p_intake uuid,
  p_tab_index int,
  p_area text,
  p_actor uuid
)
returns void
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_status text;
begin
  if p_actor is distinct from nullif(current_setting('app.user_id', true), '')::uuid then
    raise exception 'intake_not_operator';
  end if;
  if p_area not in ('guild', 'bank', 'memo', 'source') then
    raise exception 'intake_bad_area';
  end if;
  select guild_id, status into v_guild, v_status
  from sheet_intakes
  where id = p_intake;
  if v_guild is null then
    raise exception 'intake_missing';
  end if;
  if v_status is distinct from 'preview' then
    raise exception 'intake_not_preview';
  end if;
  if not exists (
    select 1
    from memberships m
    join guilds g on g.id = m.guild_id
    where m.user_id = p_actor
      and m.guild_id = v_guild
      and m.role = 'operator'
      and not g.is_demo
  ) then
    raise exception 'intake_not_operator';
  end if;
  update sheet_tabs
  set area = p_area
  where intake_id = p_intake
    and tab_index = p_tab_index;
  if not found then
    raise exception 'intake_tab_missing';
  end if;
end;
$$;

create or replace function guildops_v07.intake_commit(
  p_intake uuid,
  p_actor uuid
)
returns void
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_status text;
  v_unplaced int;
begin
  if p_actor is distinct from nullif(current_setting('app.user_id', true), '')::uuid then
    raise exception 'intake_not_operator';
  end if;
  select guild_id, status into v_guild, v_status
  from sheet_intakes
  where id = p_intake;
  if v_guild is null then
    raise exception 'intake_missing';
  end if;
  if v_status is distinct from 'preview' then
    raise exception 'intake_not_preview';
  end if;
  if not exists (
    select 1
    from memberships m
    join guilds g on g.id = m.guild_id
    where m.user_id = p_actor
      and m.guild_id = v_guild
      and m.role = 'operator'
      and not g.is_demo
  ) then
    raise exception 'intake_not_operator';
  end if;
  select count(*) into v_unplaced
  from sheet_tabs
  where intake_id = p_intake
    and area = 'unplaced';
  if v_unplaced > 0 then
    raise exception 'intake_unplaced_tabs';
  end if;
  update sheet_intakes
  set status = 'committed',
      committed_at = now()
  where id = p_intake;
end;
$$;

revoke all on function guildops_v07.intake_set_area(uuid, integer, text, uuid) from public;
revoke all on function guildops_v07.intake_commit(uuid, uuid) from public;
revoke all on function guildops_v07.sheet_tabs_immutable_cells() from public;
grant execute on function guildops_v07.intake_set_area(uuid, integer, text, uuid) to guildops_app;
grant execute on function guildops_v07.intake_commit(uuid, uuid) to guildops_app;

drop policy if exists app_select on guildops_v07.sheet_intakes;
create policy app_select on guildops_v07.sheet_intakes
  for select
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
    and (
      status = 'committed'
      or exists (
        select 1
        from guildops_v07.memberships m
        where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
          and m.guild_id = sheet_intakes.guild_id
          and m.role = 'operator'
      )
    )
  );

drop policy if exists operator_insert on guildops_v07.sheet_intakes;
create policy operator_insert on guildops_v07.sheet_intakes
  for insert
  to guildops_app
  with check (
    created_by = nullif(current_setting('app.user_id', true), '')::uuid
    and guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists operator_update on guildops_v07.sheet_intakes;
create policy operator_update on guildops_v07.sheet_intakes
  for update
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists app_select on guildops_v07.sheet_tabs;
create policy app_select on guildops_v07.sheet_tabs
  for select
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
    and exists (
      select 1
      from guildops_v07.sheet_intakes i
      where i.id = sheet_tabs.intake_id
        and i.guild_id = sheet_tabs.guild_id
        and (
          i.status = 'committed'
          or exists (
            select 1
            from guildops_v07.memberships m
            where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
              and m.guild_id = sheet_tabs.guild_id
              and m.role = 'operator'
          )
        )
    )
  );

drop policy if exists operator_insert on guildops_v07.sheet_tabs;
create policy operator_insert on guildops_v07.sheet_tabs
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
    and exists (
      select 1
      from guildops_v07.sheet_intakes i
      where i.id = sheet_tabs.intake_id
        and i.guild_id = sheet_tabs.guild_id
    )
  );

drop policy if exists operator_update on guildops_v07.sheet_tabs;
create policy operator_update on guildops_v07.sheet_tabs
  for update
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
    and exists (
      select 1
      from guildops_v07.sheet_intakes i
      where i.id = sheet_tabs.intake_id
        and i.guild_id = sheet_tabs.guild_id
        and i.status = 'preview'
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists app_select on guildops_v07.roster_proposals;
create policy app_select on guildops_v07.roster_proposals
  for select
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
    )
    and exists (
      select 1
      from guildops_v07.sheet_intakes i
      where i.id = roster_proposals.intake_id
        and i.guild_id = roster_proposals.guild_id
        and (
          i.status = 'committed'
          or exists (
            select 1
            from guildops_v07.memberships m
            where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
              and m.guild_id = roster_proposals.guild_id
              and m.role = 'operator'
          )
        )
    )
  );

drop policy if exists operator_insert on guildops_v07.roster_proposals;
create policy operator_insert on guildops_v07.roster_proposals
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists operator_update on guildops_v07.roster_proposals;
create policy operator_update on guildops_v07.roster_proposals
  for update
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists operator_insert on guildops_v07.characters;
create policy operator_insert on guildops_v07.characters
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists operator_insert on guildops_v07.guild_policies;
create policy operator_insert on guildops_v07.guild_policies
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );

drop policy if exists operator_update on guildops_v07.guild_policies;
create policy operator_update on guildops_v07.guild_policies
  for update
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role = 'operator'
        and not g.is_demo
    )
  );
