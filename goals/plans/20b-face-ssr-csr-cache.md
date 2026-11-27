# Plan 20b — Region, SSR/CSR boundary, per-route data, caching (parallel run)

**Status: open.** Implementer: Grok 4.6, implementation only. Structure fixed by the verifier. Runs in the main checkout on `feat/v07-functions` at the same time as plan 20a (SQL, another worktree). Decision D68.

## Problem (measured by the verifier)

- Functions run in `iad1`; the DB is in Singapore.
- Area navigation uses plain `<a>` → every click is a full document load.
- `/g/[guild]` runs `getGuild` + `getFaceState` (≥ 14 DB round trips) and then renders **`fixtureModel`** (synthetic constants), even with the Postgres backend. Real data never reaches the area bodies.
- The screenshot pack files are read from disk on every request.

## Contract (fixed, do not change)

`product/face/lib/contract/face_read.schema.json`. Plan 20a implements it in SQL (`guildops_v07.face_read(token_hash, guild, area, tab, period)`). You implement the face against it. The fixture store must return the **same shape**.

## Parallel-run contract

Do not edit `schema/**`, `product/service/test_v07_*`, `check/check_v07_schema.py`. Edit docs at the end (you own docs in this pair). Never read `var/`, workbooks, screenshots, `.env*`, tokens. No commit/push/deploy, no Vercel/Supabase commands.

## 1. Region

`product/face/vercel.json`: add `"regions": ["sin1"]` (Singapore, same as `ax-guildops`). Keep `"framework": "nextjs"`.

## 2. One read per page

- `product/face/lib/data/read.js`: `faceRead({ cookieValue, guild, area, tab, period })`.
  - postgres backend: `sql\`select guildops_v07.face_read(${tokenHash}, ${guild}, ${area}, ${tab}, ${period}) as r\`` — **one statement, no `sql.begin`, no `set local role`** (020a sets the login role default; `face_read` sets `app.user_id` itself). `tokenHash` = sha256 of the cookie or null.
  - fixture backend: build the same payload from the fixture state (move synthetic constants out of `lib/model.js` into the fixture store so there is one source of truth).
  - validate the payload in dev/test against the contract (`ajv` dev dependency is fine) and throw on mismatch.
- `app/g/[guild]/page.js`: call `faceRead` once. Map `status` 401 → `unauthorized()`, 403 → `forbidden()`, 404 → `notFound()`. Pass the payload to the area view. Remove the `getGuild` + `getFaceState` path from page render (writes and staff-only previews keep their own routes).
- Staff extras (pending runs with draft amounts, split preview) load only on operator/approver areas (`raid`, `approve`) through their own server call — never on member pages.
- Keep `loadFrame` (python spawn) out of the Vercel path entirely: only when `GUILDOPS_FACE_LIVE=1` and not `process.env.VERCEL`.

## 3. SSR / CSR boundary

| Part | Render | Why |
| --- | --- | --- |
| Page shell, area nav, top bar, access decisions | **SSR (server component)** | session check and role must never reach the client as trust |
| Area body first paint (home chips/lists, roster, raids, bank rows, memo) | **SSR** from `faceRead` payload | one round trip, no client waterfall, no draft amounts in client bundles |
| Area/tab/period switching | **Client navigation** via `next/link` (prefetch on) | instant moves; the server still renders each route |
| Roster sort (투력순/참여율순) | **CSR** on the already-loaded rows | no server trip for a view-only change |
| Chat launcher panel | **CSR** | already client |
| Screenshot drop, confirmation edits | **CSR** (`ScreenshotDrop`, editable rows) posting to existing routes | interactive form |
| Bid card inputs, countdown, live status | **CSR** polling `GET /g/[guild]/auctions/[id]/live` every 10 s while open and visible (`document.visibilityState`) | fluid; never cached |
| Intake tab chips, unplaced counter | **CSR** | interactive |
| Admin usage tables | **SSR** | admin-only data |

Put client components under `product/face/components/client/` with `"use client"`; they receive only the fields they display.

## 4. Per-route data

- Each area view receives `payload.data` for its area only (contract `oneOf`). No component reads another area's data.
- Remove unused props and fixture imports from area components.
- Bundle check: the member home page HTML/RSC payload must not contain `settlement_lines`, `draft`, or any amount for non-posted rows (test).

## 5. Caching

- Server data cache: wrap `faceRead` in `unstable_cache` keyed by `[guild, area, tab, period, userKey]` where `userKey` = session user id or `anon`, tags `["g:" + guildSlug]`, `revalidate: 60`. Never cache when the backend is fixture in tests (or keep it, but tests must still see writes).
- Invalidation: every write route (`tonight`, `approve`, `connect`, `intake`, `screenshot/confirm`, `bids`, `auctions`, `invites`) calls `revalidateTag("g:" + guild)` after a successful write.
- Router cache: `next.config.mjs` `experimental.staleTimes = { dynamic: 30, static: 180 }`.
- Auctions live endpoint: `Cache-Control: no-store`, `export const dynamic = "force-dynamic"`, never in `unstable_cache`.
- Authenticated HTML: `Cache-Control: private, no-store` (no CDN caching of personal pages). Demo guild pages: may use `revalidate` via data cache only.
- Module-level cache for the screenshot pack and game profiles (read once per instance).

## 6. Observability

Add `Server-Timing: db;dur=<ms>;desc="face_read", rt;desc="<n>"` on `/g/[guild]` responses (n = DB statements issued for the request). Count statements with a thin wrapper around the postgres tagged function in `product/face/lib/data/postgres.js`.

## Feature-unit layout

Move code toward `product/face/features/<area>/{server.js, view.js, client/*.js}` for home, guild, bank, memo, bid, intake. Keep imports pointing one way: `app/*` → `features/*` → `lib/*`.

## Tests that must FAIL the bad cases

1. fixture `faceRead` payloads for every area/tab validate against the contract;
2. a member page response contains no non-posted amount and no `settlement_lines`/draft fields;
3. `/g/[guild]` issues exactly **1** DB statement on the postgres path (unit test with a fake `sql` that counts calls);
4. area nav and tabs render `next/link` anchors (check `data-` marker or the RSC link payload) — no plain full reloads for main areas;
5. write routes call `revalidateTag` (unit test with a spy);
6. auction live route sends `Cache-Control: no-store`;
7. `vercel.json` has `regions: ["sin1"]`;
8. existing product/face/bids/intake tests still pass; 375px fold still present.

## Done when

```sh
cd face && npm install && node --test lib/ && npx next build && cd ..
python3 -m unittest product.service.test_next_face product.service.test_face_bids product.service.test_face_intake
python3 check/check_pr_docs.py
```

pass. Docs: FUNCTIONAL_SPEC (SSR/CSR table, caching), ARCHITECTURE (one-call read, region), REQUIREMENTS (new R rows), STATUS, NEXT, CHANGELOG, wiki/decisions (D68 row is already there — do not duplicate).
