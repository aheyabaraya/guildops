-- 039: operator chat in the work server (plan 22, D92). Not applied remotely: min (or the supervisor) says when.
-- Project ax-guildops, schema guildops_v07 only. Idempotent.
--
-- 1. model_usage_logs.feature takes 'operator_chat' (it was 'other' while the face called the model).
-- 2. model_usage_logs.context_hash: the sha256 of the feature pack the call used (operator-chat norms pack). Nullable:
--    earlier rows and features without a pack leave it empty.
-- 3. ingest_issues.kind takes 'suspicious_label' (a tab name or header that reads like an instruction; masked, never sent).
-- 4. the work server (role guildops_worker, no table access) writes one usage row per chat model call and reads a job only
--    when it belongs to the guild of the turn. Counts and codes only; no prompt, no reply, no names.

alter table guildops_v07.model_usage_logs drop constraint if exists model_usage_logs_feature_check;
alter table guildops_v07.model_usage_logs add constraint model_usage_logs_feature_check
  check (feature in ('screenshot_read', 'dashboard_ask', 'mapping', 'operator_chat', 'other'));

alter table guildops_v07.model_usage_logs add column if not exists context_hash text;
alter table guildops_v07.model_usage_logs drop constraint if exists model_usage_logs_context_hash_check;
alter table guildops_v07.model_usage_logs add constraint model_usage_logs_context_hash_check
  check (context_hash is null or context_hash ~ '^[0-9a-f]{64}$');

alter table guildops_v07.ingest_issues drop constraint if exists ingest_issues_kind_check;
alter table guildops_v07.ingest_issues add constraint ingest_issues_kind_check check (kind in (
  'artifact_rejected', 'chain_mismatch', 'classification_failed', 'confirm_refused', 'external_value',
  'missing_tab_ref', 'model_failed', 'model_rejected', 'policy_text_conflict', 'policy_unresolved',
  'rejected_function', 'reupload_changed_tab', 'reupload_unchanged', 'review_missing', 'review_rejected',
  'service_input_drift', 'sibling_slot_mismatch', 'suspicious_label', 'uncomparable_cell', 'unknown', 'unresolved_item',
  'view_only_tab', 'workbook_unreadable', 'wrong_cell'));

create or replace function guildops_v07.model_usage_record_worker(
  p_guild text, p_feature text, p_backend text, p_model text, p_input integer, p_output integer,
  p_cache_read integer, p_cache_write integer, p_cost numeric, p_latency integer, p_ok boolean, p_error text,
  p_context_hash text
)
returns bigint
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_guild uuid;
  v_id bigint;
begin
  if p_feature is distinct from 'operator_chat' then
    raise exception 'feature_not_allowed';
  end if;
  v_guild := guild_uuid(p_guild);
  if v_guild is null then
    raise exception 'unknown_guild';
  end if;
  insert into model_usage_logs (feature, backend, model, guild_id, user_id, input_tokens, output_tokens,
    cache_read_tokens, cache_write_tokens, cost_usd, latency_ms, ok, error_kind, context_hash)
  values (p_feature, p_backend, left(coalesce(p_model, ''), 80), v_guild, null, greatest(coalesce(p_input, 0), 0),
    greatest(coalesce(p_output, 0), 0), greatest(coalesce(p_cache_read, 0), 0), greatest(coalesce(p_cache_write, 0), 0),
    p_cost, p_latency, coalesce(p_ok, false), left(p_error, 60), p_context_hash)
  returning id into v_id;
  return v_id;
end;
$$;

create or replace function guildops_v07.ingest_job_read_for_guild(p_job uuid, p_guild text)
returns jsonb
language sql
security definer
set search_path = guildops_v07, pg_temp
as $$
  select guildops_v07.ingest_job_read(j.id)
  from ingest_jobs j
  where j.id = p_job and j.guild_id = guild_uuid(p_guild);
$$;

revoke all on function guildops_v07.model_usage_record_worker(text, text, text, text, integer, integer, integer, integer, numeric, integer, boolean, text, text) from public, anon, authenticated;
revoke all on function guildops_v07.ingest_job_read_for_guild(uuid, text) from public, anon, authenticated;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'guildops_worker') then
    grant execute on function guildops_v07.model_usage_record_worker(text, text, text, text, integer, integer, integer, integer, numeric, integer, boolean, text, text) to guildops_worker;
    grant execute on function guildops_v07.ingest_job_read_for_guild(uuid, text) to guildops_worker;
  end if;
end
$$;
