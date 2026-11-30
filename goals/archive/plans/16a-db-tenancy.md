# Plan 16a — DB tenancy schema, sessions, model usage log

**Status: code ready; remote apply pending.** Implementer: Grok 4.6 (`./product/bin/grok-implement goals/archive/plans/16a-db-tenancy.md`). Verifier: the planning session. Decisions: D58, D62, D64. Design: `wiki/sources/docs/DB_TENANCY_v0.7.md` (read it fully; its SQL is a reference, not final).

min asked on 2026-11-24 to apply 16a now. That approval covers **only** creating the new schema `guildops_v07` in the linked `ax-guildops` project. It does not cover touching `public`, dropping anything outside `guildops_v07`, or any other project.

## Goal

Create the v0.7 tenancy schema as versioned SQL, apply it to `ax-guildops` in a **new Postgres schema `guildops_v07`**, and prove with tests that guilds and games cannot mix, that keys follow the container/child rule, and that model calls are logged without content.

## Read first

`AGENTS.md`, `wiki/sources/docs/DB_TENANCY_v0.7.md`, `wiki/sources/implementation/GuildOps_AX_Direction_v0.7.md` §05–06, `product/service/store.py` (`run_linked_sql`, `remote_project`, forbidden project guard), `check/check_remote_schema.py`, `check/check_rls.py`, `examples/db/review/` (existing apply style).

## Never

- Read `var/`, `.xlsx/.xls`, screenshots, `.env`, `product/db/supabase/.temp` secrets, tokens, `~/Downloads`. Do not print connection strings.
- Alter, drop, or write `public.*` or any schema other than `guildops_v07`. Never target `aheyabaraya_prod`.
- Put real names or amounts in seeds, tests, or docs. Seeds use `synthetic-*`.
- Commit, push, deploy, create a Vercel project.

## Files to add

| File | Content |
| --- | --- |
| `product/db/v07/001_tenancy.sql` | `create schema if not exists guildops_v07;` and every table below inside it. Idempotent (`if not exists`) |
| `product/db/v07/002_rls.sql` | `enable row level security` on every guild-scoped table; select policies by membership using `nullif(current_setting('app.user_id', true), '')::uuid`; revoke all from `anon`, `authenticated` on the schema |
| `product/db/v07/003_seed_synthetic.sql` | one demo game set (3 games, 1 guild each, 3 synthetic characters each, 1 event, participations) |
| `product/db/v07/README.md` | what each file does, how to apply, how to drop (`drop schema guildops_v07 cascade` — only by a human) |
| `check/check_v07_schema.py` | static check of the SQL files (see Tests) — no network |
| `check/test_check_v07_schema.py` | unit tests for that check |
| `product/service/test_v07_remote.py` | live constraint tests against `guildops_v07`, skipped unless `GUILDOPS_V07_LIVE=1` |
| `product/bin/guildops-v07-apply` | applies 001→002→003 to the linked project via `supabase db query --linked --file`, refuses if the linked ref is not `ax-guildops` (reuse `product.service.store` guard) |

## Tables (all in `guildops_v07`)

Container tables — `id uuid primary key default gen_random_uuid()`:
`games`, `guilds`, `users`, `characters`, `events`, `settlement_runs`, `auctions`.

Child tables — `id bigint generated always as identity primary key`:
`memberships`, `character_links`, `combat_power_snapshots`, `participations`, `loot_records`, `bids`, `draws`, `settlement_lines`, `ledger_entries`, `guild_policies`, `game_grades`, `game_item_categories`, `game_classes`, `invites`, `validation_issues`, `audit_events`, `model_usage_logs`.

`sessions` is a container (`uuid`) keyed by `token_hash bytea unique`; never store the raw token.

Rules:

- `guilds(game_id)` with `unique (game_id, id)`; `characters(game_id, guild_id)` with FK `(game_id, guild_id) → guilds(game_id, id)` and `unique (guild_id, id)`.
- Every guild-scoped child has `guild_id uuid not null` and composite FKs `(guild_id, <parent>_id) → <parent>(guild_id, id)` (events, characters, settlement_runs, auctions all carry `unique (guild_id, id)`).
- `memberships(user_id, guild_id, role)` with `role in ('operator','approver','member')`, unique `(user_id, guild_id)`.
- `users.is_admin boolean not null default false` — the service admin for `/admin/usage` (D64). Not a guild role.
- `combat_power_snapshots`: `value bigint >= 0`, `measured_at`, `source in ('screenshot_read','sheet','manual')`, `confirmed_by uuid not null`. No image columns anywhere in the schema.
- Period indexes: `events (guild_id, happened_at desc)`, `combat_power_snapshots (guild_id, character_id, measured_at desc)`, `ledger_entries (guild_id, character_id, created_at desc)`, `model_usage_logs (created_at desc)`, `model_usage_logs (guild_id, created_at desc)`.
- `model_usage_logs` (D64):

