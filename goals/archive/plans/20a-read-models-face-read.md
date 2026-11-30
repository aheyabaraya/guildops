# Plan 20a — Read models computed on write, one-call `face_read` (parallel run)

**Status: open.** Implementer: Grok 4.6, implementation only. Structure fixed by the verifier. Runs in worktree branch `feat/p20a-read` at the same time as plan 20b (face side). Decision D68 (min, 2026-11-24): compute when the treasurer writes, read stored results; every page route gets only its own data in one round trip; fluid parts (auctions) are read live.

## Problem (measured by the verifier)

- Vercel functions run in `iad1`, the DB is in Singapore. Each round trip ≈ 0.2 s.
- One `/g/[guild]` render does ≥ 14 sequential DB round trips: `getGuild` and `getFaceState` each open a transaction (BEGIN, `set local role`, `set_config`, several queries, COMMIT), and `getFaceState` reads policies, **all** runs, draft lines, roster, snapshots regardless of the area.
- Totals (shares, bank, attendance) are recomputed from base rows on every read.

## Contract (fixed, do not change)

`product/face/lib/contract/face_read.schema.json` — the JSON one page receives. Your SQL must return exactly that shape (validate in tests). Plan 20b builds the face against the same file.

## Parallel-run contract

- Create only the files listed. Do not edit `product/face/**` except adding `product/face/lib/contract/` test fixtures if needed, docs, `VERSION`, other plans' files.
- Never read `var/`, workbooks, screenshots, `.env*`, `product/db/supabase/.temp`, tokens. No remote SQL, no commit/push/deploy. The verifier applies SQL and runs live tests.

## Files you create

| File | Content |
| --- | --- |
| `product/db/v07/016_read_models.sql` | rollup tables, guild version, triggers, `rebuild_read_models(guild)` |
| `product/db/v07/017_face_read.sql` | `face_read(...)`, `auction_live(...)` |
| `product/db/v07/018_login_role_default.sql` | `alter role guildops_app_login set role guildops_app;` guarded with `do $$ … if exists … $$` (role may not exist in a fresh project) |
| `product/service/test_v07_read_models_remote.py` | live tests (skipped unless `GUILDOPS_V07_LIVE=1`) |
| `check/test_check_v07_schema.py` additions | static rules below (edit `check/check_v07_schema.py` too) |

## 016 — read models (computed on write)

Rollup tables (child tables, bigint ids or composite PKs, all `guild_id uuid` + composite FKs per D58, RLS `to guildops_app` with the same membership/demo rules as their base tables):

| table | key | columns | maintained by |
| --- | --- | --- | --- |
| `rm_guild_version` | `guild_id` PK | `version bigint`, `updated_at` | every trigger below: `version = version + 1` |
| `rm_character_day` | `(guild_id, character_id, day)` | `attend_n int`, `share_posted_minor bigint`, `bank_delta_minor bigint` | triggers on `participations` (present), `ledger_entries` (credit/adjustment/payment rows) |
| `rm_guild_day` | `(guild_id, day)` | `events_n`, `posted_minor`, `remainder_minor`, `bank_delta_minor` | triggers on `events`, `ledger_entries`, `settlement_runs` |
| `rm_character_power` | `(guild_id, character_id)` | `value bigint`, `measured_at` | trigger on `combat_power_snapshots` (keep latest only) |
| `rm_character_bank` | `(guild_id, character_id)` | `balance_minor bigint` | trigger on `ledger_entries` |

