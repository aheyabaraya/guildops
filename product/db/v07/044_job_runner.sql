-- 044: a job runs only on the job server the face sent it to (G4, 2026-11-30).
-- Not applied remotely: the supervisor applies it. Project ax-guildops, schema guildops_v07 only. Idempotent.
--
-- Two job servers can watch the same queue: the deployed Modal app (runner `modal`, model off until a key arrives) and a
-- local one from product/bin/guildops-remote-run (runner `local`, model `claude -p`). On 2026-11-30 a job uploaded for the
-- local model path was taken by the awake Modal server and confirmed with rules only. From here on:
--   * the face records the runner of the job server it wakes (`ingest_jobs.runner`) when it queues an upload, and the job
--     server that queues a re-run records its own runner;
--   * a server claims, and requeues when stale, only jobs for its own runner, plus jobs with no runner (rows from before
--     this file, or a face that has not been redeployed): those stay claimable by any server, as before;
--   * the old one-argument functions (a server not yet redeployed) act as a server with no runner: they touch only jobs
--     with no runner, so an old server never takes a job meant for another one.
-- One running job per guild stays a rule across runners. Grants stay as they were: guildops_worker executes the worker
-- functions, guildops_app enqueues. New overloads get the same grants as the functions they extend.
-- Apply order: this file, then the job servers (Modal redeploy), then the face. A face deployed before this file finds no
-- four-argument ingest_enqueue_upload and its uploads fail with queue_failed; nothing is queued for the wrong server.

-- 1. the target runner of a job (null: any server)
alter table guildops_v07.ingest_jobs add column if not exists runner text;
alter table guildops_v07.ingest_jobs drop constraint if exists ingest_jobs_runner_check;
alter table guildops_v07.ingest_jobs add constraint ingest_jobs_runner_check
  check (runner is null or runner ~ '^[a-z0-9_-]{1,20}$');

-- 2. enqueue an upload for one runner (the body of 038, plus the runner)
create or replace function guildops_v07.ingest_enqueue_upload(p_guild text, p_actor uuid, p_bytes bytea, p_runner text)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_demo boolean;
  v_game text;
  v_role text;
  v_size integer;
  v_sha text;
  v_file uuid;
  v_job uuid;
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  if p_runner is not null and p_runner !~ '^[a-z0-9_-]{1,20}$' then
    raise exception 'bad_runner';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  select coalesce(g.is_demo, false), gm.slug into v_demo, v_game
  from guilds g join games gm on gm.id = g.game_id
  where g.id = v_guild;
  if v_demo then
    raise exception 'demo_guild';
  end if;
  select m.role into v_role from memberships m where m.guild_id = v_guild and m.user_id = p_actor;
  if v_role is null or v_role not in ('operator', 'approver') then
    raise exception 'not_staff';
  end if;
  v_size := coalesce(octet_length(p_bytes), 0);
  if v_size = 0 then
    raise exception 'file_empty';
  end if;
  if v_size > 10485760 then
    raise exception 'file_too_large';
  end if;
  if substring(p_bytes from 1 for 4) <> '\x504b0304'::bytea then
    raise exception 'not_xlsx';
  end if;
  -- two uploads for one guild at the same moment: the second waits here, then sees the first job
  perform pg_advisory_xact_lock(hashtextextended('ingest_enqueue_upload:' || v_guild::text, 0));
  if exists (select 1 from ingest_jobs where guild_id = v_guild and status in ('queued', 'running')) then
    raise exception 'job_active';
  end if;
  if (select count(*) from ingest_files where guild_id = v_guild) >= 5 then
    raise exception 'too_many_files';
  end if;
  v_sha := encode(sha256(p_bytes), 'hex');
  insert into ingest_files (guild_id, sha256, size_bytes, bytes, uploaded_by)
  values (v_guild, v_sha, v_size, p_bytes, p_actor::text)
  returning id into v_file;
  insert into ingest_jobs (guild_id, game, workbook_ref, actor, status, runner)
  values (v_guild, v_game, 'ingest_files:' || v_file::text, p_actor::text, 'queued', p_runner)
  returning id into v_job;
  return jsonb_build_object('job_id', v_job, 'file_id', v_file, 'sha256', v_sha, 'runner', p_runner);
end;
$$;

-- the 038 signature (a face not yet redeployed): a job with no runner, claimable by any server, as before
create or replace function guildops_v07.ingest_enqueue_upload(p_guild text, p_actor uuid, p_bytes bytea)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor or p_actor is null then
    raise exception 'actor_mismatch';
  end if;
  return guildops_v07.ingest_enqueue_upload(p_guild, p_actor, p_bytes, null::text);
