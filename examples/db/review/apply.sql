-- Review packet DDL for organization guildops, project ax-guildops only.
-- Not a Phase 0 lock. A person applies this after examples/db/review/PACKET.md.
-- Forbidden target: aheyabaraya_prod.
-- No INSERT. No nicknames. No ledger amounts. No local file paths.
-- Table names match examples/db/draft/schema.sql and prisma @@map.
-- Amounts are integer minor units. Game databases are not copied per game.

CREATE TABLE games (
  game_key TEXT PRIMARY KEY
);

CREATE TABLE guilds (
  guild_id TEXT PRIMARY KEY,
  game_key TEXT NOT NULL REFERENCES games(game_key),
  display_name TEXT NOT NULL
);

-- Play-sheet connection meta. Path stays on the operator machine. Not a secret store.
CREATE TABLE source_workbooks (
  guild_id TEXT PRIMARY KEY REFERENCES guilds(guild_id),
  path TEXT NOT NULL,
  sheet_id TEXT NOT NULL DEFAULT '',
  last_sync_at TEXT NOT NULL DEFAULT '',
  last_file_hash TEXT NOT NULL DEFAULT '',
  connected_by TEXT NOT NULL
);

CREATE TABLE users (
  user_id TEXT PRIMARY KEY,
  display_name TEXT NOT NULL
);

CREATE TABLE memberships (
  membership_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  user_id TEXT NOT NULL REFERENCES users(user_id),
  role TEXT NOT NULL CHECK (role IN ('operator', 'approver', 'member')),
  UNIQUE (guild_id, user_id)
);

CREATE TABLE characters (
  character_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  display_name TEXT NOT NULL
);

CREATE TABLE events (
  event_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  name TEXT NOT NULL,
  occurred_on TEXT NOT NULL DEFAULT '',
  boss_name TEXT NOT NULL DEFAULT '',
  source_batch_id TEXT,
  origin TEXT NOT NULL CHECK (origin IN ('import', 'operator_entry')),
  event_kind TEXT NOT NULL DEFAULT 'boss' CHECK (event_kind IN ('boss', 'siege', 'fortress', 'invasion', 'other')),
  starts_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE participations (
  participation_id TEXT PRIMARY KEY,
  event_id TEXT NOT NULL REFERENCES events(event_id),
  character_id TEXT NOT NULL REFERENCES characters(character_id),
  status TEXT NOT NULL CHECK (status IN ('present', 'unmarked')),
  UNIQUE (event_id, character_id)
);

CREATE TABLE policy_versions (
  policy_version_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  policy_type TEXT NOT NULL,
  params_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('active_for_new_events', 'review_required')),
  note TEXT NOT NULL
);

CREATE TABLE import_batches (
  batch_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  game_key TEXT NOT NULL,
  file_hash TEXT NOT NULL,
  sheet TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('rejected', 'review_required', 'mapping_approved')),
  proposal_json TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  checker_reasons TEXT NOT NULL,
  created_by TEXT NOT NULL,
  UNIQUE (guild_id, file_hash, sheet)
);

-- Spec fields. Combat power and weekly points are not ledger credits.
-- amount_effect stays none. A person applies this file. This comment is not an apply.
CREATE TABLE character_specs (
  spec_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  batch_id TEXT REFERENCES import_batches(batch_id),
  display_name TEXT NOT NULL,
  character_id TEXT REFERENCES characters(character_id),
  kind TEXT NOT NULL CHECK (kind IN ('combat_power', 'points', 'bank')),
  written_value TEXT NOT NULL,
  merge_destination TEXT NOT NULL CHECK (merge_destination IN ('roster', 'contribution', 'bank')),
  source_sheet TEXT NOT NULL,
  source_cell TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('unconnected', 'recorded')),
  amount_effect TEXT NOT NULL CHECK (amount_effect = 'none')
);

CREATE TABLE source_refs (
  source_ref_id TEXT PRIMARY KEY,
  batch_id TEXT NOT NULL REFERENCES import_batches(batch_id),
  sheet TEXT NOT NULL,
  cell TEXT NOT NULL,
  raw_value TEXT NOT NULL
);

