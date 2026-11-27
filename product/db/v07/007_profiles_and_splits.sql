-- Game profile columns and split functions for guildops_v07 on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Amounts are bigint minimum units. Remainder goes to the guild.
-- Split functions are security invoker. Input-cell weights (D14) for sheet_formula v1.

alter table guildops_v07.games
  add column if not exists power_name text not null default '전투력';
alter table guildops_v07.games
  add column if not exists power_unit text not null default '';

alter table guildops_v07.game_grades
  add column if not exists rank integer not null default 0;
alter table guildops_v07.game_grades
  add column if not exists color_hint text not null default 'unspecified';

alter table guildops_v07.game_item_categories
  add column if not exists priority_rule_default text not null default 'none';

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'game_item_categories_priority_rule_default_check'
  ) then
    alter table guildops_v07.game_item_categories
      add constraint game_item_categories_priority_rule_default_check
      check (priority_rule_default in ('none', 'combat_power', 'class', 'queue'));
  end if;
end
$$;

alter table guildops_v07.game_classes
  add column if not exists role text not null default 'dealer';

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'game_classes_role_check'
  ) then
    alter table guildops_v07.game_classes
      add constraint game_classes_role_check
      check (role in ('tank', 'healer', 'dealer', 'support'));
  end if;
end
$$;

alter table guildops_v07.guild_policies
  add column if not exists params jsonb not null default '{}'::jsonb;

alter table guildops_v07.settlement_runs
  add column if not exists params jsonb not null default '{}'::jsonb;
alter table guildops_v07.settlement_runs
  add column if not exists power_snapshot_ids bigint[] not null default '{}';
alter table guildops_v07.settlement_runs
  add column if not exists posted_idem_key text;

create unique index if not exists settlement_runs_posted_idem_key_uidx
  on guildops_v07.settlement_runs (posted_idem_key)
  where posted_idem_key is not null;

alter table guildops_v07.settlement_lines
  alter column character_id drop not null;

alter table guildops_v07.settlement_lines
  add column if not exists kind text not null default 'credit';

alter table guildops_v07.settlement_lines
  drop constraint if exists settlement_lines_kind_check;
alter table guildops_v07.settlement_lines
  add constraint settlement_lines_kind_check
  check (kind in ('credit', 'remainder'));

alter table guildops_v07.settlement_lines
  drop constraint if exists settlement_lines_kind_character_check;
alter table guildops_v07.settlement_lines
  add constraint settlement_lines_kind_character_check
  check (
    (kind = 'credit' and character_id is not null)
    or (kind = 'remainder' and character_id is null)
  );

create unique index if not exists settlement_lines_one_remainder_per_run
  on guildops_v07.settlement_lines (run_id)
  where kind = 'remainder';

create or replace function guildops_v07.split_equal(p_budget bigint, p_n int)
returns table (each_minor bigint, remainder_minor bigint)
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_each bigint;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  if p_n is null or p_n <= 0 then
    raise exception 'n_required';
  end if;
  v_each := p_budget / p_n;
  return query select v_each, p_budget - v_each * p_n;
end;
$$;

create or replace function guildops_v07.split_by_power(p_budget bigint, p_powers bigint[])
returns table (idx int, share_minor bigint, remainder_minor bigint)
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_n int;
  v_sum bigint := 0;
  v_i int;
  v_p bigint;
  v_share bigint;
  v_shares bigint[] := '{}';
  v_rem bigint;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  v_n := coalesce(array_length(p_powers, 1), 0);
  if v_n = 0 then
    raise exception 'missing_power';
  end if;
  for v_i in 1 .. v_n loop
    v_p := p_powers[v_i];
    if v_p is null or v_p = 0 then
      raise exception 'missing_power';
    end if;
    v_sum := v_sum + v_p;
  end loop;
  v_rem := p_budget;
  for v_i in 1 .. v_n loop
    v_share := floor(p_budget::numeric * p_powers[v_i] / v_sum)::bigint;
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

create or replace function guildops_v07.split_custom_pct(p_budget bigint, p_pcts numeric[])
returns table (idx int, share_minor bigint, remainder_minor bigint)
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_n int;
  v_sum numeric;
  v_i int;
  v_share bigint;
  v_shares bigint[] := '{}';
  v_rem bigint;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  v_n := coalesce(array_length(p_pcts, 1), 0);
  select coalesce(sum(x), 0) into v_sum from unnest(p_pcts) as x;
  if v_n = 0 or v_sum is distinct from 100::numeric then
    raise exception 'pct_not_100';
  end if;
  v_rem := p_budget;
  for v_i in 1 .. v_n loop
    v_share := floor(p_budget::numeric * p_pcts[v_i] / 100)::bigint;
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

