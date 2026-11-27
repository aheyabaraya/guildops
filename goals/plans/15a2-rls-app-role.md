# Plan 15a2 — Make RLS actually apply: app role

**Status: implemented, live apply pending verifier.** Implementer: Grok 4.6. Follow-up to 15a. Decision D62.

## Finding (verifier, 2026-11-24)

`GUILDOPS_V07_LIVE=1 python3 -m unittest product.service.test_v07_session_remote` fails: `test_rls_returns_only_the_session_guild` sees all four synthetic guilds. Cause: both the test (`supabase db query --linked`) and the app (`GUILDOPS_DATABASE_URL` as `postgres`) connect as a role that bypasses RLS. `set_config('app.user_id')` alone does nothing then. App-side `requireGuildRole` works, but the DB layer is not a second line of defense.

## Fix

1. `product/db/v07/005_app_role.sql` (idempotent, `guildops_v07` only):
   - `create role guildops_app nologin noinherit` if missing; `grant guildops_app to postgres`.
   - `grant usage on schema guildops_v07 to guildops_app`; table privileges only as needed (select on reads; insert/update on the tables the face writes). No `truncate`, no `delete` except where a flow needs it.
   - RLS policies `to guildops_app` for select by membership via `nullif(current_setting('app.user_id', true), '')::uuid`; demo guild rows (`guilds.is_demo`) readable with no user; insert/update policies for operator writes check the membership role.
   - `security definer` functions owned by `postgres`, `set search_path = guildops_v07, pg_temp`, executable by `guildops_app`, for the steps that must run before a user is known: `find_session(token_hash bytea)`, `insert_session(...)`, `revoke_session(id)`, `redeem_invite(token_hash bytea)`. They return only the columns the face needs. `sessions` and `invites` get no direct select/insert grant to `guildops_app`.
2. `product/face/lib/data/postgres.js`: every transaction starts with `set local role guildops_app` then `select set_config('app.user_id', $1, true)`. Session and invite steps call the definer functions.
3. `product/service/test_v07_session_remote.py` and any live RLS test: inside the transaction `set local role guildops_app` before asserting visibility.
4. Add `005_app_role.sql` to `product/service/v07_apply.py`'s file list. Do not apply it yourself; the verifier applies.

## Tests that must FAIL the bad cases (live, `GUILDOPS_V07_LIVE=1`, `begin … rollback`)

1. as `guildops_app` with a member of guild A → only guild A rows (and demo) in guilds/characters/events;
2. as `guildops_app` with no user → only demo guild;
3. as `guildops_app`, direct `select * from guildops_v07.sessions` → permission denied;
4. `find_session` with an unknown hash → no row; with a revoked/expired one → no row;
5. a member trying to insert an event in guild A → denied by policy; operator → allowed.

Static: `check/check_v07_schema.py` also rejects a policy without `to guildops_app` and a definer function without `set search_path`.

## Never

Same as 15a. Do not print connection strings. Do not touch `public`.

## Done when

`cd face && node --test lib/data/ && cd ..`, `python3 -m unittest product.service.test_next_face check.test_check_v07_schema`, `python3 check/check_v07_schema.py`, `python3 check/check_pr_docs.py` pass. Live tests are run by the verifier after applying 005.
