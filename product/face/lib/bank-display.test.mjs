import assert from "node:assert/strict";
import { test } from "node:test";

import {
  amountDisplay,
  evidenceDisplay,
  fieldOrMissing,
  hasBankTotals,
  postedAmountMinor,
  publicBankRows,
} from "./bank-display.js";

const ROWS = [
  {
    id: "split-0",
    date: "2026-11-23",
    label: "일 침공",
    state: "posted",
    amount_minor: 33,
    method: null,
    note: null,
    secret: "do-not-copy",
    pending_share: 100,
  },
  {
    id: "split-1",
    date: "2026-11-20",
    label: "목 침공",
    state: "calculated",
    amount_minor: 100,
    method: null,
    note: null,
  },
  {
    id: "split-2",
    date: "2026-11-17",
    label: "월 침공",
    state: "pending",
    amount_minor: 100,
    method: "equal_split",
    note: "synthetic-sheet-note",
  },
];

test("public bank rows keep provided fields and drop pending amounts", () => {
  const rows = publicBankRows(ROWS);
  assert.equal(rows.length, 3);
  assert.equal(rows[0].label, "일 침공");
  assert.equal(rows[0].amount_minor, 33);
  assert.equal(rows[0].state, "posted");
  assert.equal(rows[1].amount_minor, null);
  assert.equal(rows[1].state, "calculated");
  assert.equal(rows[2].amount_minor, null);
  assert.equal(rows[2].state, "pending");
  assert.equal("secret" in rows[0], false);
  assert.equal("pending_share" in rows[0], false);
  assert.equal(ROWS[1].amount_minor, 100);
  assert.equal(amountDisplay(rows[0]), "33");
  assert.equal(amountDisplay(rows[1]), "—");
  assert.equal(amountDisplay(rows[2]), "—");
  assert.equal(postedAmountMinor(ROWS[1]), null);
  assert.equal(postedAmountMinor(ROWS[2]), null);
});

test("checks rows never carry amounts even when posted", () => {
  const rows = publicBankRows(ROWS, { includeAmounts: false });
  assert.equal(rows[0].amount_minor, null);
  assert.equal(rows[1].amount_minor, null);
  assert.equal(rows[2].amount_minor, null);
  assert.equal(amountDisplay(rows[0]), "—");
  assert.equal(rows[2].note, "synthetic-sheet-note");
  assert.equal(evidenceDisplay(rows[2]), "synthetic-sheet-note");
  assert.equal(evidenceDisplay(rows[0]), "누락");
  assert.equal(fieldOrMissing(rows[0].method), "누락");
  assert.equal(fieldOrMissing(""), "누락");
  assert.equal(fieldOrMissing("2026-11-23"), "2026-11-23");
});

test("bank totals helper does not sum supplied values", () => {
  const totals = {
    guild_bank_minor: 120,
    remainder_minor: 0,
    posted_in_range_minor: 33,
    pending_runs: 1,
  };
  assert.equal(hasBankTotals(totals), true);
  assert.equal(hasBankTotals(null), false);
  assert.equal(hasBankTotals(undefined), false);
  assert.equal(totals.guild_bank_minor, 120);
  assert.equal(totals.remainder_minor, 0);
  assert.equal(totals.posted_in_range_minor, 33);
  assert.notEqual(totals.guild_bank_minor + totals.posted_in_range_minor, totals.posted_in_range_minor);
  assert.equal(publicBankRows(null).length, 0);
  assert.equal(publicBankRows(undefined).length, 0);
});