create or replace function guildops_v07.split_sheet_formula(
  p_budget bigint,
  p_params jsonb,
  p_rows jsonb
)
returns table (idx int, share_minor bigint, remainder_minor bigint)
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_w_part numeric;
  v_w_pow numeric;
  v_n int;
  v_i int;
  v_elem jsonb;
  v_part numeric;
  v_power numeric;
  v_power_sum numeric := 0;
  v_score numeric;
  v_score_sum numeric := 0;
  v_scores numeric[] := '{}';
  v_share bigint;
  v_shares bigint[] := '{}';
  v_rem bigint;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  if p_params is null or jsonb_typeof(p_params) <> 'object' then
    raise exception 'formula_unresolved';
  end if;
  if p_rows is null or jsonb_typeof(p_rows) <> 'array' then
    raise exception 'formula_unresolved';
  end if;
  v_w_part := coalesce(
    (p_params->>'w_participation')::numeric,
    (p_params->>'adopted_attendance')::numeric
  );
  v_w_pow := coalesce(
    (p_params->>'w_power')::numeric,
    (p_params->>'adopted_power')::numeric
  );
  if v_w_part is null and v_w_pow is null then
    raise exception 'formula_unresolved';
  end if;
  v_w_part := coalesce(v_w_part, 0);
  v_w_pow := coalesce(v_w_pow, 0);
  if v_w_part = 0 and v_w_pow = 0 then
    raise exception 'formula_unresolved';
  end if;
  v_n := jsonb_array_length(p_rows);
  if v_n is null or v_n = 0 then
    raise exception 'formula_unresolved';
  end if;
  for v_i in 0 .. v_n - 1 loop
    v_elem := p_rows -> v_i;
    v_power := nullif(v_elem->>'power', '')::numeric;
    if v_w_pow <> 0 and (v_power is null or v_power = 0) then
      raise exception 'missing_power';
    end if;
    v_power_sum := v_power_sum + coalesce(v_power, 0);
  end loop;
  if v_w_pow <> 0 and v_power_sum = 0 then
    raise exception 'missing_power';
  end if;
  for v_i in 0 .. v_n - 1 loop
    v_elem := p_rows -> v_i;
    v_part := coalesce(nullif(v_elem->>'participation', '')::numeric, 0);
    v_power := coalesce(nullif(v_elem->>'power', '')::numeric, 0);
    v_score := v_w_part * v_part
      + case
          when v_power_sum = 0 then 0
          else v_w_pow * (v_power / v_power_sum)
        end;
    v_scores := v_scores || v_score;
    v_score_sum := v_score_sum + v_score;
  end loop;
  if v_score_sum = 0 then
    raise exception 'formula_unresolved';
  end if;
  v_rem := p_budget;
  for v_i in 1 .. v_n loop
    v_share := floor(p_budget::numeric * v_scores[v_i] / v_score_sum)::bigint;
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

create or replace function guildops_v07.create_split_draft(
  p_event_id uuid,
  p_method text,
  p_budget bigint,
  p_author uuid,
  p_extra jsonb default '{}'::jsonb
)
returns uuid
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_run uuid;
  v_session uuid;
  v_n int;
  v_i int;
  v_each bigint;
  v_rem bigint := 0;
  v_ids uuid[] := '{}';
  v_powers bigint[] := '{}';
  v_pcts numeric[] := '{}';
  v_shares bigint[] := '{}';
  v_snap_ids bigint[] := '{}';
  v_params jsonb := coalesce(p_extra, '{}'::jsonb);
  v_formula jsonb;
  v_rows jsonb := '[]'::jsonb;
  v_cid uuid;
  v_sid bigint;
  v_pval bigint;
  v_share bigint;
