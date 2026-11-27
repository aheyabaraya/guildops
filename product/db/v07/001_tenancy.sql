-- v0.7 tenancy schema for organization guildops, project ax-guildops only.
-- Forbidden target: aheyabaraya_prod.
-- Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not a Phase 0 lock. No image, prompt, or raw token columns.

create schema if not exists guildops_v07;

create table if not exists guildops_v07.games (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique,
  name text not null
);

create table if not exists guildops_v07.guilds (
  id uuid primary key default gen_random_uuid(),
  game_id uuid not null references guildops_v07.games(id),
  name text not null,
  unique (game_id, id)
);

create table if not exists guildops_v07.users (
  id uuid primary key default gen_random_uuid(),
  display_name text not null,
  is_admin boolean not null default false
);

create table if not exists guildops_v07.sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references guildops_v07.users(id),
  token_hash bytea not null unique,
  provider text not null check (provider in ('invite', 'discord')),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  revoked_at timestamptz
);

create table if not exists guildops_v07.characters (
  id uuid primary key default gen_random_uuid(),
  game_id uuid not null,
  guild_id uuid not null references guildops_v07.guilds(id),
  name text not null,
  owner_user_id uuid references guildops_v07.users(id),
  unique (guild_id, id),
  foreign key (game_id, guild_id) references guildops_v07.guilds(game_id, id)
);

create table if not exists guildops_v07.events (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  boss text not null,
  happened_at timestamptz not null,
  unique (guild_id, id)
);

create table if not exists guildops_v07.settlement_runs (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  event_id uuid not null,
  status text not null check (status in ('draft', 'approved', 'posted')),
  method text not null check (method in ('equal_split', 'combat_power', 'sheet_formula', 'custom')),
  budget_minor bigint not null default 0 check (budget_minor >= 0),
  remainder_minor bigint not null default 0 check (remainder_minor >= 0),
  created_by uuid not null references guildops_v07.users(id),
  approved_by uuid references guildops_v07.users(id),
  unique (guild_id, id),
  foreign key (guild_id, event_id) references guildops_v07.events(guild_id, id)
);

create table if not exists guildops_v07.auctions (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  event_id uuid not null,
  item_name text not null,
  start_minor bigint not null default 0 check (start_minor >= 0),
  status text not null check (status in ('open', 'sealed', 'closed', 'cancelled')),
  unique (guild_id, id),
  foreign key (guild_id, event_id) references guildops_v07.events(guild_id, id)
);

create table if not exists guildops_v07.memberships (
  id bigint generated always as identity primary key,
  user_id uuid not null references guildops_v07.users(id),
  guild_id uuid not null references guildops_v07.guilds(id),
  role text not null check (role in ('operator', 'approver', 'member')),
  unique (user_id, guild_id)
);