end;
$$;

-- 3. claim the oldest queued job for this runner (or with no runner); one running job per guild, whatever its runner
create or replace function guildops_v07.ingest_claim_job(p_worker text, p_runner text)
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
  if p_runner is not null and p_runner !~ '^[a-z0-9_-]{1,20}$' then
    raise exception 'bad_runner';
  end if;
  select j.id into v_id
  from ingest_jobs j
  where j.status = 'queued'
    and (j.runner is null or j.runner = p_runner)  -- p_runner null: only jobs with no runner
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

-- the 030 signature (a server not yet redeployed): a server with no runner takes only jobs with no runner
create or replace function guildops_v07.ingest_claim_job(p_worker text)
returns table (
  job_id uuid, guild_id uuid, guild_slug text, game text, actor text, file_id uuid, fresh_classify boolean, rerun_of uuid
)
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  select * from guildops_v07.ingest_claim_job(p_worker, null::text);
$$;

-- 4. stale running jobs of this runner (or with no runner) go back to the queue; three tries, then failed
create or replace function guildops_v07.ingest_requeue_stale(p_minutes integer, p_runner text)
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
  if p_runner is not null and p_runner !~ '^[a-z0-9_-]{1,20}$' then
    raise exception 'bad_runner';
  end if;
  update ingest_jobs set status = 'failed', step = null, updated_at = now()
   where status = 'running' and updated_at < now() - make_interval(mins => p_minutes) and attempts >= 3
     and (runner is null or runner = p_runner);
  update ingest_jobs set status = 'queued', step = null, updated_at = now()
   where status = 'running' and updated_at < now() - make_interval(mins => p_minutes) and attempts < 3
     and (runner is null or runner = p_runner);
  get diagnostics v_n = row_count;
  return v_n;
end;
$$;

create or replace function guildops_v07.ingest_requeue_stale(p_minutes integer)
returns integer
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  select guildops_v07.ingest_requeue_stale(p_minutes, null::text);
$$;

-- 5. a person re-runs the model classification (D88): the new job is for the runner of the job server that queues it
create or replace function guildops_v07.ingest_job_rerun(p_job uuid, p_requested_by text, p_runner text)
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
  if p_runner is not null and p_runner !~ '^[a-z0-9_-]{1,20}$' then
    raise exception 'bad_runner';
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
  insert into ingest_jobs (guild_id, game, workbook_ref, actor, status, fresh_classify, rerun_of, runner)
  values (v_job.guild_id, v_job.game, v_job.workbook_ref, p_requested_by, 'queued', true, v_job.id, p_runner)
  returning id into v_new;
  return v_new;
end;
$$;

create or replace function guildops_v07.ingest_job_rerun(p_job uuid, p_requested_by text)
returns uuid
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  select guildops_v07.ingest_job_rerun(p_job, p_requested_by, null::text);
$$;

-- 6. GET /jobs/{id} also says which runner the job is for (summary.ran_on says which one ran it)
create or replace function guildops_v07.ingest_job_read(p_job uuid)
returns jsonb
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  select jsonb_build_object(
    'id', j.id, 'status', j.status, 'step', j.step, 'run_id', j.run_id, 'confirmed_hash', j.confirmed_hash,
    'fresh_classify', j.fresh_classify, 'rerun_of', j.rerun_of, 'runner', j.runner, 'summary', j.summary,
    'issues', coalesce((
      select jsonb_agg(jsonb_build_object('kind', i.kind, 'node', i.node, 'severity', i.severity, 'guild_apply', i.guild_apply,
        'retry', i.retry, 'message', i.message, 'code', i.code, 'tab_index', i.tab_index, 'cells', i.cells, 'count', i.count) order by i.id)
      from ingest_issues i where i.job_id = j.id and i.guild_id = j.guild_id), '[]'::jsonb))
  from ingest_jobs j where j.id = p_job;
$$;

-- 7. grants: the new overloads get the grants of the functions they extend; nothing else changes
revoke all on function
  guildops_v07.ingest_enqueue_upload(text, uuid, bytea, text), guildops_v07.ingest_claim_job(text, text),
  guildops_v07.ingest_requeue_stale(integer, text), guildops_v07.ingest_job_rerun(uuid, text, text)
from public, anon, authenticated;
grant execute on function
  guildops_v07.ingest_claim_job(text, text), guildops_v07.ingest_requeue_stale(integer, text),
  guildops_v07.ingest_job_rerun(uuid, text, text)
to guildops_worker;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_app') then
    grant execute on function guildops_v07.ingest_enqueue_upload(text, uuid, bytea, text) to guildops_app;
  end if;
end
$$;
