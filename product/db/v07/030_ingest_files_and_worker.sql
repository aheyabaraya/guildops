-- 030: the work server reads uploaded workbooks and writes job results (stream A, SQL numbers 030-039).
-- Not applied remotely: min says when. Project ax-guildops, schema guildops_v07 only. Idempotent.
--
-- Flow: the platform (stream B) stores the uploaded .xlsx in ingest_files and queues an ingest_jobs row whose
-- workbook_ref is 'ingest_files:<file id>' (027). The work server claims the oldest queued job
-- (for update skip locked, one running job per guild), reads the bytes, runs the graph, writes step and result.
-- Rows hold ids, hashes, counts and codes; no cell values and no member names. The uploaded file is deleted
-- 24 hours after its job ends (D70 style); stale running jobs are queued again at most twice.
--
-- The work server connects as the role guildops_worker (execute on these functions only, no table access).

-- 1. issue kinds: 027 lists 20; the graph has 23 (policy_unresolved, policy_text_conflict, sibling_slot_mismatch)
alter table guildops_v07.ingest_issues drop constraint if exists ingest_issues_kind_check;
alter table guildops_v07.ingest_issues add constraint ingest_issues_kind_check check (kind in (
  'artifact_rejected', 'chain_mismatch', 'classification_failed', 'confirm_refused', 'external_value',
  'missing_tab_ref', 'model_failed', 'model_rejected', 'policy_text_conflict', 'policy_unresolved',
  'rejected_function', 'reupload_changed_tab', 'reupload_unchanged', 'review_missing', 'review_rejected',
  'service_input_drift', 'sibling_slot_mismatch', 'uncomparable_cell', 'unknown', 'unresolved_item', 'view_only_tab',
  'workbook_unreadable', 'wrong_cell'));

alter table guildops_v07.ingest_jobs add column if not exists attempts integer not null default 0;

-- 2. uploaded workbooks (private: no table grants to the app roles; the functions below are the only way in or out)
create table if not exists guildops_v07.ingest_files (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  size_bytes integer not null check (size_bytes > 0 and size_bytes <= 10485760),
  bytes bytea not null,
  uploaded_by text,
  uploaded_at timestamptz not null default now(),
  delete_after timestamptz not null default (now() + interval '7 days'),
  unique (guild_id, id),
  check (octet_length(bytes) = size_bytes)
);
create index if not exists ingest_files_delete_idx on guildops_v07.ingest_files (delete_after);
alter table guildops_v07.ingest_files enable row level security;
revoke all on table guildops_v07.ingest_files from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_app') then
    revoke all on table guildops_v07.ingest_files from guildops_app;
  end if;
end
$$;

-- 3. the worker role
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    create role guildops_worker nologin;
  end if;
end
$$;
grant usage on schema guildops_v07 to guildops_worker;

-- 4. claim the oldest queued job (one running job per guild), mark it running
create or replace function guildops_v07.ingest_claim_job(p_worker text)
returns table (
  job_id uuid, guild_id uuid, guild_slug text, game text, actor text, file_id uuid, fresh_classify boolean, rerun_of uuid
)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_id uuid;
begin
  if p_worker is null or p_worker !~ '^[a-z0-9_.:-]{1,60}$' then
    raise exception 'bad_worker';
  end if;
  select j.id into v_id
  from ingest_jobs j
  where j.status = 'queued'
    and not exists (select 1 from ingest_jobs r where r.guild_id = j.guild_id and r.status = 'running')
  order by j.created_at, j.id
  for update skip locked
  limit 1;
  if v_id is null then
    return;
  end if;
  update ingest_jobs set status = 'running', step = null, attempts = attempts + 1, updated_at = now() where id = v_id;
  return query
  select j.id, j.guild_id, g.slug, j.game, j.actor,
         nullif(substring(j.workbook_ref from '^ingest_files:([0-9a-f-]{36})$'), '')::uuid,
         j.fresh_classify, j.rerun_of
  from ingest_jobs j join guilds g on g.id = j.guild_id
  where j.id = v_id;
end;
$$;

-- 5. the bytes of the claimed job's workbook (only while the job is running)
create or replace function guildops_v07.ingest_job_file(p_job uuid)
returns table (sha256 text, bytes bytea)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  return query
  select f.sha256, f.bytes
  from ingest_jobs j
  join ingest_files f on f.guild_id = j.guild_id
    and f.id = nullif(substring(j.workbook_ref from '^ingest_files:([0-9a-f-]{36})$'), '')::uuid
  where j.id = p_job and j.status = 'running';
end;
$$;

-- 6. progress (a graph node name, not free text)
create or replace function guildops_v07.ingest_job_step(p_job uuid, p_step text)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if p_step is null or p_step !~ '^[a-z_]{1,40}$' then
    raise exception 'bad_step';
  end if;
  update ingest_jobs set step = p_step, updated_at = now() where id = p_job and status = 'running';
end;
$$;

