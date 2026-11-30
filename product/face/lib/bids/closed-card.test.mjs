import assert from "node:assert/strict";
import test from "node:test";

import { ALL_NO_POWER, LEGACY_NO_WINNER, closedSummary } from "./closed-card.js";

const base = { id: "a-1", startMinor: 2000, rule: "none", bids: [], results: [], excluded: [] };

test("a close recorded before 042 (no_bids next to a valid bid) never says 입찰이 없어", () => {
  const summary = closedSummary({
    ...base,
    rule: "combat_power",
    bids: [{ characterId: "dddddddd-0001", name: "synthetic-zeus-alpha", min: 2100, max: 2500, withdrawn: false }],
    results: [{ id: 1, rank: 1, characterId: null, price: null, decidedBy: "no_bids", cancelled: false }],
  });
  const lines = summary.results.map((row) => row.line).join("\n");
  assert.doesNotMatch(lines, /입찰이 없어/);
  assert.match(lines, new RegExp(LEGACY_NO_WINNER.slice(0, 20)));
  assert.equal(summary.results[0].decidedBy, "no_winner_unrecorded");
  assert.equal(summary.bids[0].line, "synthetic-zeus-alpha · 2100–2500");
});

test("no_bids stays when the only bid was withdrawn", () => {
  const summary = closedSummary({
    ...base,
    bids: [{ characterId: "c-a", name: "synthetic-a", min: 2100, max: 2500, withdrawn: true }],
    results: [{ id: 1, rank: 1, characterId: null, price: null, decidedBy: "no_bids", cancelled: false }],
  });
  assert.match(summary.results[0].line, /입찰이 없어 미거래예요/);
  assert.match(summary.bids[0].line, /철회했어요/);
  assert.equal(summary.outcome, "no_bids");
});

test("reasons attach to their bidder once each, names replace ids", () => {
  const summary = closedSummary({
    ...base,
    rule: "combat_power",
    bids: [
      { characterId: "c-a", name: "synthetic-a", min: 2000, max: 9000, withdrawn: false },
      { characterId: "c-b", name: "synthetic-b", min: 2000, max: 2100, withdrawn: false },
    ],
    results: [{ id: 1, rank: 1, characterId: "c-b", price: 2000, decidedBy: "priority_power", cancelled: false }],
    excluded: [
      { characterId: "c-a", reason: "no_power" },
      { characterId: "c-a", reason: "no_power" },
    ],
  });
  assert.deepEqual(summary.bids[0].reasons.map((r) => r.code), ["no_power"]);
  assert.deepEqual(summary.bids[1].reasons, []);
  assert.equal(summary.results[0].line, "synthetic-b · 2000 · 전투력 우선으로 낙찰했어요");
  assert.equal(summary.outcome, "sold");
  assert.deepEqual(summary.notes, []);
});

test("every valid bidder without power → the general-auction note", () => {
  const summary = closedSummary({
    ...base,
    rule: "combat_power",
    bids: [{ characterId: "c-a", name: "synthetic-a", min: 2100, max: 2500, withdrawn: false }],
    results: [{ id: 1, rank: 1, characterId: null, price: null, decidedBy: "no_payable", cancelled: false }],
    excluded: [
      { characterId: "c-a", reason: "no_power" },
      { characterId: "c-a", reason: "balance_short" },
    ],
  });
  assert.deepEqual(summary.notes, [ALL_NO_POWER]);
  assert.equal(summary.outcome, "no_payable");
  assert.match(summary.results[0].line, /^미거래 · — · 입찰은 있었지만 은행 잔액이 낙찰가보다 적어 미거래예요$/);
});
