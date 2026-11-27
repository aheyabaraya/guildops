# Plan 21a — DB hardening and read cost (parallel run)

**Status: implemented-pending-apply.** Implementer: Grok 4.6, implementation only. Structure fixed by the verifier. Source: `goals/reports/R04-optimization-security-audit.md` (on branch `docs/r03-r04-reports`; findings quoted below so you do not need it). Runs in worktree branch `feat/p21a-db` at the same time as plan 21b (face, main checkout). Decision D69.

## Parallel-run contract

- Create only `product/db/v07/019_hardening.sql`, `product/service/test_v07_hardening_remote.py`; edit only `check/check_v07_schema.py` + its test, `product/bin/guildops-wire-db`, this file's Status line.
- Do not edit `product/face/**`, docs, `product/service/v07_apply.py`, earlier SQL files (do not rewrite 001–018; override with `create or replace` in 019).
- Never read `var/`, workbooks, screenshots, `.env*`, `product/db/supabase/.temp`, tokens. No remote SQL, no commit/push/deploy.

## Contract

`product/face/lib/contract/face_read.schema.json` is now **v2**: top-level `v: 2`, new required `staff` (object for operator/approver, `null` otherwise), and status 404 replaces 403. `face_read` must return exactly this.

## Changes in `019_hardening.sql`

| ID | Change |
| --- | --- |
| S3 | `insert_session`: revoke execute from `guildops_app`. Session creation happens only inside a new definer `redeem_invite_create_session(p_invite_hash bytea, p_session_hash bytea, p_expires_at timestamptz, p_ip_hash bytea)` that (a) validates the invite (unused, unexpired) atomically with `for update`, (b) marks it used, (c) creates or reuses the user, membership, and the session row, (d) returns `{guild_slug, user_id}`. `revoke_session(p_id)`: allow only when the session's `user_id` = `nullif(current_setting('app.user_id',true),'')::uuid`. |
| S4 | `sessions` add `last_seen_at timestamptz`; `find_session` returns nothing when `expires_at < now()` or `last_seen_at < now() - interval '7 days'`, and updates `last_seen_at` at most once per hour. New definer `revoke_all_sessions()` for the caller. Default lifetime set by the app (14 days). On membership delete, revoke that user's sessions for nothing else (sessions are user-wide; membership removal already cuts access via RLS) — just document. |
| S9 | Table `auth_attempts(id bigint identity, ip_hash bytea, kind text, ok boolean, at timestamptz default now())` (RLS on, no grants). `redeem_invite_create_session` refuses with `rate_limited` when the same `ip_hash` has ≥ 10 failed attempts in 15 minutes, and records every attempt. Old rows: delete > 1 day old inside the same function (cheap housekeeping). |
| S10 | `create_invite` (or the invite insert policy): an operator may create only `role = 'member'` invites. `operator`/`approver` invites require `users.is_admin` for the caller. Raise `invite_role_forbidden`. |
| S12 | In `place_bid`, `withdraw_bid`, `close_auction`, `cancel_auction_result`, `extend_auction`, `open_auction` (definers): first line `if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then raise exception 'actor_mismatch'; end if;` |
| S13 | `face_read` and `auction_live`: first line `if current_user <> 'guildops_app' then raise exception 'app_role_required'; end if;` so they can never run with the owner's rights. `product/bin/guildops-wire-db`: after the password step also run `alter role guildops_app_login set role guildops_app;` |
| S16 | `face_read`: no session → 401 for **any** non-demo slug, known or unknown. Session but not a member, or unknown slug → **404**. Never 403. |
| O3 | `face_read` returns `staff` for operator/approver: `split_method_default` from `guild_policies` and up to 50 non-posted runs (state `calculated`/`pending`, totals, `created_by_me`). Members and anonymous: `staff: null`. |
| O5 | Replace date-cast filters (`(happened_at at time zone …)::date between …`) with timestamptz bounds computed once: `v_from := (v_start::timestamp at time zone 'Asia/Seoul'); v_to := ((v_end + 1)::timestamp at time zone 'Asia/Seoul');` and `happened_at >= v_from and happened_at < v_to` (same for ledger `created_at`). |
| O6 | Indexes (`create index if not exists`): `characters (guild_id, owner_user_id)`, `settlement_runs (event_id)`, `settlement_runs (guild_id, status)`, `auctions (guild_id, status)`, `auction_results (auction_id, rank)`, `bids (auction_id)`, `ledger_entries (guild_id, created_at desc)`, `participations (guild_id, character_id)`, `sheet_tabs (guild_id, intake_id)`, `invites (token_hash)` if missing. |

Keep `face_read` one statement, `security invoker`, `set search_path = guildops_v07, pg_temp`.

## Tests that must FAIL the bad cases (live, `GUILDOPS_V07_LIVE=1`, `begin … rollback`, as `guildops_app` unless stated)

1. `guildops_app` calling `insert_session` directly → permission denied;
2. redeem twice with the same invite → second refused; 11th failed attempt from one `ip_hash` within 15 min → `rate_limited`;
3. `revoke_session` on another user's session → refused/no row changed;
4. expired or 8-day-idle session → `find_session` returns nothing;
5. operator creating an `approver` invite → `invite_role_forbidden`; admin can;
6. `place_bid`/`close_auction` with `p_actor` ≠ `app.user_id` → `actor_mismatch`;
7. `face_read` called as the owner role (no `set local role`) → `app_role_required`;
8. no session: unknown slug and real non-demo slug both 401; member of A asking for B and unknown slug both 404;
9. operator payload has `staff` with pending runs; member payload `staff` is null; both validate against the v2 contract;
10. all previous live suites still pass (`product.service.test_v07_*`), updating only assertions that the v2 contract changes (403 → 404, `v` 1 → 2).

Static: `check/check_v07_schema.py` requires every definer that takes `p_actor` to compare it to `app.user_id`; rejects `grant execute on function guildops_v07.insert_session` to `guildops_app`.

## Done when

`python3 check/check_v07_schema.py` and `python3 -m unittest check.test_check_v07_schema` pass. Final message lists files and "LIVE needs 019 applied by the verifier".
