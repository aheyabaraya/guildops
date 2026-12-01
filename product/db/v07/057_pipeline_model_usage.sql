-- 057: every model call of a sheet analysis goes to model_usage_logs (2026-12-01, D64) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge).
--
-- Before: D64 says every model call is logged, but only the operator chat wrote rows (039 model_usage_record_worker,
-- feature operator_chat only). The graph's calls (structure, review, power column, rate hypothesis, repair; Sonnet or
-- Haiku through `claude -p` or the Anthropic API) were only summed in the job row's summary.cost.
--
-- Now the work server, after a job is finished (confirmed, needs_review, unchanged or failed alike: a call is a call),
-- writes one row per model call of that run through ingest_job_record_model_calls:
--   feature 'mapping' (the existing value for sheet analysis), backend claude_cli | anthropic_api, model, input/output/
--   cache tokens, cost, latency, ok, a short error code, the job's guild, the job's actor as user when it is a user,
--   and (new columns) job_id, node (the graph node that made the call) and call_index (its place in the run).
-- Counts and codes only: no prompt, no answer, no cell value, no name. The guild is the job's, never the caller's say.
-- The same job again writes nothing twice (job_id, call_index is unique); a malformed row is skipped and counted.
-- The worker never fails a job over this write (ax-agent/jobserver/worker.py record_model_calls).

alter table guildops_v07.model_usage_logs add column if not exists job_id uuid;
alter table guildops_v07.model_usage_logs add column if not exists node text;
alter table guildops_v07.model_usage_logs add column if not exists call_index integer;
alter table guildops_v07.model_usage_logs drop constraint if exists model_usage_logs_job_call_check;
alter table guildops_v07.model_usage_logs add constraint model_usage_logs_job_call_check check (
  (job_id is null) = (call_index is null)
  and (call_index is null or call_index >= 0)
  and (node is null or node ~ '^[a-z_]{1,40}$')
);
create unique index if not exists model_usage_logs_job_call_idx
  on guildops_v07.model_usage_logs (job_id, call_index) where job_id is not null;

-- p_calls: [{node, backend, model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd,
--            latency_ms, ok, error_kind}] in call order (at most 500). Returns {logged, skipped}.
-- Refuses: unknown_job, job_not_finished, bad_calls.
create or replace function guildops_v07.ingest_job_record_model_calls(p_job uuid, p_calls jsonb)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_job record;
  v_user uuid;
  v_total int;
  v_logged int := 0;
begin
  select j.guild_id, j.status, j.actor into v_job from ingest_jobs j where j.id = p_job;
  if not found then
    raise exception 'unknown_job';
  end if;
  if v_job.status in ('queued', 'running') then
    raise exception 'job_not_finished';
  end if;
  if p_calls is null or jsonb_typeof(p_calls) <> 'array' or jsonb_array_length(p_calls) > 500 then
    raise exception 'bad_calls';
  end if;
  v_total := jsonb_array_length(p_calls);
  if v_job.actor ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
    select u.id into v_user from users u where u.id = v_job.actor::uuid;
  end if;

  insert into model_usage_logs (
    feature, backend, model, guild_id, user_id, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
    cost_usd, latency_ms, ok, error_kind, job_id, node, call_index
  )
  select 'mapping', e ->> 'backend', e ->> 'model', v_job.guild_id, v_user,
         coalesce((e ->> 'input_tokens')::int, 0), coalesce((e ->> 'output_tokens')::int, 0),
         coalesce((e ->> 'cache_read_tokens')::int, 0), coalesce((e ->> 'cache_write_tokens')::int, 0),
         (e ->> 'cost_usd')::numeric, (e ->> 'latency_ms')::int, (e ->> 'ok')::boolean, e ->> 'error_kind',
         p_job, nullif(e ->> 'node', ''), (n - 1)::int
  from jsonb_array_elements(p_calls) with ordinality as x(e, n)
  where jsonb_typeof(e) = 'object'
    and e ->> 'backend' in ('claude_cli', 'anthropic_api')
    and coalesce(e ->> 'model', '') ~ '^[A-Za-z0-9._:/\[\]-]{1,80}$'
    and coalesce(e ->> 'node', '') ~ '^([a-z_]{1,40})?$'
    and coalesce(jsonb_typeof(e -> 'input_tokens'), 'null') in ('number', 'null') and coalesce(e ->> 'input_tokens', '0') ~ '^[0-9]{1,9}$'
    and coalesce(jsonb_typeof(e -> 'output_tokens'), 'null') in ('number', 'null') and coalesce(e ->> 'output_tokens', '0') ~ '^[0-9]{1,9}$'
    and coalesce(jsonb_typeof(e -> 'cache_read_tokens'), 'null') in ('number', 'null') and coalesce(e ->> 'cache_read_tokens', '0') ~ '^[0-9]{1,9}$'
    and coalesce(jsonb_typeof(e -> 'cache_write_tokens'), 'null') in ('number', 'null') and coalesce(e ->> 'cache_write_tokens', '0') ~ '^[0-9]{1,9}$'
    and coalesce(jsonb_typeof(e -> 'cost_usd'), 'null') in ('number', 'null') and coalesce(e ->> 'cost_usd', '0') ~ '^[0-9]{1,5}(\.[0-9]+)?([eE]-?[0-9]{1,2})?$'
    and coalesce(jsonb_typeof(e -> 'latency_ms'), 'null') in ('number', 'null') and coalesce(e ->> 'latency_ms', '0') ~ '^[0-9]{1,9}$'
    and jsonb_typeof(e -> 'ok') = 'boolean'
    and coalesce(e ->> 'error_kind', '') ~ '^([a-z0-9_.:-]{1,60})?$'
  on conflict (job_id, call_index) where job_id is not null do nothing;
  get diagnostics v_logged = row_count;
  return jsonb_build_object('logged', v_logged, 'skipped', v_total - v_logged);
end;
$$;

revoke all on function guildops_v07.ingest_job_record_model_calls(uuid, jsonb) from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    grant execute on function guildops_v07.ingest_job_record_model_calls(uuid, jsonb) to guildops_worker;
  end if;
end
$$;
