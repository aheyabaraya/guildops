-- 032: reject a settlement draft (the approver's "반려"). Synthetic tests only until min applies it.
-- Rules match the fixture: approver only (membership role), a reason is required, the maker cannot reject
-- their own draft, and only a draft can be rejected. A rejected draft leaves the pending list (face_read
-- lists only draft and approved). For a calc draft the function returns the calc params; the caller puts the
-- record cells back and rolls the whole thing back if that fails.

alter table guildops_v07.settlement_runs
  add column if not exists rejected_by uuid references guildops_v07.users(id),
  add column if not exists rejected_at timestamptz,
  add column if not exists reject_reason text;

alter table guildops_v07.settlement_runs
  drop constraint if exists settlement_runs_status_check;
alter table guildops_v07.settlement_runs
  add constraint settlement_runs_status_check check (status in ('draft', 'approved', 'posted', 'rejected'));

alter table guildops_v07.settlement_runs
  drop constraint if exists settlement_runs_rejected_check;
alter table guildops_v07.settlement_runs
  add constraint settlement_runs_rejected_check check (
    status <> 'rejected' or (rejected_by is not null and rejected_at is not null and length(reject_reason) > 0)
  );

create or replace function guildops_v07.reject_settlement_draft(p_run_id uuid, p_actor uuid, p_reason text)
returns jsonb
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$
declare
  v_run settlement_runs%rowtype;
  v_role text;
  v_reason text := left(trim(coalesce(p_reason, '')), 200);
begin
  select * into v_run from settlement_runs where id = p_run_id;
  if v_run.id is null then
    raise exception 'run_missing';
  end if;
  select m.role into v_role
  from memberships m
  where m.user_id = p_actor and m.guild_id = v_run.guild_id
  limit 1;
  if v_role is distinct from 'approver' then
    raise exception 'not_approver';
  end if;
  if p_actor is not distinct from v_run.created_by then
    raise exception 'same_person';
  end if;
  if length(v_reason) = 0 then
    raise exception 'reason_required';
  end if;
  if v_run.status is distinct from 'draft' then
    raise exception 'settlement_not_draft';
  end if;
  update settlement_runs
  set status = 'rejected', rejected_by = p_actor, rejected_at = now(), reject_reason = v_reason
  where id = p_run_id;
  return jsonb_build_object('params', v_run.params, 'status', 'rejected');
end;
$$;

revoke all on function guildops_v07.reject_settlement_draft(uuid, uuid, text) from public;
grant execute on function guildops_v07.reject_settlement_draft(uuid, uuid, text) to guildops_app;
