# Goal — local Next face and SQL settlement

**Status: closed 2026-11-24.** Superseded by `goals/v0.7-direction.md` (D50–D57). Plan 11 landed; plan 12 folds into v0.7 plan 16. Owner: GuildOps. Last review: 2026-11-24. This file is the implementation memo and the open plan. The classify entry and the live frame JSON landed on 2026-11-24. Plan 12 and the human consistency look are still open. Purpose: `sources/vision/PURPOSE.md`. Current slots: `sources/docs/DASHBOARD_SPEC.md`. Sheet placement: `sources/docs/SHEET_MERGE.md`. Stack split: `sources/implementation/GuildOps_AX_Service_Face_Next_and_SQL_v0.6.md`. Do not overwrite the v0.4, v0.5, or v0.6 bodies.

Plans 01–09 live in `goals/archive/plans/`. That slice’s screen is `service/web.py`. This goal removes that HTML from the product face.

Write this goal and its plans in English. On-screen copy stays Korean 해요체.

Both tracks below are one AX job. `ax-agent` classifies sheets into the frame. The guild system that agent builds renders the same frame. Do not ship one and leave the other as a later product.

The human confirmed this direction on 2026-11-23. `wiki/decisions.md` has no new D## until they say 채택. Money, identity, and table locks in `AGENTS.md` stay.

## Aim

Locally, Next paints the first screen from real workbook rows on this machine. JSON grows from `dashboard_view` to carry that frame. Money rules stay deterministic and move to Postgres functions in plan 12. Then `web.py` HTML is retired from the product face. Page regions follow D47 captures in `sources/references/UX_FLOW_RESEARCH.md`. Capture colors are not the palette (D48). D46 paper-only polish is withdrawn. Plan 10’s face is in `face/`. It still paints the synthetic fixture.

## Implementation memo

This section is the hand for the next coding session. This document change does not implement it.

### Sentence

The first screen is always an interactive 자기 현황 and 중앙 관리. Original sheets may be opened separately and are not the first screen. No sheet still uses the same empty frame. Mounts, collections, abilities, and notepads are memo.

### Track A — ax-agent

The graph stays nine nodes. `remainder_clusters` stays a work unit, not a tenth node. `human_packet` still comes before `implement` for schema lock and amount policy. `serve` does not call the graph.

What the agent must do when implementation starts:

1. Read a workbook only as local input. Known filenames stay the three guild files already named in `service/convert_local.py`. Unknown names return `unknown` and open nothing.
2. Classify each sheet into the existing clusters: `self_status` (destination week), `central` (destination bank: bank, support, checks, Hit2 warehouse), `combat_power` (roster, already read), `roster_auxiliary`, `memo` (destination review).
3. If there is no sheet, return the same empty frame. Do not invent a second home.
4. Output status stays `proposed`. `amount_effect` stays `none` on checks, support, combat, and points. No new tables. No identity merge. No posted amounts. A check beside the bank is not a ledger post.
5. Tests call `python3 ax-agent/check_node_output.py` and the session checker. Synthetic sheet names only. Do not put real character names in the node pack.

The pack already lists the clusters in `ax-agent/model-context/applications/guildops-service.json`. The missing piece is execution: classify a sheet list into that frame, or open the empty frame. The pack alone does not do that.

### Track B — guild face on real local data

Data path, local only:

1. The three workbooks on this machine.
2. `python3 -m service.convert_local` writes records and specs into gitignored `var/local-convert.sqlite`. Stdout stays counts. No paths, names, or amounts.
3. The Next face for that guild reads those rows and shows the character names and the figures so a person can judge consistency.
4. Committed tests and fixtures stay synthetic. Do not copy the sqlite, the xlsx, or the names into git, docs, or model examples.

Screens, in this order:

