# Plan 19b — Classify tabs by their role in calculation, then place them (parallel run)

**Status: open.** Implementer: Grok 4.6, implementation only. Structure fixed by the verifier. Decision D67 (min, 2026-11-24): intake must not be a plain tab-name suggestion. It first separates **tabs used for calculation** from **tabs not used for calculation**, and only then places each tab into 길드관리 / 은행관리 / 기타메모 / 원본 보기. Runs in worktree branch `feat/p19b-calc` at the same time as plan 18b.

## Parallel-run contract

- Create only the new files listed; edit only the listed existing files.
- Do not edit docs, `product/service/v07_apply.py`, auction/bids files, `product/db/v07/010_*`–`013_*`.
- Never read `var/`, real workbooks, screenshots, `.env*`, tokens. Synthetic xlsx built in tests only. No remote SQL, no commit/push/deploy.

## Concept

Each tab gets a **calc role** derived from the workbook itself (formulas), then refined by name rules:

| calc role | meaning | how detected | default area |
| --- | --- | --- | --- |
| `input` | raw records the calculation reads: attendance, boss loot, sale prices, combat power, split weights | referenced by another tab's formula **and** mostly literal values (formula cells < 20% of non-empty cells) | 길드관리 (attendance/loot/roster/power) or 은행관리 (weights/sale-price tables) by name rule |
| `result` | the sheet's own computed outputs: 주차 정산, 참여율, 포인트, 은행 현황 합계 | formula cells ≥ 20% of non-empty numeric cells, **or** formulas that reference other tabs | 은행관리 → tab `검산` (never ledger) |
| `ledger` | money movement records: 입출금, 분배금 거래내역, 지원·지급 | name rule (ledger keywords) **and** mostly literal values with an amount-like numeric column | 은행관리 |
| `none` | not used for calculation: 메모, 규칙, 컬렉, 탈것, 장비 현황, 작업시트 | no formulas, not referenced by any formula, and no ledger/input name rule | 기타메모 if memo keyword, else 원본 보기 |

