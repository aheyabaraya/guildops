# Plan 15a — Session access and v07 data layer for the face

**Status: done.** Implementer: Grok 4.6 (`./product/bin/grok-implement goals/archive/plans/15a-session-and-v07-data.md`). Verifier: the planning session. Decisions: D56, D58, D62, D63. Read `wiki/sources/implementation/GuildOps_AX_Direction_v0.7.md` §06, `wiki/sources/docs/DB_TENANCY_v0.7.md`, `product/db/v07/*.sql`, `product/face/` (all), `product/service/test_next_face.py`.

## Goal

1. The Next face reads and writes through **one data layer** with two backends: `fixture` (synthetic, used by tests and when no DB URL) and `postgres` (schema `guildops_v07` in `ax-guildops`).
2. Every page and route decides access with **sessions**: cookie `go_session` → sha256 hash → `guildops_v07.sessions` (not expired, not revoked) → user → membership → role. One function `requireGuildRole(session, guildId, roles)`.
3. Before Discord, sessions come from **invite links** the operator creates. A **demo guild** (synthetic seed) is readable without a session.

## Never

- Read `var/`, workbooks, screenshots, `.env*`, `product/db/supabase/.temp`, tokens, `~/Downloads`. Never print a connection string or token.
- Store a raw session or invite token anywhere (DB, logs, URLs after redemption). Only sha256 hashes.
- Touch `public.*` or any schema except `guildops_v07`. Never `aheyabaraya_prod`.
- Commit, push, deploy, create Vercel projects, set env vars on Vercel.

## Data layer — `product/face/lib/data/`

| File | Role |
| --- | --- |
| `index.js` | `getStore()` → `postgres` if `process.env.GUILDOPS_DATABASE_URL` is set and `GUILDOPS_FACE_BACKEND !== "fixture"`, else `fixture` |
| `fixture.js` | current synthetic data (move from `lib/fixture.js`), plus in-memory sessions/invites so tests can exercise the session flow |
| `postgres.js` | `postgres` npm package (porsager). Every query runs in `sql.begin(async tx => { await tx\`select set_config('app.user_id', ${userId ?? ''}, true)\`; ... })` so RLS policies apply. Query only `guildops_v07.*` |
| `session.js` | `createSession`, `readSession(cookieValue)`, `revokeSession`, `requireGuildRole` |

Store interface (both backends implement it): `listGuildsForUser`, `getGuild(guildId)`, `getHome(guildId, characterId, period)`, `getGuildArea(guildId, tab, period)`, `getBankArea(guildId, tab, period)`, `getMemoArea(guildId)`, `recordAttendance(...)`, `createInvite(...)`, `redeemInvite(token)`, `findSession(tokenHash)`, `insertSession(...)`, `revokeSession(id)`. Keep the shapes the current components already render so `GuildFace`/`areas.js` change little.

Snippet (session read):

```js
import { createHash, randomBytes } from "node:crypto";
export const COOKIE = "go_session";
export const hash = (t) => createHash("sha256").update(t).digest();
export async function createSession(store, userId, provider = "invite") {
  const token = randomBytes(32).toString("base64url");
  await store.insertSession({ userId, tokenHash: hash(token), provider,
    expiresAt: new Date(Date.now() + 30 * 864e5) });
  return token; // caller sets cookie: HttpOnly; Secure (prod); SameSite=Lax; Path=/; Max-Age=2592000
}
export async function requireGuildRole(store, session, guildId, roles) {
  if (!session) return { ok: false, status: 401 };
  const m = await store.membership(session.userId, guildId);
  if (!m || !roles.includes(m.role)) return { ok: false, status: 403 };
  return { ok: true, role: m.role, characterId: m.characterId };
}
```

## Routes

- `GET /invite/[token]` → redeem (one-time, not expired) → create user if needed + membership from the invite → set cookie → redirect to `/g/[guild]`. The raw token never appears in a redirect URL or log.
- `POST /g/[guild]/invites` (operator only) → creates an invite for a role (and optional character), returns the link once.
- `POST /logout` → revoke session, clear cookie.
- `/g/[guild]` and all existing POST routes call `requireGuildRole`. Member/operator/approver come from the membership, **not** from `?role=`.
- **Dev only:** when the backend is `fixture` and `NODE_ENV !== "production"`, `?role=` still selects a synthetic user so existing tests keep working. In production `?role=` is ignored.
- Demo guild: a guild flagged `is_demo` (add column via new `product/db/v07/004_demo_and_invites.sql` if needed; keep it idempotent and inside `guildops_v07`) is readable without a session as member view; writes are refused.
- CSRF: POST routes accept only same-origin (`Origin`/`Host` match) and SameSite cookie.

## Responsive (D63)

Any screen you add (invite created card, logged-out page) works at 375px with no horizontal scroll.

## Tests (must FAIL the bad cases)

Extend `product/service/test_next_face.py` (fixture backend) and add `product/face/lib/data/*.test.mjs` run by `node --test`:

1. no session → a non-demo guild returns 401/redirect and no member data;
2. expired or revoked session → same as no session;
3. member of guild A requesting guild B → 403, no amounts;
4. member calling `/tonight`, `/connect`, `/invites`, `/approve` → 403;
5. invite redeemed twice → second time refused; expired invite refused;
6. raw token never stored: the fixture store keeps only hashes (assert no field equals the raw token);
7. production mode ignores `?role=operator`;
8. demo guild readable without session, writes refused;
9. existing face tests still pass.

Live (`GUILDOPS_V07_LIVE=1`, skipped otherwise): `product/service/test_v07_session_remote.py` inserts a synthetic user/session/membership inside a transaction and checks RLS returns rows only for that guild, then rolls back.

## Docs in the same change

FUNCTIONAL_SPEC (sessions, invites, data layer), REQUIREMENTS (V18 → R row), ARCHITECTURE, SERVICE_GAPS (G42: closed by session gating once tests pass; G3/G4 progress), STATUS, NEXT (15a done → 15b), CHANGELOG, wiki/status. Do not bump VERSION.

## Done when

```sh
cd face && npm install && node --test lib/data/ && cd ..
python3 -m unittest product.service.test_next_face
python3 -m unittest product.service.test_pipeline product.service.test_local_service check.test_check_v07_schema
python3 check/check_pr_docs.py
```

all pass; final message lists changed files and each command with its result. If `npm install` of `postgres` needs network and fails, say so and stop.