- 자기 현황 (week). Boss participation and distribution/items in one glance, including 내판 순번. Dated copies of 미거래 아이템 are one list.
- 중앙 관리 (bank). Bank and support together. Checks (participation counts, participation rate, weekly settlement sheets, boss-hunt points) sit beside the bank and are not a second ledger. Hit2 길드창고 sits with the bank.
- 명단. Combat power. A missing column says “아직 연결 전”, not 0. 연합원 총괄 and gear status are roster auxiliary.
- 메모. 보스탈것, collections, abilities, 하드 루미아, notepads, work sheets, 연합 규칙. No amounts.
- Sheet reader. Separate entrance. Not the first screen.

Empty slots stay empty and say so. Hit2 has no combat column and no sheet named 지원. Lordsnine has no sheet named 내판 순번. Do not fill those slots with Zeus tab names. Sheet counts differ by game. The job of splitting one activity across tabs is common. The tab inventory is not.

Current `dashboard_view` does not already contain this frame. Week rows on the Python page come from the scenario, and the Next face uses the fixture. Plan 11 adds fields from `var/` sheet records. Posted share and bank stay the deterministic ledger fields. Member JSON with draft amounts still fails. 게시 does not change the bank number. Plan 12 owns `equal_split` in Postgres. The face does not divide.

The loader still skips a sheet when `derived_sheet` matches or the name is outside `SOURCE_SHEETS`. That skip is the first-load allowlist, not a dashboard merge. Expanding the allowlist into the clusters above is part of track B. Derived settlement and point sheets are loaded as checks beside the bank, still with `amount_effect` none, not as a second copy of participation rows and not as ledger credits. Grades, tax, formulas, and opening balance stay unresolved. Do not invent numbers that are not in the sheet.

### Acceptance

A person opens each of the three guilds on this machine and sees real character names and figures in 자기 현황, 중앙, 명단, and 메모, with empty slots spoken per game. Original sheets open from a separate control. With no workbook, the same frame is empty and the treasurer can record attendance and sale price there. The system, not the treasurer, holds the money draft. That draft is not posted by this memo’s work.

CI stays green on synthetic fixtures and calls shipped entry points: `python3 -m unittest ax-agent.test_check_node_output ax-agent.test_check_session`, `python3 check/check_pr_docs.py`, and the face tests. A local run may read `var/`. That run must not print names into the repo.

### Not this change

No face code, no `SOURCE_SHEETS` expansion, no plan 11 JSON wiring, no commit, no PR merge. Do not print or commit real names.

## Order

Do not start the next plan’s code before the current plan is done.

| Step | File | One line |
| --- | --- | --- |
| 10 | `goals/archive/plans/10-next-face.md` | Done. Local Next in `face/`. Layout D47 captures. D46 withdrawn |
| 11 | `goals/plans/11-json-api.md` | Both tracks. Face reads local real rows into the first-screen frame. Agent classifies or opens the empty frame |
| 12 | `goals/plans/12-sql-split.md` | `equal_split`, remainder, `approver_must_differ` as Postgres functions |

After 12 still keeps the slots, drop `service/web.py` HTML from the product face. SQLite / DualConn CLI may remain local. Source of truth is `ax-guildops`.

## Out of scope

- Agent picking a new visual system or cloning Linear / Vercel / Attio
- Creating a Vercel project, public deploy
- Discord OAuth, bot, OCR, official game API
- Copying Toss assets or SDK
- Nicknames, xlsx, tokens, or ledger amounts in the repo, docs, or model examples. Local `var/` on this machine is the consistency check
- Overwriting v0.4, v0.5, or v0.6 bodies
- Inventing measured metrics
- Killing the running `serve` process

## Done

On this machine a member sees 자기 현황 and 중앙 from real local rows, combat or “아직 연결 전”, and no tonight form. Original sheets are a separate reader. No sheet opens the same empty frame. Checks beside the bank do not post it. Tests that call shipped entry points stay on synthetic fixtures and fail equal-split, remainder, and same-person approve. Public URL is not a done condition. The memo above is not this done state.
