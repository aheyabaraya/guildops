# Plan 19 — Sheet intake into three areas with zero missing tabs

**Status: open.** Implementer: Grok 4.6. Decisions: D55, D20, D14. Read `ax-agent/classify_frame.py`, `sources/docs/SHEET_MERGE.md`, `sources/docs/SCREEN_DESIGN.md` S8, `face/lib/data/`.

## Goal

An operator uploads any `.xlsx`. The system lists every tab, proposes an area for each (길드관리 / 은행관리 / 기타메모 / 원본 보기), and refuses to finish while any tab has no place. The original cells are stored read-only and never changed. A guild without a sheet starts from the same empty template.

## Build

- Classifier: generalize `ax-agent/classify_frame.py` to any workbook — rules from `SHEET_MERGE.md` clusters + keyword rules (전투력/명단 → 길드관리, 은행/입출금/정산/분배/지원/창고 → 은행관리, 메모/규칙/컬렉/탈것 → 기타메모); unknown → `unplaced` (never silently 원본 보기). Output stays `proposed`, `amount_effect: none`.
- JS port or a Next route that calls the classifier logic in JS (Vercel has no Python): `face/lib/intake/classify.js` with the same rules; a test asserts JS and Python give the same area for a synthetic tab list.
- Parse xlsx in the Next route with a maintained library (`exceljs`), store per tab: name, area, cell grid JSON (values and formula text as text, never recomputed), hash. New table via `schema/v07/010_sheet_tabs.sql`: `sheet_tabs (id bigint, guild_id, workbook_hash, tab_name, area, cells jsonb, created_at)`, immutable (no update policy; corrections are new rows).
- Roster candidates from roster tabs are **proposals**; creating characters needs operator confirm. No identity merge.
- S8 UI: tab list with area chips (tap to change), counter "자리 없는 탭 N개", "넣어요" disabled until 0, fixed text "원본 칸은 바꾸지 않아요", "기본 틀로 시작해요" for no-sheet guilds. Mobile responsive (D63).
- 원본 보기 (guild area → source tab) reads `sheet_tabs` read-only for members of that guild.

## Tests that must FAIL the bad cases

1. any tab without an area makes "넣어요" succeed → fail;
2. stored cells differ from the uploaded synthetic xlsx → fail;
3. a formula cell is stored as its computed value instead of formula text → fail;
4. roster tab auto-creates characters without confirm → fail;
5. JS and Python classifiers disagree on the synthetic list → fail;
6. a member of guild B can read guild A's tabs → fail.

Synthetic xlsx only (build them in tests like `service/test_next_face.py` does). Never read `var/` or real workbooks.

## Never

Same as 15a. Verifier applies `010`.

## Docs

FUNCTIONAL_SPEC, REQUIREMENTS (V9 → R row), SHEET_MERGE (generalized rules), STATUS, NEXT, CHANGELOG, wiki/status.
