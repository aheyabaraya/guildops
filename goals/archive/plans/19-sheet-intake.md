# Plan 19 — Sheet intake into three areas with zero missing tabs (parallel run)

**Status: implemented.** Implementer: Grok 4.6, **implementation only**. Structure, names, and rules below are fixed by the verifier; do not redesign them. Decisions: D55, D20, D14. Read `ax-agent/classify_frame.py` (and its test), `wiki/sources/docs/SHEET_MERGE.md`, `wiki/sources/docs/SCREEN_DESIGN.md` S8, `product/face/components/areas.js` `IntakeArea`, `product/face/app/g/[guild]/connect/route.js`.

## Parallel-run contract (read first)

This plan runs **at the same time** as plan 17 (screenshot read, main checkout) and plan 18 (bids, another worktree). You work in your own git worktree on branch `feat/p19-intake`. The verifier merges.

- **Create only the new files listed in "Files you create".**
- **Shared files: only the exact edits in "Allowed edits to shared files".** No reformatting, no reordering, no CSS in `globals.css`.
- **Do not edit any docs** (`STATUS.md`, `NEXT.md`, `CHANGELOG.md`, `wiki/*`, `wiki/sources/docs/*`, `goals/*` except this file's Status line).
- **Do not edit** `product/service/v07_apply.py`, `product/service/test_next_face.py`, `product/face/lib/data/fixture.js` body, `product/face/lib/data/postgres.js` body, `product/face/app/globals.css`, `ax-agent/classify_frame.py` existing behavior (you may add a new function; existing tests must keep passing), `VERSION`.
- Never read `var/`, real workbooks, screenshots, `.env*`, `product/db/supabase/.temp`, tokens, `~/Downloads`. Build synthetic xlsx inside tests only. No remote SQL. No commit/push/deploy.

## Files you create

| File | Content |
| --- | --- |
| `product/db/v07/011_sheet_tabs.sql` | tables + functions + RLS below, idempotent, `guildops_v07` only |
| `ax-agent/intake_rules.json` | the single rule table both classifiers read (see Rules) |
| `ax-agent/classify_any.py` | `classify_workbook(tab_names: list[str]) -> list[dict]` reading `intake_rules.json`; CLI `python3 ax-agent/classify_any.py name1 name2 …` prints JSON |
| `ax-agent/test_classify_any.py` | unit tests |
| `product/face/lib/intake/classify.js` | `classifyTabs(names)` reading the same `ax-agent/intake_rules.json` (import JSON with `import rules from "../../../ax-agent/intake_rules.json" with { type: "json" }` or copy at build time via a small script — pick one and keep **one** source of truth) |
| `product/face/lib/intake/parse.js` | `parseWorkbook(buffer)` with `exceljs`: returns `[{name, rows: [[{v, f}]...], hash}]` where `v` = cached value as string or null, `f` = formula text or null; never recompute; `hash` = sha256 of the tab's canonical JSON |
| `product/face/lib/intake/classify.test.mjs`, `product/face/lib/intake/parse.test.mjs` | `node --test` |
| `product/face/lib/data/intake-fixture.js` | `export function intakeFixtureMethods(state)` |
| `product/face/lib/data/intake-postgres.js` | `export function intakePostgresMethods(asUser)` |
| `product/face/components/IntakeScreen.js` | S8 UI (replaces what `IntakeArea` renders, see edits) |
| `product/face/components/IntakeScreen.module.css` | styles with existing tokens; mobile fold under 760px |
| `product/face/components/SourceTabs.js` | read-only original view for the guild area `source` tab |
| `product/face/app/g/[guild]/intake/route.js` | `POST` upload (multipart) → parse + classify → returns a preview id; `POST` with `action=place` (tab→area changes); `POST` with `action=commit` |
| `product/service/test_face_intake.py` | face tests; subclass `product.service.test_next_face.NextFaceTest` (import it; do not edit it) |
| `product/service/test_v07_intake_remote.py` | live tests, skipped unless `GUILDOPS_V07_LIVE=1` |

## Allowed edits to shared files (exactly these)

1. `product/face/lib/data/fixture.js`: add `import { intakeFixtureMethods } from "./intake-fixture.js";` at the end of the import block and `...intakeFixtureMethods(state),` as the **last** property of the `store` object in `createFixtureStore`.
2. `product/face/lib/data/postgres.js`: add `import { intakePostgresMethods } from "./intake-postgres.js";` after the last import and `...intakePostgresMethods(asUser),` as the **last** property returned by `createPostgresStore`. Append `intake_unplaced_tabs`, `intake_not_operator` to the error-code array in `asUser`.
3. `product/face/components/areas.js`: inside `IntakeArea`, replace the function body with `return <IntakeScreen guild={guild} role={role} />;` and add `import { IntakeScreen } from "./IntakeScreen";` at the top. In `GuildArea`, where the `source` tab renders, render `<SourceTabs guild={guild} />` (add its import). Touch nothing else in `areas.js`.
4. `product/face/package.json`: add dependency `"exceljs"` (latest 4.x). Let `npm install` update the lockfile.

If an edit does not apply cleanly because plan 17 changed the same spot, stop and report.

## Rules — `ax-agent/intake_rules.json`

```json
{
  "version": "intake-rules-v1",
  "areas": ["guild", "bank", "memo", "source"],
  "rules": [
    {"area": "guild", "any": ["전투력", "명단", "길드원", "연합원", "장비", "출석", "참여 기록", "보스참여", "보탐 내역", "전리품", "루팅", "내판 순번", "미거래"]},
    {"area": "bank",  "any": ["은행", "입출금", "정산", "분배", "지원", "지급", "창고", "거래", "포인트", "참여율", "참여 횟수"]},
    {"area": "memo",  "any": ["메모", "규칙", "컬렉", "탈것", "어빌리티", "루미아", "작업시트"]}
  ],
  "order": "first matching rule wins, in array order; match is case-insensitive substring on the tab name after trimming",
  "unknown": "unplaced"
}
```

Output per tab: `{tab, area | "unplaced", rule_index | null, status: "proposed", amount_effect: "none"}`. `unplaced` is **never** silently turned into `source`; the operator must choose (`source` is a valid manual choice).

Check (must hold, add a test): every sheet name listed in `wiki/sources/docs/SHEET_MERGE.md` tables gets the same area as that document's 병합 column maps to (자기 현황/명단 → guild, 중앙(은행) → bank, 메모 → memo). If a name conflicts, fix the rule order — not the document.

## SQL — `product/db/v07/011_sheet_tabs.sql`

```sql
create table if not exists guildops_v07.sheet_intakes (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null references guildops_v07.guilds(id),
  workbook_hash bytea not null,
  file_name text not null,
  status text not null check (status in ('preview','committed')),
  created_by uuid not null,
  created_at timestamptz not null default now(),
  committed_at timestamptz,
  unique (guild_id, id)
);
create table if not exists guildops_v07.sheet_tabs (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  intake_id uuid not null,
  tab_index int not null,
  tab_name text not null,
  area text not null check (area in ('guild','bank','memo','source','unplaced')),
  proposed_area text not null,
  cells jsonb not null,          -- [[{"v":..,"f":..}]] exactly as parsed
  tab_hash bytea not null,
  unique (intake_id, tab_index),
  foreign key (guild_id, intake_id) references guildops_v07.sheet_intakes(guild_id, id)
);
create table if not exists guildops_v07.roster_proposals (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  intake_id uuid not null,
  name text not null,
  status text not null check (status in ('proposed','accepted','rejected')),
  decided_by uuid,
  foreign key (guild_id, intake_id) references guildops_v07.sheet_intakes(guild_id, id)
);
```

Functions (`security invoker`, `set search_path = guildops_v07, pg_temp`, `grant execute … to guildops_app`; pgcrypto is in schema `extensions` — call `extensions.digest` fully qualified if you need it):

| function | behavior |
| --- | --- |
| `intake_set_area(p_intake uuid, p_tab_index int, p_area text, p_actor uuid)` | operator of the guild only (`intake_not_operator`); only while `preview` |
| `intake_commit(p_intake uuid, p_actor uuid)` | operator only; if any tab `area = 'unplaced'` → raise `intake_unplaced_tabs`; else status `committed`, `committed_at = now()` |

RLS (`to guildops_app`): members of the guild select committed intakes/tabs; operators also see `preview`; inserts allowed for operators of the guild; **no update policy on `cells`/`tab_hash`** (revoke update on those columns) — tabs are immutable; only `area` may change while preview via the function. A trigger refuses `update` of `cells` or `tab_hash`.

## Face

- `IntakeScreen` (operator, area `intake`):
  1. File input (`accept=".xlsx"`), "올리면 탭을 모두 읽어요. 원본 칸은 바꾸지 않아요."
  2. Tab list: name, proposed area chip, tap/select to change (길드관리 / 은행관리 / 기타메모 / 원본 보기). Unplaced rows highlighted with "자리를 골라 주세요".
  3. Counter "자리 없는 탭 N개". "넣어요" button disabled while N > 0 (and the server refuses anyway).
  4. Roster proposals (names found in tabs classified `guild` whose name contains 명단/길드원/전투력: first column text values, de-duplicated) listed with "추가해요 / 빼요" — accepting creates the character only after explicit click; nothing auto-created.
  5. No-sheet path: "기본 틀로 시작해요" → marks the guild as template-started (fixture flag / `guild_policies` default row), shows the empty three areas.
- `SourceTabs` (guild area, tab `source`): list committed tabs (name, area), click → read-only grid (first 200 rows; formula cells show the formula text with a "수식" badge). Members of that guild only.
- Upload limit 10 MB, `.xlsx` only; reject before parsing otherwise. The file itself is **not** stored; only parsed tabs.
- Mobile: tab list becomes cards; grid scrolls inside its own box (the page itself has no horizontal scroll at 375px).

Store methods (both backends): `createIntake({guildId, actorId, fileName, workbookHash, tabs})`, `setIntakeArea({intakeId, tabIndex, area, actorId})`, `commitIntake({intakeId, actorId})`, `intakePreview(intakeId, userId)`, `listSourceTabs(guildId, userId)`, `sourceTab(guildId, tabId, userId)`, `listRosterProposals(intakeId, userId)`, `decideRosterProposal({id, accept, actorId})`.

## Tests that must FAIL the bad cases

1. commit with any unplaced tab succeeds → fail (JS fixture, face POST, and live SQL);
2. stored `cells` differ from a synthetic xlsx built in the test (values + formula text) → fail;
3. a formula cell stored as its computed value instead of formula text → fail;
4. roster proposal creates a character without the explicit accept → fail;
5. Python `classify_any` and JS `classifyTabs` disagree on the full SHEET_MERGE name list plus 10 unknown synthetic names → fail;
6. a member of guild B reads guild A's tabs (live, as `guildops_app`) → fail;
7. updating `cells` after insert (live) → fail;
8. `.csv`/`.xls`/11 MB upload reaches the parser → fail;
9. existing `ax-agent/test_classify_frame.py` still passes.

## Done when (run in your worktree)

```sh
cd face && npm install && node --test lib/ && cd ..
python3 -m unittest ax-agent.test_classify_any ax-agent.test_classify_frame product.service.test_face_intake product.service.test_next_face
python3 check/check_v07_schema.py
```

pass. Final message: changed files, commands with results, and "LIVE tests need 010 applied by the verifier".
