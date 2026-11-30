# Goal plans

This folder holds **open** plans only. It does not override `AGENTS.md`, contracts, or schema.

Purpose lives in `wiki/sources/vision/PURPOSE.md`. Current numbers live in `STATUS.md`. Next work lives in `NEXT.md`. Destination architecture is `wiki/sources/implementation/` v0.4. Face lock is v0.5. Stack split is the v0.6 addendum.

Write new plans in **English**. Product UI copy (해요체) stays Korean in `DASHBOARD_SPEC.md`.

## Archive rule

After a plan is written and its development finishes, move it to `goals/archive/`. Plans 01–09, the local engine, the commander dashboard, and graph context drafts are already there (historical Korean).

Do not start the next plan’s code before the current plan is done.

## Open now

Updated 2026-11-30. Next work is in `NEXT.md`.

- `goals/v0.7-direction.md` — v0.7 direction (D50–D62). Plans 13–21 are done and archived.
- `goals/v2-sheet-fidelity.md` (handoff `goals/v2-handoff.md`) — second phase. F0–F4 are done; F5 (deployable) is open: job server deploy, web upload → `ingest_files` → `ingest_jobs`, real-guild QA.
- `goals/ui-redesign-master.md` — UI-11 (responsive and regression) and UI-12 (handoff) are open: `goals/plans/ui-11-responsive-and-regression.md`, `goals/plans/ui-12-handoff-and-portfolio.md`.
- `goals/plans/22-operator-chat-via-ax-agent.md` — proposal: operator chat through the ax-agent job server (local `claude -p`, deploy via Modal), context only rather than MCP, four guardrail layers. Waits for min's answers.
- `goals/plans/R02-verify-game-profiles.md`- `goals/plans/24-auction-balance-and-hosted-path.md` — handoff for the next PR: auction B11 balance rule (min decides first) and the hosted path (API key, Modal model on, deployed chat store, hosted walkthrough).
 — min checks the three game profiles (`unverified`).
- `goals/streams/` — stream A/B/C handoff docs and contracts. All stream PRs are merged (2026-11-30); session notes are at the end of each doc.
- `goals/memo-new-guild-template.md` — new-guild template, after GuildOps is finished.

New plans go in `goals/plans/NN-name.md` (`product/bin/grok-implement` takes that path). Discord login and membership RLS stay backlog until min approves.