Rules:
- Triggers are `after insert or update or delete … for each row`, trigger functions `security definer`, `set search_path = guildops_v07, pg_temp`, idempotent math (on update/delete subtract the old row's contribution, add the new one). Day = `(happened_at at time zone 'Asia/Seoul')::date` for events; ledger rows use their `created_at` in the same zone.
- `rebuild_read_models(p_guild uuid)` (definer, operator/admin only via caller check or not granted to `guildops_app`; the verifier runs it as owner): truncates the guild's rollup rows and rebuilds from base tables. Run it once at the end of 016 for every existing guild.
- Read models never contain draft amounts: only `ledger_entries` (posted) feed money columns. Drafts stay in `settlement_runs`/`settlement_lines`.

## 017 — `face_read`

```sql
create or replace function guildops_v07.face_read(
  p_token_hash bytea,      -- sha256 of the go_session cookie, or null
  p_guild text,            -- slug or uuid (use guild_uuid())
  p_area text,             -- home | guild | bank | memo
  p_tab text,              -- guild: roster|raids|contribution|source ; bank: split|sales|ledger|support|checks|warehouse ; else null
  p_period text,           -- 1d | 7d | 30d
  p_today date default (now() at time zone 'Asia/Seoul')::date
) returns jsonb
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
```

Inside, in this order, all in the one statement the caller sends:
1. Resolve session via the existing definer `find_session(p_token_hash)` (null hash → no user). `perform set_config('app.user_id', coalesce(user_id::text, ''), true);` so every following read goes through RLS.
2. Resolve guild (`guild_uuid`), membership role. Demo guild without session → role `member` view. Non-demo without session → `{ok:false,status:401,data:null,…}`; session without membership → 403; unknown guild → 404. Never include any row data when `ok=false`.
3. `range` from `p_period` ending at `p_today` (1d = today, 7d = today−6, 30d = today−29).
4. Read **only** the requested area/tab, **from rollups** where the contract has totals/chips/roster stats:
   - home: chips from `rm_character_day` (sum over range) + `rm_character_bank`; combat from `rm_character_power`; raids = events in range joined with my participation and posted share (state `posted` if a posted line exists for me, `calculated` if a draft run exists, else `pending`; `share_minor` only when posted); items = my auctions (open/won/lost) max 20; bank_lines = my ledger rows in range max 50.
   - guild/roster: characters + `rm_character_power` + attendance from `rm_character_day` in range; max 300.
   - guild/raids, contribution, source (source from `sheet_tabs` committed, name/area/calc_role only — never cells).
   - bank/<tab>: totals from `rm_guild_day`/`rm_character_bank`; rows per tab (split = settlement runs in range with state; amounts only when posted, or when role is operator/approver; sales = auction results; ledger/support/warehouse = ledger kinds; checks = sheet_tabs with calc_role `result`, amount null).
   - memo: notes from memo-area sheet tabs (title only), reviews from `validation_issues` (title, severity).
5. `version` = `rm_guild_version.version`.
Return `jsonb_build_object(...)` matching the contract. Cap arrays at the contract `maxItems`.

`auction_live(p_token_hash bytea, p_guild text, p_auction uuid) returns jsonb` — same session/RLS pattern; returns `{status, closes_at, bid_count, my_bid:{min,max}|null, rule, seed_hash, result?:{...}}`; the seed only after close. No caching by design (fluid).

`grant execute` on both to `guildops_app`. No other new grants.

## 018 — login role default

`alter role guildops_app_login set role guildops_app;` so a pooled connection starts as the app role and the face can skip `set local role` (one fewer round trip). Keep `guildops_app_login` with no direct grants.

## Tests that must FAIL the bad cases

Live (`GUILDOPS_V07_LIVE=1`, `begin … rollback`, as `guildops_app` where it matters):
1. `face_read` output for every area/tab validates against `product/face/lib/contract/face_read.schema.json` (use `jsonschema` if installed, else a small validator in the test);
2. member payload never has a non-null `amount_minor`/`share_minor` on a row whose state is not `posted`;
3. no session + non-demo guild → status 401 and `data` null; other guild's member → 403; unknown slug → 404;
4. after inserting synthetic participations/ledger rows, rollups equal a from-scratch recomputation (compare with `rebuild_read_models` result on a copy or recompute inline);
5. `rm_guild_version.version` increases on each write and not on reads;
6. `auction_live` hides the seed before close;
7. one call: `face_read` performs no writes (assert version unchanged after a read).

Static (`check/check_v07_schema.py`): every `rm_*` table has RLS enabled and a policy `to guildops_app`; trigger functions set `search_path`; `face_read` is `security invoker`.

## Done when (in your worktree)

```sh
python3 check/check_v07_schema.py
python3 -m unittest check.test_check_v07_schema
```

pass; final message lists files and "LIVE tests need 016–018 applied by the verifier".
