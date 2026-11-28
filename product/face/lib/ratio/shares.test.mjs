import assert from "node:assert/strict";
import { test } from "node:test";

import { amountsByRatio, memberView, parsePct, pctSum, sumCheck } from "./shares.js";

const ROWS = [
  { key: "w1", label: "합성 전투력 비율", pct: 50, adjustable: true, source: { kind: "input_cell", tab_index: 1, cell: "B2" } },
  { key: "w2", label: "합성 참여 비율", pct: 50, adjustable: true, source: { kind: "input_cell", tab_index: 1, cell: "B3" } },
  { key: "c1", label: "", pct: null, adjustable: false, source: { kind: "formula_literal", tab_index: 1, cell: "G7" } },
];

test("percent input accepts whole numbers 0..100 only", () => {
  assert.deepEqual(parsePct("60"), { ok: true, pct: 60 });
  assert.equal(parsePct("150").ok, false);
  assert.equal(parsePct("50.5").ok, false);
  assert.equal(parsePct("-1").ok, false);
  assert.equal(parsePct("").ok, false);
});

test("a sum of 99 is refused with pct_not_100 (bad case); a fixed formula row has no pct and is not counted", () => {
  assert.equal(pctSum(ROWS), 100);
  const short = [{ key: "w1", pct: 49 }, { key: "w2", pct: 50 }];
  assert.deepEqual(sumCheck(short), { ok: false, total: 99, reason: "pct_not_100" });
  assert.equal(sumCheck(ROWS).ok, true);
});

test("money per ratio row is the budget times pct, and the remainder stays with the guild", () => {
  const { rows, residue } = amountsByRatio("1000", [{ key: "a", label: "a", pct: 33 }, { key: "b", label: "b", pct: 67 }]);
  assert.equal(rows[0].amount, "330");
  assert.equal(rows[1].amount, "670");
  assert.equal(residue, "0");
  const odd = amountsByRatio("10", [{ key: "a", label: "a", pct: 33 }, { key: "b", label: "b", pct: 67 }]);
  assert.equal(odd.rows[0].amount, "3");
  assert.equal(odd.rows[1].amount, "6");
  assert.equal(odd.residue, "1", "the rounding unit goes to the guild residue");
  const withLiteral = amountsByRatio("100", ROWS);
  assert.equal(withLiteral.rows[2].amount, "0", "a formula literal is not a share");
});

test("a member sees the approved version without source cells, never a draft or history", () => {
  const seen = memberView({
    approved: { version: 2, method: "sheet_formula", origin: "sheet", approved_at: "2026-11-28", ratios: ROWS },
    draft: { version: 3 },
    history: [{ version: 3 }],
  });
  assert.equal(seen.version, 2);
  assert.equal("draft" in seen, false);
  assert.equal("history" in seen, false);
  assert.equal(seen.ratios.every((row) => !("source" in row)), true, "no source cell reaches a member");
  assert.equal(memberView({ approved: null, draft: {} }), null);
});
