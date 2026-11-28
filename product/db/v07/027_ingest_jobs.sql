-- 027: ingest_jobs and ingest_issues (stream A connection contract, A4 catalog).
-- Columns and statuses follow ax-agent/jobserver/ingest_tables.sql (A's proposal). Issue kinds follow
-- ax-agent/pipeline/issues.py CATALOG (20 kinds). Rows hold ids, status, hashes, counts and issue codes;
-- no cell values and no member names. Staff only: operator and approver read and write; members never see rows.
-- Idempotent. Not applied remotely: remote apply is a later step that min confirms.
-- Project ax-guildops, schema guildops_v07 only.

create table if not exists guildops_v07.ingest_jobs (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  game text not null,
  workbook_ref text not null,
  actor text not null,
  status text not null check (status in ('queued', 'running', 'confirmed', 'needs_review', 'unchanged', 'failed')),
  step text,
  run_id text,
  workbook_sha256 text,
  confirmed_hash text,
  summary jsonb,
  fresh_classify boolean not null default false,
  rerun_of uuid references guildops_v07.ingest_jobs(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (guild_id, id)
);

create table if not exists guildops_v07.ingest_issues (
  id bigint generated always as identity primary key,
  job_id uuid not null,
  guild_id uuid not null references guildops_v07.guilds(id),
  kind text not null check (kind in (
    'artifact_rejected', 'chain_mismatch', 'classification_failed', 'confirm_refused', 'external_value',
    'missing_tab_ref', 'model_failed', 'model_rejected', 'rejected_function', 'reupload_changed_tab',
    'reupload_unchanged', 'review_missing', 'review_rejected', 'service_input_drift', 'uncomparable_cell',
    'unknown', 'unresolved_item', 'view_only_tab', 'workbook_unreadable', 'wrong_cell')),
  node text not null,
  severity text not null check (severity in ('block', 'warn', 'info')),
  guild_apply text not null check (guild_apply in ('blocked', 'tab_view_only', 'applied', 'pending')),
  retry boolean not null,
  message text not null,
  code text not null,
  tab_index integer check (tab_index is null or tab_index >= 1),
  cells jsonb not null default '[]'::jsonb,
  count integer not null default 0 check (count >= 0),
  unique (guild_id, id),
  foreign key (guild_id, job_id) references guildops_v07.ingest_jobs (guild_id, id) on delete cascade
);

create index if not exists ingest_jobs_guild_created_idx on guildops_v07.ingest_jobs (guild_id, created_at desc);
create index if not exists ingest_issues_job_idx on guildops_v07.ingest_issues (guild_id, job_id);

alter table guildops_v07.ingest_jobs enable row level security;
alter table guildops_v07.ingest_issues enable row level security;

revoke all on table guildops_v07.ingest_jobs, guildops_v07.ingest_issues from public, anon, authenticated;

grant select, insert, update on guildops_v07.ingest_jobs, guildops_v07.ingest_issues to guildops_app;

drop policy if exists operator_approver_all on guildops_v07.ingest_jobs;
create policy operator_approver_all on guildops_v07.ingest_jobs
  for all
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  );

drop policy if exists operator_approver_all on guildops_v07.ingest_issues;
create policy operator_approver_all on guildops_v07.ingest_issues
  for all
  to guildops_app
  using (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  )
  with check (
    guild_id in (
      select m.guild_id
      from guildops_v07.memberships m
      where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        and m.role in ('operator', 'approver')
    )
  );