begin
  if p_budget is null or p_budget < 0 then
    raise exception 'budget_negative';
  end if;
  if p_method is null or p_method not in ('equal_split', 'combat_power', 'sheet_formula', 'custom') then
    raise exception 'method_unknown';
  end if;
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_author then
    raise exception 'author_mismatch';
  end if;
  select e.guild_id into v_guild from events e where e.id = p_event_id;
  if v_guild is null then
    raise exception 'event_missing';
  end if;
  select coalesce(array_agg(p.character_id order by p.character_id), array[]::uuid[])
    into v_ids
  from participations p
  where p.event_id = p_event_id and p.status = 'present';
  v_n := coalesce(array_length(v_ids, 1), 0);
  if v_n = 0 then
    raise exception 'participants_required';
  end if;

  if p_method = 'equal_split' then
    select s.each_minor, s.remainder_minor into v_each, v_rem
    from split_equal(p_budget, v_n) s;
    for v_i in 1 .. v_n loop
      v_shares := v_shares || v_each;
    end loop;
  elsif p_method = 'combat_power' then
    foreach v_cid in array v_ids loop
      v_sid := null;
      v_pval := null;
      select s.id, s.value into v_sid, v_pval
      from combat_power_snapshots s
      where s.character_id = v_cid and s.guild_id = v_guild
      order by s.measured_at desc, s.id desc
      limit 1;
      v_powers := v_powers || v_pval;
      if v_sid is not null then
        v_snap_ids := v_snap_ids || v_sid;
      end if;
    end loop;
    select array_agg(s.share_minor order by s.idx), max(s.remainder_minor)
      into v_shares, v_rem
    from split_by_power(p_budget, v_powers) s;
  elsif p_method = 'custom' then
    if jsonb_typeof(v_params->'pcts') is distinct from 'array' then
      raise exception 'pct_not_100';
    end if;
    select coalesce(array_agg(x::numeric), array[]::numeric[])
      into v_pcts
    from jsonb_array_elements_text(v_params->'pcts') as x;
    if coalesce(array_length(v_pcts, 1), 0) <> v_n then
      raise exception 'pct_not_100';
    end if;
    select array_agg(s.share_minor order by s.idx), max(s.remainder_minor)
      into v_shares, v_rem
    from split_custom_pct(p_budget, v_pcts) s;
  else
    if v_params = '{}'::jsonb then
      v_formula := coalesce(
        (select gp.params from guild_policies gp where gp.guild_id = v_guild),
        '{}'::jsonb
      );
    elsif v_params ? 'params' then
      v_formula := v_params->'params';
    else
      v_formula := v_params;
    end if;
    v_params := v_formula;
    for v_i in 1 .. v_n loop
      v_pval := null;
      select s.value into v_pval
      from combat_power_snapshots s
      where s.character_id = v_ids[v_i] and s.guild_id = v_guild
      order by s.measured_at desc, s.id desc
      limit 1;
      v_rows := v_rows || jsonb_build_array(
        jsonb_build_object(
          'character_id', v_ids[v_i],
          'participation', 1,
          'power', v_pval
        )
      );
    end loop;
    select array_agg(s.share_minor order by s.idx), max(s.remainder_minor)
      into v_shares, v_rem
    from split_sheet_formula(p_budget, v_formula, v_rows) s;
  end if;

  insert into settlement_runs (
    guild_id, event_id, status, method, budget_minor, remainder_minor,
    created_by, params, power_snapshot_ids
  ) values (
    v_guild, p_event_id, 'draft', p_method, p_budget, coalesce(v_rem, 0),
    p_author, coalesce(v_params, '{}'::jsonb), coalesce(v_snap_ids, '{}')
  ) returning id into v_run;

  for v_i in 1 .. v_n loop
    v_share := v_shares[v_i];
    insert into settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
    values (v_guild, v_run, v_ids[v_i], v_share, 'credit');
  end loop;
  insert into settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
  values (v_guild, v_run, null, coalesce(v_rem, 0), 'remainder');
  return v_run;
end;
$$;

create or replace function guildops_v07.approve_settlement(p_run_id uuid, p_approver uuid)
returns void
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_author uuid;
  v_status text;
begin
  select created_by, status into v_author, v_status
  from settlement_runs
  where id = p_run_id;
  if v_author is null then
    raise exception 'run_missing';
  end if;
  if p_approver is not distinct from v_author then
    raise exception 'approver_must_differ';
  end if;
  if v_status is distinct from 'draft' then
    raise exception 'settlement_not_draft';
  end if;
  update settlement_runs
  set status = 'approved', approved_by = p_approver
  where id = p_run_id;
end;
$$;

create or replace function guildops_v07.post_settlement(p_run_id uuid, p_idem_key text)
returns bigint
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_run settlement_runs%rowtype;
  v_count bigint;
begin
  select * into v_run from settlement_runs where id = p_run_id;
  if not found then
    raise exception 'run_missing';
  end if;
  if v_run.status = 'posted' then
    select count(*) into v_count from ledger_entries where run_id = p_run_id;
    return v_count;
  end if;
  if v_run.status is distinct from 'approved' then
    raise exception 'settlement_not_approved';
  end if;
  insert into ledger_entries (guild_id, run_id, character_id, amount_minor, kind)
  select sl.guild_id, sl.run_id, sl.character_id, sl.amount_minor, sl.kind
  from settlement_lines sl
  where sl.run_id = p_run_id
    and (sl.kind = 'credit' or sl.amount_minor > 0);
  update settlement_runs
  set status = 'posted', posted_idem_key = p_idem_key
  where id = p_run_id;
  select count(*) into v_count from ledger_entries where run_id = p_run_id;
  return v_count;