CREATE TABLE validation_issues (
  issue_id TEXT PRIMARY KEY,
  batch_id TEXT,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  code TEXT NOT NULL,
  detail TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('open', 'kept'))
);

CREATE TABLE audit_events (
  audit_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL,
  actor_id TEXT NOT NULL,
  action TEXT NOT NULL,
  target_id TEXT NOT NULL,
  detail TEXT NOT NULL
);

CREATE TABLE settlement_runs (
  run_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  event_id TEXT NOT NULL REFERENCES events(event_id),
  policy_version_id TEXT NOT NULL REFERENCES policy_versions(policy_version_id),
  budget_minor INTEGER NOT NULL CHECK (budget_minor >= 0),
  remainder_minor INTEGER NOT NULL CHECK (remainder_minor >= 0),
  currency TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('draft', 'approved', 'posted')),
  idempotency_key TEXT,
  created_by TEXT NOT NULL,
  approved_by TEXT,
  corrects_run_id TEXT
);

CREATE TABLE settlement_lines (
  line_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES settlement_runs(run_id),
  character_id TEXT NOT NULL REFERENCES characters(character_id),
  amount_minor INTEGER NOT NULL CHECK (amount_minor >= 0),
  UNIQUE (run_id, character_id)
);

CREATE TABLE ledger_entries (
  entry_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES settlement_runs(run_id),
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  character_id TEXT,
  amount_minor INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('credit', 'remainder', 'adjustment')),
  idempotency_key TEXT NOT NULL
);

CREATE TABLE trades (
  trade_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  batch_id TEXT NOT NULL REFERENCES import_batches(batch_id),
  item_label TEXT NOT NULL,
  written_amount_text TEXT NOT NULL,
  formula_text TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('unresolved'))
);

CREATE TABLE aliases (
  alias_id TEXT PRIMARY KEY,
  character_id TEXT NOT NULL REFERENCES characters(character_id),
  display_name TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('unresolved', 'kept'))
);

CREATE TABLE character_links (
  link_id TEXT PRIMARY KEY,
  character_id TEXT NOT NULL REFERENCES characters(character_id),
  user_id TEXT REFERENCES users(user_id),
  status TEXT NOT NULL CHECK (status IN ('unresolved', 'kept'))
);

CREATE TABLE evidence (
  evidence_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  batch_id TEXT REFERENCES import_batches(batch_id),
  note TEXT NOT NULL
);

CREATE TABLE items (
  item_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  game_key TEXT NOT NULL,
  item_name TEXT NOT NULL,
  grade TEXT NOT NULL CHECK (grade IN ('unknown', 'normal', 'advanced', 'rare', 'hero', 'ancient', 'legendary', 'mythic')),
  grade_status TEXT NOT NULL CHECK (grade_status IN ('review_required', 'kept'))
);

CREATE TABLE loot_records (
  loot_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  event_id TEXT NOT NULL REFERENCES events(event_id),
  item_id TEXT NOT NULL REFERENCES items(item_id),
  character_id TEXT REFERENCES characters(character_id),
  status TEXT NOT NULL CHECK (status IN ('unresolved', 'recorded'))
);

CREATE TABLE payouts (
  payout_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  run_id TEXT REFERENCES settlement_runs(run_id),
  character_id TEXT REFERENCES characters(character_id),
  amount_minor INTEGER CHECK (amount_minor IS NULL OR amount_minor >= 0),
  kind TEXT NOT NULL CHECK (kind IN ('member', 'tax', 'siege_pool')),
  status TEXT NOT NULL CHECK (status IN ('draft', 'posted', 'unresolved'))
);

CREATE TABLE opening_balances (
  opening_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  character_id TEXT REFERENCES characters(character_id),
  amount_minor INTEGER,
  currency TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('unresolved', 'recorded'))
);

CREATE TABLE sheet_records (
  record_id TEXT PRIMARY KEY,
  guild_id TEXT NOT NULL REFERENCES guilds(guild_id),
  kind TEXT NOT NULL CHECK (kind IN ('payout', 'bank', 'raid', 'loot', 'participation')),
  occurred_on TEXT NOT NULL DEFAULT '',
  label TEXT NOT NULL,
  amount_minor INTEGER,
  sheet TEXT NOT NULL,
  cell TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT ''
);
