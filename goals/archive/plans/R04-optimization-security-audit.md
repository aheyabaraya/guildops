# R04 — Optimization and security audit (research + code review, no code changes)

**Status: open.** Researcher: Grok 4.6. Read-only on code. Write only the report file. Work on the branch tip `feat/v07-functions` in your own worktree.

## Goal

List the optimization and security problems that commonly hit sites like this one, check each against **our** code, and report what applies, with evidence (file:line) and a concrete fix. min decides what to fix next.

## Our stack (read the code, do not assume)

Next.js 15 App Router on Vercel (`product/face/`, region `sin1`), Postgres on Supabase `ax-guildops` via the `postgres` npm driver through the Supavisor transaction pooler, schema `guildops_v07` with RLS and an app role `guildops_app` (`product/db/v07/*.sql`), session cookie `go_session` (sha256 hashed in DB), invite-link sessions, `face_read` one-call reads with `unstable_cache`, file uploads (xlsx via exceljs, images for screenshot reading via `claude -p` locally / Anthropic API later), Python tooling (`product/service/`, `ax-agent/`).

## Part A — research (cite sources)

For each topic, find 1–3 authoritative sources (OWASP, Next.js docs, Vercel docs, Supabase/Postgres docs, Node security guides, well-known incident write-ups) and summarize the common failure in 2–3 lines:

Security: session fixation/rotation, cookie flags, CSRF on route handlers and server actions, open redirects, authz on every route (IDOR), RLS bypass via definer functions, SQL injection through dynamic SQL in plpgsql, `search_path` hijack, secrets in client bundles/`NEXT_PUBLIC_*`, server-component data leaking into RSC payloads, cache poisoning / cross-user data via `unstable_cache` or CDN, `Cache-Control` on personal pages, file upload risks (zip bombs in xlsx, huge sheets, formula/CSV injection on export, image decompression bombs, MIME spoofing), SSRF, rate limiting and brute force on invite tokens, invite token entropy/expiry/one-time use, logging secrets/PII, prompt injection through screenshot text, dependency vulnerabilities (`npm audit`), security headers (CSP, HSTS, X-Frame-Options/frame-ancestors, Referrer-Policy, Permissions-Policy), clickjacking, middleware bypass patterns in Next.js, error pages leaking stack traces.

Optimization: cold starts and connection pooling with Supavisor (prepared statements off, `max` connections per instance), N+1 and sequential awaits, over-fetching in RSC payloads, bundle size of client components, `next/link` prefetch costs, `unstable_cache` key explosion and memory, revalidation storms, image/xlsx parsing on the request path, missing DB indexes for the read functions, trigger cost on write paths, pagination limits, `force-dynamic` overuse, region placement.

## Part B — check our code

For every topic above, mark **applies / does not apply / not verifiable** with evidence:
- point to exact files and lines (`product/face/lib/data/*.js`, `product/face/app/**/route.js`, `product/face/middleware.js`, `product/face/next.config.mjs`, `product/db/v07/*.sql`, `product/face/lib/intake/parse.js`, `product/face/lib/screenshot/*.js`, `product/bin/*`);
- run what is safe to run locally: `cd face && npm audit --omit=dev --json` (summarize counts and the top advisories), `npx next build` (note route sizes and First Load JS), grep for `NEXT_PUBLIC_`, `dangerouslySetInnerHTML`, `security definer` without `set search_path`, `format(`/`execute` in plpgsql with string concatenation, `console.log` of tokens/cookies, `redirect(` with user-controlled URLs;
- for SQL, list every `security definer` function and say what it exposes to `guildops_app`;
- check `face_read`/RLS indexes: for each table the read functions filter on, is there a matching index? (read `product/db/v07/*.sql`, do not connect to the DB).

## Never

Modify code, SQL, config, or docs other than the report. Read `var/`, workbooks, screenshots, `.env*`, tokens, `product/db/supabase/.temp`. Connect to the database. Deploy.

## Output

`goals/reports/R04-optimization-security-audit.md`:
1. Summary table: finding · category (security/optimization) · severity (critical/high/medium/low) · applies? · file:line · fix (1–2 lines) · effort (S/M/L).
2. Details per finding with evidence and source links.
3. "Already handled" list (things we checked that are fine, with evidence).
4. Top 5 recommended next fixes in order.
Final message: counts by severity and the top 5.