end;
$$;

revoke all on function guildops_v07.split_equal(bigint, integer) from public;
revoke all on function guildops_v07.split_by_power(bigint, bigint[]) from public;
revoke all on function guildops_v07.split_custom_pct(bigint, numeric[]) from public;
revoke all on function guildops_v07.split_sheet_formula(bigint, jsonb, jsonb) from public;
revoke all on function guildops_v07.create_split_draft(uuid, text, bigint, uuid, jsonb) from public;
revoke all on function guildops_v07.approve_settlement(uuid, uuid) from public;
revoke all on function guildops_v07.post_settlement(uuid, text) from public;

grant execute on function guildops_v07.split_equal(bigint, integer) to guildops_app;
grant execute on function guildops_v07.split_by_power(bigint, bigint[]) to guildops_app;
grant execute on function guildops_v07.split_custom_pct(bigint, numeric[]) to guildops_app;
grant execute on function guildops_v07.split_sheet_formula(bigint, jsonb, jsonb) to guildops_app;
grant execute on function guildops_v07.create_split_draft(uuid, text, bigint, uuid, jsonb) to guildops_app;
grant execute on function guildops_v07.approve_settlement(uuid, uuid) to guildops_app;
grant execute on function guildops_v07.post_settlement(uuid, text) to guildops_app;

grant insert, update on guildops_v07.settlement_runs to guildops_app;
grant insert on guildops_v07.settlement_lines to guildops_app;
grant insert on guildops_v07.ledger_entries to guildops_app;
grant insert on guildops_v07.participations to guildops_app;
grant usage, select on all sequences in schema guildops_v07 to guildops_app;

drop policy if exists app_select on guildops_v07.settlement_runs;
create policy app_select on guildops_v07.settlement_runs
  for select
  to guildops_app
  using (
    (
      guild_id in (select id from guildops_v07.guilds where is_demo)
      or guild_id in (
        select m.guild_id
        from guildops_v07.memberships m
        where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
      )
    )
    and (
      status = 'posted'
      or exists (
        select 1
        from guildops_v07.memberships m
        where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
          and m.guild_id = settlement_runs.guild_id
          and m.role in ('operator', 'approver')
      )
    )
  );

drop policy if exists app_select on guildops_v07.settlement_lines;
create policy app_select on guildops_v07.settlement_lines
  for select
  to guildops_app
  using (
    (
      guild_id in (select id from guildops_v07.guilds where is_demo)
      or guild_id in (
        select m.guild_id
        from guildops_v07.memberships m
        where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
      )
    )
    and exists (
      select 1
      from guildops_v07.settlement_runs r
      where r.id = settlement_lines.run_id
        and (
          r.status = 'posted'
          or exists (
            select 1
            from guildops_v07.memberships m
            where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
              and m.guild_id = r.guild_id
              and m.role in ('operator', 'approver')
          )
        )
    )
  );

drop policy if exists demo_select on guildops_v07.settlement_runs;
create policy demo_select on guildops_v07.settlement_runs
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    and status = 'posted'
  );

drop policy if exists demo_select on guildops_v07.settlement_lines;
create policy demo_select on guildops_v07.settlement_lines
  for select
  using (
    guild_id in (select id from guildops_v07.guilds where is_demo)
    and exists (
      select 1
      from guildops_v07.settlement_runs r
      where r.id = settlement_lines.run_id and r.status = 'posted'
    )
  );

drop policy if exists operator_insert on guildops_v07.settlement_runs;
create policy operator_insert on guildops_v07.settlement_runs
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

drop policy if exists operator_insert on guildops_v07.settlement_lines;
create policy operator_insert on guildops_v07.settlement_lines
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

drop policy if exists operator_insert on guildops_v07.participations;
create policy operator_insert on guildops_v07.participations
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

drop policy if exists approver_update on guildops_v07.settlement_runs;
create policy approver_update on guildops_v07.settlement_runs
  for update
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('approver', 'operator')
        and not g.is_demo
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('approver', 'operator')
        and not g.is_demo
    )
  );

drop policy if exists approver_insert on guildops_v07.ledger_entries;
create policy approver_insert on guildops_v07.ledger_entries
  for insert
  to guildops_app
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      join guildops_v07.guilds g on g.id = m.guild_id
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('approver', 'operator')
        and not g.is_demo
    )
  );
