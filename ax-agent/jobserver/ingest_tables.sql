-- Proposal (stream A connection contract). Not applied. min decides; B moves it into product/db/v07/.
-- Rows carry no cell values and no names. tab_index is the tab's position in the workbook.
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
  updated_at timestamptz not null default now()
);

create table if not exists guildops_v07.ingest_issues (
  id bigint generated always as identity primary key,
  job_id uuid not null references guildops_v07.ingest_jobs(id) on delete cascade,
  guild_id uuid not null references guildops_v07.guilds(id),
  kind text not null,
  node text not null,
  severity text not null check (severity in ('block', 'warn', 'info')),
  guild_apply text not null check (guild_apply in ('blocked', 'tab_view_only', 'applied', 'pending')),
  retry boolean not null,
  message text not null,
  code text not null,
  tab_index integer check (tab_index is null or tab_index >= 1),
  cells jsonb not null default '[]'::jsonb,
  count integer not null default 0 check (count >= 0)
);

create index if not exists ingest_jobs_guild_created_idx on guildops_v07.ingest_jobs (guild_id, created_at desc);
create index if not exists ingest_issues_job_idx on guildops_v07.ingest_issues (job_id);
