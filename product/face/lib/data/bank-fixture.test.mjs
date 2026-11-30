import assert from "node:assert/strict";
import { test } from "node:test";

import { personalBalance } from "./bank-fixture.js";
import { createFixtureStore } from "./fixture.js";

const MEM = "u-zeus-mem";
const OP = "u-zeus-op";
const AP = "u-zeus-ap";
const G = "g-zeus";

function balance(store) {
  return personalBalance(store.state, G, "c-alpha");
}

test("a member can only request from their own character and within balance", async () => {
  const store = createFixtureStore();
  const start = balance(store);
  assert.ok(start > 0);
  await assert.rejects(
    store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-bravo", amountMinor: 1 }),
    /not_own_character/,
  );
  await assert.rejects(
    store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", amountMinor: start + 1 }),
    /insufficient_balance/,
  );
  await assert.rejects(
    store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", amountMinor: "1.5" }),
    /amount_invalid/,
  );
  await assert.rejects(
    store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", receiveCharacterId: "c-bravo", amountMinor: 1 }),
    /receive_not_linked/,
  );
});

test("open requests reserve the balance", async () => {
  const store = createFixtureStore();
  const start = balance(store);
  await store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", amountMinor: start });
  await assert.rejects(
    store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", amountMinor: 1 }),
    /insufficient_balance/,
  );
});

test("processing writes exactly one negative withdrawal ledger row; only the operator processes", async () => {
  const store = createFixtureStore();
  const start = balance(store);
  const ledger = store.state.ledger.length;
  const { id } = await store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", amountMinor: 70 });
  await assert.rejects(store.processWithdrawal({ guildId: G, actorId: AP, id }), /not_operator/);
  await store.processWithdrawal({ guildId: G, actorId: OP, id });
  assert.equal(store.state.ledger.length, ledger + 1);
  const row = store.state.ledger.at(-1);
  assert.equal(row.kind, "withdrawal");
  assert.equal(row.amount, -70);
  assert.equal(balance(store), start - 70);
  await assert.rejects(store.processWithdrawal({ guildId: G, actorId: OP, id }), /withdrawal_not_open/);
  assert.equal(store.state.ledger.length, ledger + 1);
});

test("confirmation is by an approver who did not process it", async () => {
  const store = createFixtureStore();
  const { id } = await store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", amountMinor: 5 });
  await store.processWithdrawal({ guildId: G, actorId: OP, id });
  await assert.rejects(store.confirmWithdrawal({ guildId: G, actorId: OP, id }), /not_approver/);
  // Same person in both roles is refused even if memberships change.
  store.state.withdrawals.find((row) => row.id === id).processedBy = AP;
  await assert.rejects(store.confirmWithdrawal({ guildId: G, actorId: AP, id }), /approver_must_differ/);
});

test("rejection needs a reason and leaves the ledger untouched", async () => {
  const store = createFixtureStore();
  const ledger = store.state.ledger.length;
  const { id } = await store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", amountMinor: 5 });
  await assert.rejects(store.rejectWithdrawal({ guildId: G, actorId: OP, id, reason: " " }), /reason_required/);
  await store.rejectWithdrawal({ guildId: G, actorId: OP, id, reason: "합성" });
  assert.equal(store.state.ledger.length, ledger);
});

test("opening balances: proposer cannot approve, one batch per guild", async () => {
  const store = createFixtureStore();
  await assert.rejects(
    store.proposeOpeningBalances({ guildId: G, actorId: OP, source: "manual", lines: [{ characterId: "c-alpha", amount: 1 }] }),
    /opening_already_posted/,
  );
  const batch = store.state.openingBatches.find((row) => row.guildId === G);
  batch.createdBy = AP;
  await assert.rejects(store.decideOpeningBalances({ guildId: G, actorId: AP, batchId: batch.id, approve: true }), /approver_must_differ/);
});

test("member split results and ledger rows each carry a date, never blank", async () => {
  const store = createFixtureStore();
  const mine = await store.exportRows(G, MEM, "splits", "all");
  const posted = mine.filter((row) => row.status === "반영됨");
  assert.ok(posted.length >= 1, "the seeded posted run is visible to its member");
  for (const row of posted) assert.match(row.date, /^\d{4}-\d{2}-\d{2}$/, "a posted split without a date");
  // the seeded runs have no event: their day is the day of their ledger rows
  assert.deepEqual(posted.map((row) => row.date).sort(), ["2026-11-20", "2026-11-23"]);

  const ledger = await store.exportRows(G, MEM, "ledger", "all");
  assert.ok(ledger.length >= 1);
  for (const row of ledger) assert.match(row.date, /^\d{4}-\d{2}-\d{2}$/);

  // a new run takes the day of its event
  await store.recordAttendance({
    guildId: G,
    actorId: OP,
    boss: "synthetic-date-boss",
    contentKind: "boss",
    participants: ["c-alpha", "c-bravo"],
    saleMinor: 100,
    splitMethod: "equal_split",
  });
  const staff = await store.exportRows(G, OP, "splits", "all");
  const fresh = staff.filter((row) => row.boss === "synthetic-date-boss");
  assert.ok(fresh.length >= 2);
  const today = new Date().toISOString().slice(0, 10);
  for (const row of fresh) assert.equal(row.date, today);
});