create table if not exists guildops_v07.character_links (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  main_id uuid not null,
  alt_id uuid not null,
  confirmed_by uuid references guildops_v07.users(id),
  check (main_id <> alt_id),
  unique (guild_id, main_id, alt_id),
  foreign key (guild_id, main_id) references guildops_v07.characters(guild_id, id),
  foreign key (guild_id, alt_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.combat_power_snapshots (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  character_id uuid not null,
  value bigint not null check (value >= 0),
  measured_at timestamptz not null,
  source text not null check (source in ('screenshot_read', 'sheet', 'manual')),
  confirmed_by uuid not null references guildops_v07.users(id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.participations (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  event_id uuid not null,
  character_id uuid not null,
  status text not null check (status in ('present', 'unmarked')),
  unique (event_id, character_id),
  foreign key (guild_id, event_id) references guildops_v07.events(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.loot_records (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  event_id uuid not null,
  character_id uuid,
  item_name text not null,
  grade text,
  status text not null check (status in ('unresolved', 'recorded')),
  foreign key (guild_id, event_id) references guildops_v07.events(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.bids (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  auction_id uuid not null,
  character_id uuid not null,
  min_minor bigint not null check (min_minor >= 0),
  max_minor bigint not null check (max_minor >= 0),
  check (min_minor <= max_minor),
  unique (auction_id, character_id),
  foreign key (guild_id, auction_id) references guildops_v07.auctions(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.draws (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  auction_id uuid not null,
  seed_commit bytea not null,
  seed_reveal bytea,
  winner_character_id uuid,
  drawn_at timestamptz,
  foreign key (guild_id, auction_id) references guildops_v07.auctions(guild_id, id),
  foreign key (guild_id, winner_character_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.settlement_lines (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  run_id uuid not null,
  character_id uuid not null,
  amount_minor bigint not null check (amount_minor >= 0),
  unique (run_id, character_id),
  foreign key (guild_id, run_id) references guildops_v07.settlement_runs(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.ledger_entries (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  run_id uuid not null,
  character_id uuid,
  amount_minor bigint not null,
  kind text not null check (kind in ('credit', 'remainder', 'adjustment')),
  created_at timestamptz not null default now(),
  foreign key (guild_id, run_id) references guildops_v07.settlement_runs(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);

create table if not exists guildops_v07.guild_policies (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  split_method text not null check (split_method in ('equal_split', 'combat_power', 'sheet_formula', 'custom')),
  bid_unit integer not null default 100 check (bid_unit > 0),
  auction_hours integer not null default 24 check (auction_hours > 0),
  unique (guild_id)
);

create table if not exists guildops_v07.game_grades (
  id bigint generated always as identity primary key,
  game_id uuid not null references guildops_v07.games(id),
  slug text not null,
  name text not null,
  unique (game_id, slug)
);

create table if not exists guildops_v07.game_item_categories (
  id bigint generated always as identity primary key,
  game_id uuid not null references guildops_v07.games(id),
  slug text not null,
  name text not null,
  unique (game_id, slug)
);

create table if not exists guildops_v07.game_classes (
  id bigint generated always as identity primary key,
  game_id uuid not null references guildops_v07.games(id),
  slug text not null,
  name text not null,
  unique (game_id, slug)
);

create table if not exists guildops_v07.invites (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  created_by uuid not null references guildops_v07.users(id),
  code_hash bytea not null unique,
  role text not null check (role in ('operator', 'approver', 'member')),
  expires_at timestamptz not null,
  used_at timestamptz,
  used_by uuid references guildops_v07.users(id)
);

create table if not exists guildops_v07.validation_issues (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  code text not null,
  detail text not null,
  status text not null check (status in ('open', 'kept'))
);

create table if not exists guildops_v07.audit_events (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  actor_id uuid not null references guildops_v07.users(id),
  action text not null,
  target text not null,
  detail text not null,
  created_at timestamptz not null default now()
);

create table if not exists guildops_v07.model_usage_logs (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  feature text not null check (feature in ('screenshot_read', 'dashboard_ask', 'mapping', 'other')),
  backend text not null check (backend in ('claude_cli', 'anthropic_api', 'grok_cli')),
  model text not null,
  guild_id uuid references guildops_v07.guilds(id),
  user_id uuid references guildops_v07.users(id),
  input_tokens integer not null default 0 check (input_tokens >= 0),
  output_tokens integer not null default 0 check (output_tokens >= 0),
  cache_read_tokens integer not null default 0,
  cache_write_tokens integer not null default 0,
  cost_usd numeric(12, 6),
  latency_ms integer,
  ok boolean not null,
  error_kind text
);

create index if not exists events_guild_happened_at_idx
  on guildops_v07.events (guild_id, happened_at desc);

create index if not exists combat_power_snapshots_guild_character_measured_idx
  on guildops_v07.combat_power_snapshots (guild_id, character_id, measured_at desc);

create index if not exists ledger_entries_guild_character_created_idx
  on guildops_v07.ledger_entries (guild_id, character_id, created_at desc);

create index if not exists model_usage_logs_created_at_idx
  on guildops_v07.model_usage_logs (created_at desc);

create index if not exists model_usage_logs_guild_created_at_idx
  on guildops_v07.model_usage_logs (guild_id, created_at desc);