Precedence: graph evidence beats name evidence for `input` vs `none` (a tab named 메모 that other tabs' formulas read is `input`, flagged `name_conflict`). `result` beats `input` when both hold (a tab that is computed and also read downstream is `result` with `feeds` listed). `unplaced` remains only when the workbook has no formulas at all **and** no name rule matches — then the operator must choose (zero-missing rule from plan 19 stays).

Every tab output:

```json
{"tab": "...", "calc_role": "input|result|ledger|none", "area": "guild|bank|memo|source|unplaced",
 "bank_tab": "split|ledger|support|checks|warehouse|null",
 "feeds": ["tab names whose formulas read this tab"], "fed_by": ["tab names this tab's formulas read"],
 "formula_cells": 12, "literal_cells": 340, "evidence": ["referenced_by:주차 정산", "formula_ratio:0.02", "name:참여"],
 "flags": ["name_conflict"], "status": "proposed", "amount_effect": "none"}
```

`amount_effect` stays `none` for every tab: classification never posts money. `result` tabs are 검산 only.

## Formula reference extraction

From `parse.js` cells (`f` = formula text): find sheet references with these patterns, case-sensitive on names:
- `'Sheet Name'!A1`, `'Sheet Name'!A1:B9` (quoted, `''` escapes a quote)
- `SheetName!A1` (unquoted: letters/digits/underscore/Korean, no spaces)
- `INDIRECT(...)` → record `indirect` flag on the tab, do not resolve.
- External workbook refs `[Book.xlsx]Sheet!A1` → flag `external_ref`, ignore for the graph.
Only references to tab names that exist in the workbook create edges.

## Files you create

| File | Content |
| --- | --- |
| `product/face/lib/intake/calc_graph.js` | `buildCalcGraph(tabs)` → `{edges: [{from, to}], perTab: {name: {formula_cells, literal_cells, numeric_cells, refs:[], flags:[]}}}`; `classifyCalcRoles(tabs, rules)` → array of the output objects above |
| `product/face/lib/intake/calc_graph.test.mjs` | vectors below + reference-pattern unit tests |
| `ax-agent/calc_graph.py` | same algorithm in Python for the ax-agent path (reads the same `ax-agent/intake_rules.json`) |
| `ax-agent/test_calc_graph.py` | same vectors |
| `ax-agent/calc_vectors.json` | shared vectors, both test files read it |
| `product/db/v07/014_sheet_tab_calc_role.sql` | `alter table guildops_v07.sheet_tabs add column if not exists calc_role text check (calc_role in ('input','result','ledger','none')), add column if not exists bank_tab text, add column if not exists feeds text[] not null default '{}', add column if not exists fed_by text[] not null default '{}', add column if not exists evidence text[] not null default '{}', add column if not exists flags text[] not null default '{}';` (keep the immutability trigger: these columns are written once at insert) |

## Existing files you edit

- `ax-agent/intake_rules.json`: add `"ledger_any": ["입출금", "거래내역", "분배금", "지원", "지급", "창고"]`, `"input_any": ["참여", "출석", "보스", "전리품", "루팅", "보탐 내역", "미거래", "내판", "전투력", "명단", "가중", "비율"]`, `"result_any": ["정산", "포인트", "참여율", "참여 횟수", "현황판", "총괄"]`, `"memo_any": [the current memo keywords]`. Keep `version` bumped to `intake-rules-v2`. Keep the old `rules` array for backward compatibility; `classify_any` / `classifyTabs` keep working.
- `product/face/app/g/[guild]/intake/route.js`: after parsing, call `classifyCalcRoles` instead of name-only classification; persist the new fields.
- `product/face/lib/data/intake-fixture.js`, `product/face/lib/data/intake-postgres.js`: store/return the new fields.
- `product/face/components/IntakeScreen.js` (+ its CSS module): show three groups — **"계산에 쓰는 시트"** (input + ledger), **"계산 결과 시트 (검산)"** (result), **"계산과 무관한 시트"** (none) — each row: tab name, area chip (editable), small evidence line such as "정산내역이 이 탭을 읽어요" / "수식 38칸" / "이름: 메모", and a `name_conflict` badge "이름은 메모인데 계산에 쓰여요". Counter "자리 없는 탭 N개" and disabled "넣어요" unchanged.
- `product/face/components/SourceTabs.js`: show the calc role badge per tab.
- `product/service/test_face_intake.py`: add tests (below). Do not rename existing helpers (`post_multipart_status`).

## Vectors (synthetic workbook built in tests with exceljs)

Workbook "synthetic-guild.xlsx":
- `보스 참여 기록`: names + O/X literals, no formulas → referenced by `3주차 정산내역` → **input**, area guild.
- `내판가표`: item + price literals → referenced by `3주차 정산내역` → **input**, area bank (name rule 내판/가격 → bank `split`).
- `3주차 정산내역`: formulas like `=SUMIF('보스 참여 기록'!B:B,"O",'내판가표'!C:C)/COUNTA(...)` → **result**, area bank, bank_tab `checks`, fed_by both inputs.
- `입출금 내역`: date/amount literals, no formulas, not referenced → **ledger**, area bank, bank_tab `ledger`.
- `연합 규칙`: text only → **none**, area memo.
- `작업시트2`: random literals, not referenced → **none**, area source.
- `메모장`: referenced by `3주차 정산내역` (e.g. a weight cell) → **input** with flag `name_conflict`.
- `외부참조`: formula `=[Other.xlsx]Sheet1!A1` → flag `external_ref`, no edge.

Also: a workbook with **no formulas at all** and names `시트1`, `시트2` → both `unplaced`.

## Tests that must FAIL the bad cases

1. any vector role/area mismatch (JS and Python);
2. a `result` tab placed in bank `ledger` instead of `checks`;
3. a tab referenced by formulas classified `none`;
4. `amount_effect` other than `none` anywhere;
5. JS and Python disagree on any vector;
6. the face intake preview for the synthetic workbook does not show the three group headings, or "넣어요" is enabled while an unplaced tab exists;
7. existing intake and classify tests still pass.

## Done when (in your worktree)

```sh
cd face && npm install && node --test lib/ && cd ..
python3 -m unittest ax-agent.test_calc_graph ax-agent.test_classify_any ax-agent.test_classify_frame product.service.test_face_intake
python3 check/check_v07_schema.py
```

pass. Final message: changed files, commands with results, "LIVE needs 014 applied by the verifier".
