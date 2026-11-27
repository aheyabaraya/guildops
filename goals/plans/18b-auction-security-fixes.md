# Plan 18b — Fix two live-DB bugs in auctions (parallel run)

**Status: done.** Implementer: Grok 4.6, implementation only. Follow-up to plan 18. Runs in worktree branch `feat/p18b-fixes` at the same time as plan 19b. Do not edit docs, `product/service/v07_apply.py`, intake files, or anything outside "Files you may touch".

## Findings (verifier, live `ax-guildops`, as `guildops_app`)

Run `GUILDOPS_V07_LIVE=1 python3 -m unittest product.service.test_v07_auctions_remote` → 13 errors. Root causes:

1. **Seed readable before close.** `test_seed_not_selectable_before_close` raises `seed_selectable`. `product/db/v07/010_auctions.sql` line ~120 does `revoke select (seed) on guildops_v07.auctions from guildops_app`, but `guildops_app` already holds a **table-level** `select` on `auctions` (from 005's broad grants). In Postgres a column-level revoke does not cancel a table-level grant, so the seed stays readable. A bidder could predict the draw.
2. **Members cannot bid.** `test_member_sees_only_own_bid_before_close` fails with `new row violates row-level security policy for table "bids"` inside `place_bid` (it does `insert … on conflict … do update`). With `ON CONFLICT DO UPDATE`, the inserted row must also pass the table's **SELECT** and **UPDATE** policies, not only the INSERT policy. The `bids` select policy before close limits a member to their own bids via character ownership; the synthetic setup / policy combination rejects the row. The vector tests error for the same reason (their setup places bids as members).

`012_app_crypto_grants.sql` (already applied) fixed an earlier `permission denied for schema extensions`.

## Files you may touch

- New: `product/db/v07/013_auction_fixes.sql` (idempotent, `guildops_v07` only; do **not** edit `010_auctions.sql`)
- `product/service/test_v07_auctions_remote.py` (only to fix test setup if a test, not the schema, is wrong — explain why in the final message)
- `product/face/lib/data/bids-postgres.js` (only if reads must move to `auctions_public`)
- `check/check_v07_schema.py` + its test (add a static rule, see below)
- this file's Status line

## Fix

1. In `013`:
   - `revoke select on guildops_v07.auctions from guildops_app;` then `grant select (<every column except seed>) on guildops_v07.auctions to guildops_app;` — list columns explicitly (id, guild_id, event_id, item_name, start_minor, status, loot_record_id, qty, unit_minor, closes_at, rule, rule_classes, seed_hash, closed_at, created_by, plus any other non-seed column that exists).
   - Make sure every function that reads `seed` (draw/close) is `security definer` with `set search_path = guildops_v07, pg_temp`, or reads it through a definer helper `auction_seed(p_auction uuid) returns bytea` that returns the seed **only when `closed_at is not null` or when called from `close_auction`** — simplest: only `close_auction` (definer) reads the seed column; the face reads `auctions_public`.
   - Grep all of `010` for `select * from guildops_v07.auctions` / `auctions.*` inside `security invoker` functions and change them to explicit non-seed columns, or those functions will start failing with column privilege errors.
2. Bids:
   - Rewrite `place_bid`'s write as: `update … where auction_id = … and character_id = …; if not found then insert …; end if;` (no `ON CONFLICT`), **or** make `place_bid` `security definer` with its existing explicit checks (ownership, eligibility, open, B2/B4) — choose definer: `place_bid` and `withdraw_bid` already enforce every rule; keep them the only write path; then `revoke insert, update on guildops_v07.bids from guildops_app` so nobody can bypass the checks with a direct insert.
   - Keep the bids SELECT policy: before close a member sees only bids for characters they own (`characters.owner_user_id = app.user_id`) plus the count via `auction_bid_count`; after close all bids of the guild.
   - If synthetic characters in the seed have no `owner_user_id`, the **test setup** must set it for the acting member (that is a test fix, allowed).
3. Static check: `check/check_v07_schema.py` rejects a `revoke select (<col>)` when the same file set also grants table-level `select` on that table to the same role (catch this class of bug), and rejects `on conflict` inside a `security invoker` function that writes a table with RLS.

## Done when (in your worktree)

```sh
python3 check/check_v07_schema.py
python3 -m unittest check.test_check_v07_schema
cd face && node --test lib/ && cd ..
```

pass. You cannot run live tests (no linked project in the worktree). Final message: changed files, the exact SQL objects changed, and "LIVE tests need 013 applied by the verifier". Never print connection strings. No commit/push/deploy.
