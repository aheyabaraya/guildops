# Plan 19c — Make calc-role classification right on the real workbook structures

**Status: implemented.** Implementer: Grok 4.6, implementation only. Follow-up to 19b. Decision D67.

## Finding (verifier, 2026-11-24)

Running `classifyCalcRoles` on the three real workbooks (73 tabs) misclassified many tabs, for example:
- `게릴라쟁 참여 기록`, `인터보스 보탐 참여 기록` (read by other tabs' formulas) → `none/source` instead of `input/guild`;
- `분배금 거래내역`, `입출금 내역` (running-balance formulas) → `result/checks` instead of `ledger/bank`;
- `보스탈것 현황`, `보스특수컬렉 현황`, `보스어빌리티 현황` → `input/guild` (matched "보스") instead of `none/memo`;
- `희귀스킬북 지원 완료`, `영웅악세 지원현황`, `길드 신화전설 지급현황`, `은행 상황판의 사본` → `none/source` instead of `ledger/bank`;
- `클래스별 전투력`, `연합원 총괄 현황판` → `result/checks` instead of `input/guild`.

Formula evidence alone is not enough. Name category must decide the **area** for known categories; the formula graph decides **hidden inputs** and **unknown names**.

## Data (committed, value-free)

- `ax-agent/calc_real_structure.json` — per real tab: `name`, `formula_cells`, `literal_cells`, `numeric_cells`, `flags`; per workbook: `edges` (tab→tab formula references) exactly as `buildCalcGraph` produced them. **No cell values, no member names.**
- `ax-agent/calc_real_expected.json` — expected `calc_role`, `area`, `bank_tab`, `flags` for all 73 tabs. Areas follow `wiki/sources/docs/SHEET_MERGE.md`. This file is the answer key; do not edit it.

## Required precedence (implement exactly, JS and Python)

Evaluate in this order on the trimmed tab name; first match wins for **area/bank_tab**:

1. **memo** keywords `규칙, 메모, 컬렉, 탈것, 어빌리티, 루미아, 작업시트` → area `memo`, role `none`. If the graph shows another tab's formula reads this tab → role `input`, flag `name_conflict` (area stays `memo`).
2. **support** `지원, 지급` → `ledger`, `bank`, bank_tab `support`.
3. **warehouse** `창고` → `ledger`, `bank`, `warehouse`.
4. **ledger** `입출금, 거래내역, 분배금, 은행` → `ledger`, `bank`, `ledger` — even when the tab has many formulas (running balances are not results).
5. **input exception** `정산예정` → `input`, `guild`.
6. **checks** `정산, 포인트, 참여율, 참여 횟수, 총합계` → `result`, `bank`, `checks`.
7. **input** `참여, 출석, 보탐, 전리품, 루팅, 미거래, 내판, 보스` → `input`, `guild`.
8. **roster/power** `전투력, 명단, 길드원, 연합원, 장비` → `input`, `guild`.
9. **unknown name** → graph decides: read by another tab → `input`, `guild`; has formulas (≥ 20% of non-empty numeric cells, or references other tabs) → `result`, `bank`, `checks`; otherwise `none`, `source`. If the whole workbook has no formulas and no rule matched → `unplaced`.

Keep these keyword lists in `ax-agent/intake_rules.json` (bump to `intake-rules-v3`) as ordered groups; both classifiers read them. `feeds`, `fed_by`, `evidence`, `formula_cells` stay as in 19b. `amount_effect` stays `none`.

The synthetic vectors in `ax-agent/calc_vectors.json` must still pass; if one conflicts with the precedence above, update that vector to the precedence and say which in the final message (the 19b `메모장` vector becomes role `input`, area `memo`, flag `name_conflict`).

## Files you may touch

`product/face/lib/intake/calc_graph.js`, `product/face/lib/intake/calc_graph.test.mjs`, `ax-agent/calc_graph.py`, `ax-agent/test_calc_graph.py`, `ax-agent/intake_rules.json`, `ax-agent/calc_vectors.json` (only per the rule above), `product/face/components/IntakeScreen.js` (only if labels need the new bank_tab values), this file's Status line. Nothing else. No docs.

## Tests that must FAIL the bad cases

1. `test_calc_graph.py` and `calc_graph.test.mjs` each load `calc_real_structure.json`, rebuild tabs from the structure (cells are not needed: feed the counts/edges into the classifier through a small adapter that accepts structure input), and assert every one of the 73 tabs equals `calc_real_expected.json` (role, area, bank_tab, flags);
2. JS and Python agree on all 73 and on all synthetic vectors;
3. existing intake tests still pass.

Add a structure-input path to the classifier: `classifyCalcRolesFromStructure({tabs, edges}, rules)` (JS) / `classify_from_structure(structure, rules)` (Python), sharing the decision code with the cell path.

## Never

Read `var/` or any `.xlsx` on disk (the structure file is all you need). Print or store cell values. Commit/push/deploy.

## Done when

```sh
cd face && node --test lib/ && cd ..
python3 -m unittest ax-agent.test_calc_graph ax-agent.test_classify_any ax-agent.test_classify_frame product.service.test_face_intake
```

pass, and the final message reports "73/73 real tabs match".
