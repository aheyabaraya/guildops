# Plan 21b — Face hardening and request cost (parallel run)

**Status: open.** Implementer: Grok 4.6, implementation only. Structure fixed by the verifier. Source: R04 audit (findings quoted below). Runs in the main checkout on branch `feat/p21-hardening` at the same time as plan 21a (SQL, another worktree). You own docs in this pair. Decision D69.

## Parallel-run contract

Do not edit `schema/**`, `product/service/test_v07_*`, `check/check_v07_schema.py`, `product/bin/guildops-wire-db`. Never read `var/`, workbooks, screenshots, `.env*`, tokens. No commit/push/deploy, no Vercel/Supabase commands.

## Contract

`product/face/lib/contract/face_read.schema.json` is now **v2** (`v: 2`, required `staff` block for operator/approver, `null` otherwise; 404 replaces 403). Update the fixture store and validators to v2. The SQL side (21a) adds `redeem_invite_create_session(p_invite_hash bytea, p_session_hash bytea, p_expires_at timestamptz, p_ip_hash bytea) returns jsonb {guild_slug, user_id}` and `revoke_all_sessions()`; `insert_session` is no longer callable by the app.

## Changes

| ID | Change |
| --- | --- |
| S1 / S17 | `GET /invite/[token]` no longer redeems. It renders a token-free confirmation page ("이 길드에 들어가요" button) with `Referrer-Policy: no-referrer`; the token travels in a hidden form field from a short-lived **HttpOnly cookie** set by the GET (`__Host-go_invite`, 10 min) — not in the page HTML. `POST /invite` (same-origin check) reads that cookie, calls `redeem_invite_create_session` with sha256(invite), sha256(new session token), expiry now+14d, and sha256(client IP + server salt `GUILDOPS_IP_SALT` or a constant if unset), sets the session cookie, clears the invite cookie, redirects to `/g/<slug>`. Link-preview bots that only GET can no longer burn invites. |
| S2 | Before `exceljs` load: inspect the zip central directory (use `fflate` `unzip` with a `filter` that reads `originalSize` without inflating, or an equivalent) and reject when entries > 300, any entry > 20 MB uncompressed, total uncompressed > 60 MB, or compression ratio > 100. Then load with the streaming reader (`ExcelJS.stream.xlsx.WorkbookReader`) and stop at 100 sheets, 5 000 rows and 200 columns per sheet; mark truncated tabs `truncated: true` (shown in the intake list). |
| S4 / S15 / S5 | Session lifetime 14 days. Cookie name `__Host-go_session` in production (Secure, Path=/, no Domain, HttpOnly, SameSite=Lax); `go_session` only when `NODE_ENV !== "production"`. `secure` is `NODE_ENV === "production"` **always** — remove the `GUILDOPS_FACE_DEV_ROLE` influence on cookie flags. Add `POST /logout-all` → `revoke_all_sessions()`. |
| S6 | `next.config.mjs` `headers()` for all routes: `Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` (invite pages override to `no-referrer`), `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`, `Strict-Transport-Security: max-age=63072000; includeSubDomains`. Verify the app still renders (Next inline bootstrap needs `'unsafe-inline'` for scripts; do not add a nonce system now). |
| S7 | Screenshot upload: ignore `file.type`; sniff magic bytes (PNG `89 50 4E 47`, JPEG `FF D8 FF`, WebP `RIFF….WEBP`), read width/height from the header without full decode, reject > 4096 px on a side or > 16 MP. |
| S8 | `claude -p`: scope the tool to the one temp file: `--allowedTools "Read(<tmpdir>/<file>)"` and `--disallowedTools Bash,Write,Edit,WebFetch,WebSearch`. Model output stays a proposal: rows validated against the profile, unknown names → null, never auto-written. |
| S10 | Invite form shows only `member` for operators; staff roles only for admins (the DB enforces it too). |
| S11 | Intake routes: every action with an `intake_id` checks it belongs to the URL guild (store method takes `guildId` and queries `where id = … and guild_id = guild_uuid(…)`); mismatch → 404. |
| S14 | `POST /g/[guild]/connect` (local workbook path → Python): return 404 when `process.env.VERCEL` is set. Locally, spawn Python with a minimal env (`PATH`, `HOME`, `PYTHONPATH`, `GUILDOPS_*` only), never the whole `process.env`. |
| S33 / S37 | Pin `"next": "15.5.29"` (exact) in `product/face/package.json`. Remove the unused `experimental.serverActions` config. |
| O2 | Area nav links: default prefetch (do not pass `prefetch={true}`). Period and tab links: `prefetch={false}`. |
| O3 | `page.js` stops calling `staffExtras`; operator/approver UI reads `payload.staff` from the same `faceRead`. Exactly one DB statement per `/g/[guild]` render for every role. |
| O7 | Keep cache key by session hash, but cap: do not cache payloads with `status !== 200`, and do not cache staff payloads (they carry draft totals). |
| S16 | Map 404 from `face_read` for non-member sessions; no 403 page path for guild reads. |

## Tests that must FAIL the bad cases

1. GET `/invite/<token>` does not redeem (store shows invite unused) and the HTML does not contain the token; POST without the invite cookie → refused; POST with it → session cookie set, invite used;
2. a crafted zip with a 1 GB declared uncompressed entry (build it in the test without allocating 1 GB: write central directory sizes) → rejected before load; a 6 000-row synthetic sheet → stored rows capped at 5 000 with `truncated`;
3. production-mode cookie options are `secure: true` even with `GUILDOPS_FACE_DEV_ROLE=1`; name starts with `__Host-`;
4. response headers include CSP with `frame-ancestors 'none'`, nosniff, Permissions-Policy, HSTS;
5. a `.png` named file with JPEG bytes passes only as JPEG; a text file renamed `.png` → rejected; a 20 000×20 000 PNG header → rejected before decode;
6. the claude CLI argv contains the scoped `Read(...)` and the disallowed tool list (unit test on the argv builder);
7. operator invite form has no staff role options; admin's does;
8. intake action with another guild's `intake_id` → 404;
9. connect route → 404 when `VERCEL=1`; spawned env has no unexpected keys;
10. `/g/[guild]` issues exactly 1 statement for member **and** operator (fake sql counter); operator UI renders pending runs from `payload.staff`;
11. period/tab links render `prefetch={false}` (RSC link payload `"prefetch":false`), area links do not force `true`;
12. all existing product/face/bids/intake tests pass (update only for v2 contract and 404).

## Done when

```sh
cd face && npm install && node --test lib/ && npx next build && cd ..
python3 -m unittest product.service.test_next_face product.service.test_face_bids product.service.test_face_intake
python3 check/check_pr_docs.py
```

pass. Docs: FUNCTIONAL_SPEC (invite flow, headers, limits), REQUIREMENTS (new R rows), SERVICE_GAPS (G17 upload limits now partly closed — say exactly what), STATUS, NEXT, CHANGELOG, wiki/status. Do not bump VERSION (the verifier decides at merge).