```sql
create table if not exists guildops_v07.model_usage_logs (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  feature text not null check (feature in ('screenshot_read','dashboard_ask','mapping','other')),
  backend text not null check (backend in ('claude_cli','anthropic_api','grok_cli')),
  model text not null,
  guild_id uuid references guildops_v07.guilds(id),
  user_id uuid references guildops_v07.users(id),
  input_tokens integer not null default 0 check (input_tokens >= 0),
  output_tokens integer not null default 0 check (output_tokens >= 0),
  cache_read_tokens integer not null default 0,
  cache_write_tokens integer not null default 0,
  cost_usd numeric(12,6),
  latency_ms integer,
  ok boolean not null,
  error_kind text
  -- no prompt, no image, no response text columns (D61, D64)
);
```

- Add a small Python helper `product/service/usage_log.py` with `record_model_call(conn_or_runner, **fields)` that maps a `claude -p --output-format json` result (`usage.input_tokens`, `usage.output_tokens`, `usage.cache_read_input_tokens`, `usage.cache_creation_input_tokens`, `total_cost_usd`, `duration_ms`, `is_error`, model from `modelUsage` keys) into one row. It must refuse fields named `prompt`, `image`, `result`, `text`. Unit test it with a synthetic JSON dict (no network).

## Apply

After static checks pass, run `./product/bin/guildops-v07-apply` once. Then run `GUILDOPS_V07_LIVE=1 python3 -m unittest product.service.test_v07_remote`. Live tests must wrap their inserts so nothing they add remains (use one SQL file per test with `begin; … rollback;` or delete what they insert).

## Tests that must FAIL the bad cases

Static (`check/test_check_v07_schema.py`, no network):
1. a container table without `uuid` primary key, or a child table with `uuid` primary key → reject;
2. a guild-scoped child without `guild_id` or without a composite FK to its parent → reject;
3. any column named like `image`, `prompt`, `screenshot`, `raw_text`, `token` (except `token_hash`) → reject;
4. any statement touching `public.` or a schema other than `guildops_v07` → reject;
5. a guild-scoped table without RLS enabled → reject.

Live (`product/service/test_v07_remote.py`, `GUILDOPS_V07_LIVE=1`):
6. inserting a participation that joins guild A's event with guild B's character fails;
7. inserting a character whose `game_id` differs from its guild's game fails;
8. inserting a `model_usage_logs` row with negative tokens fails;
9. the seed's three guilds exist and each has three synthetic characters.

`product/service/test_usage_log.py`:
10. mapping a synthetic `claude -p` JSON yields the right token/cost/latency fields;
11. passing `prompt=` or `image=` raises.

## Docs in the same change

`wiki/sources/docs/DB_TENANCY_v0.7.md` (state "applied to `guildops_v07` on <date>"), `wiki/sources/docs/REQUIREMENTS.md` (move V13 and the table part of V20 into R rows with entry points), `wiki/sources/docs/ARCHITECTURE.md` (one paragraph), `wiki/sources/docs/SERVICE_GAPS.md` (G4: schema-level tenancy exists; RLS by session still plan 15a), `STATUS.md`, `NEXT.md` (16a done → next 15a), `CHANGELOG.md`, `wiki/status.md`, `wiki/decisions.md` session note. Do not bump `VERSION`.

## Done when

```sh
python3 -m unittest check.test_check_v07_schema product.service.test_usage_log
python3 check/check_v07_schema.py
GUILDOPS_V07_LIVE=1 python3 -m unittest product.service.test_v07_remote
python3 -m unittest product.service.test_pipeline product.service.test_remote check.test_check_remote_schema check.test_check_rls
python3 check/check_pr_docs.py
```

all pass, and the final message lists changed files, the apply output (table count in `guildops_v07`, no secrets), and each command with its result.