-- 7. the result: job row, issue rows (replaced), and the uploaded file's deletion time
create or replace function guildops_v07.ingest_job_finish(
  p_job uuid, p_status text, p_run_id text, p_workbook_sha256 text, p_confirmed_hash text, p_summary jsonb, p_issues jsonb
)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
begin
  if p_status is null or p_status not in ('confirmed', 'needs_review', 'unchanged', 'failed') then
    raise exception 'bad_status';
  end if;
  if p_issues is null or jsonb_typeof(p_issues) <> 'array' then
    raise exception 'bad_issues';
  end if;
  select guild_id into v_guild from ingest_jobs where id = p_job and status = 'running';
  if v_guild is null then
    raise exception 'job_not_running';
  end if;
  update ingest_jobs
     set status = p_status, step = null, run_id = p_run_id, workbook_sha256 = p_workbook_sha256,
         confirmed_hash = nullif(p_confirmed_hash, ''), summary = p_summary, updated_at = now()
   where id = p_job;
  delete from ingest_issues where job_id = p_job and guild_id = v_guild;
  insert into ingest_issues (job_id, guild_id, kind, node, severity, guild_apply, retry, message, code, tab_index, cells, count)
  select p_job, v_guild, x.kind, x.node, x.severity, x.guild_apply, x.retry, x.message, x.code, x.tab_index,
         coalesce(x.cells, '[]'::jsonb), coalesce(x.count, 0)
  from jsonb_to_recordset(p_issues) as x(
    kind text, node text, severity text, guild_apply text, retry boolean, message text, code text,
    tab_index integer, cells jsonb, count integer);
  update ingest_files set delete_after = now() + interval '24 hours'
   where guild_id = v_guild
     and id = (select nullif(substring(workbook_ref from '^ingest_files:([0-9a-f-]{36})$'), '')::uuid from ingest_jobs where id = p_job);
end;
$$;

-- 7b. a person re-runs the model classification of a job that waits for review (D88): a new queued job, same file
create or replace function guildops_v07.ingest_job_rerun(p_job uuid, p_requested_by text)
returns uuid
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_job ingest_jobs%rowtype;
  v_new uuid;
  v_file uuid;
begin
  if p_requested_by is null or p_requested_by !~ '^[A-Za-z0-9_.:@-]{1,80}$' then
    raise exception 'bad_actor';
  end if;
  select * into v_job from ingest_jobs where id = p_job for update;
  if not found then
    raise exception 'unknown_job';
  end if;
  if v_job.status <> 'needs_review' then
    raise exception 'not_waiting_for_review';
  end if;
  if exists (select 1 from ingest_jobs where guild_id = v_job.guild_id and status in ('queued', 'running')) then
    raise exception 'job_active';
  end if;
  v_file := nullif(substring(v_job.workbook_ref from '^ingest_files:([0-9a-f-]{36})$'), '')::uuid;
  if v_file is null or not exists (select 1 from ingest_files where id = v_file and guild_id = v_job.guild_id) then
    raise exception 'file_expired';
  end if;
  update ingest_files set delete_after = greatest(delete_after, now() + interval '24 hours') where id = v_file;
  insert into ingest_jobs (guild_id, game, workbook_ref, actor, status, fresh_classify, rerun_of)
  values (v_job.guild_id, v_job.game, v_job.workbook_ref, p_requested_by, 'queued', true, v_job.id)
  returning id into v_new;
  return v_new;
end;
$$;

-- 7c. one job with its issue rows, for the work server's GET /jobs/{id} (no file reference)
create or replace function guildops_v07.ingest_job_read(p_job uuid)
returns jsonb
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  select jsonb_build_object(
    'id', j.id, 'status', j.status, 'step', j.step, 'run_id', j.run_id, 'confirmed_hash', j.confirmed_hash,
    'fresh_classify', j.fresh_classify, 'rerun_of', j.rerun_of, 'summary', j.summary,
    'issues', coalesce((
      select jsonb_agg(jsonb_build_object('kind', i.kind, 'node', i.node, 'severity', i.severity, 'guild_apply', i.guild_apply,
        'retry', i.retry, 'message', i.message, 'code', i.code, 'tab_index', i.tab_index, 'cells', i.cells, 'count', i.count) order by i.id)
      from ingest_issues i where i.job_id = j.id and i.guild_id = j.guild_id), '[]'::jsonb))
  from ingest_jobs j where j.id = p_job;
$$;

-- 8. housekeeping: running jobs that stopped answering are queued again (at most twice, then failed); old files go
create or replace function guildops_v07.ingest_requeue_stale(p_minutes integer)
returns integer
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_n integer;
begin
  if p_minutes is null or p_minutes < 1 then
    raise exception 'bad_minutes';
  end if;
  update ingest_jobs set status = 'failed', step = null, updated_at = now()
   where status = 'running' and updated_at < now() - make_interval(mins => p_minutes) and attempts >= 3;
  update ingest_jobs set status = 'queued', step = null, updated_at = now()
   where status = 'running' and updated_at < now() - make_interval(mins => p_minutes) and attempts < 3;
  get diagnostics v_n = row_count;
  return v_n;
end;
$$;

create or replace function guildops_v07.ingest_files_expire()
returns integer
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_n integer;
begin
  delete from ingest_files f
   where f.delete_after < now()
     and not exists (
       select 1 from ingest_jobs j
        where j.guild_id = f.guild_id
          and j.workbook_ref = 'ingest_files:' || f.id::text
          and j.status in ('queued', 'running'));
  get diagnostics v_n = row_count;
  return v_n;
end;
$$;

revoke all on function
  guildops_v07.ingest_claim_job(text), guildops_v07.ingest_job_file(uuid), guildops_v07.ingest_job_step(uuid, text),
  guildops_v07.ingest_job_finish(uuid, text, text, text, text, jsonb, jsonb),
  guildops_v07.ingest_job_rerun(uuid, text), guildops_v07.ingest_job_read(uuid),
  guildops_v07.ingest_requeue_stale(integer), guildops_v07.ingest_files_expire()
from public, anon, authenticated;
grant execute on function
  guildops_v07.ingest_claim_job(text), guildops_v07.ingest_job_file(uuid), guildops_v07.ingest_job_step(uuid, text),
  guildops_v07.ingest_job_finish(uuid, text, text, text, text, jsonb, jsonb),
  guildops_v07.ingest_job_rerun(uuid, text), guildops_v07.ingest_job_read(uuid),
  guildops_v07.ingest_requeue_stale(integer), guildops_v07.ingest_files_expire()
to guildops_worker;
