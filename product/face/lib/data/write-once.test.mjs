// G2 (QA 2026-11-30 run 4): a second press opened the same auction twice. The fixture store follows SQL 045:
// the same write from the same person within the window returns the live one instead of making a second.
// These call the shipped fixture store; a double open, a double withdrawal or a reward key that writes twice fails.
import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "./fixture.js";

const G = "g-zeus";
const OP = "u-zeus-op";
const MEM = "u-zeus-mem";

function openFor(store, item, extra = {}) {
  return store.openAuction({ guildId: G, eventId: "e-open", item, category: "스킬류", qty: "1", startMinor: "2000", actorId: OP, ...extra });
}

test("a double open of the same item, kind and qty makes one auction", async () => {
  const store = createFixtureStore();
  const before = store.state.auctions.length;
  const [first, second] = await Promise.all([openFor(store, "합성 아이템 R5"), openFor(store, "합성 아이템 R5")]);
  assert.equal(store.state.auctions.length, before + 1, "two presses must not open two auctions");
  assert.equal(second.id, first.id);
  assert.equal(first.duplicate, undefined);
  assert.equal(second.duplicate, true);
});

test("a different qty, kind or item is a new auction", async () => {
  const store = createFixtureStore();
  const before = store.state.auctions.length;
  await openFor(store, "합성 아이템 R6");
  await openFor(store, "합성 아이템 R6", { qty: "2" });
  await openFor(store, "합성 아이템 R6", { category: "장비" });
  await openFor(store, "합성 아이템 R7");
  assert.equal(store.state.auctions.length, before + 4);
});

test("the repeat guard only matches an auction that is still open", async () => {
  const store = createFixtureStore();
  const first = await openFor(store, "합성 아이템 R8");
  store.state.auctions.find((row) => row.id === first.id).status = "closed";
  const again = await openFor(store, "합성 아이템 R8");
  assert.notEqual(again.id, first.id);
});

test("a double withdrawal request makes one request", async () => {
  const store = createFixtureStore();
  const before = store.state.withdrawals.length;
  const ask = () => store.requestWithdrawal({ guildId: G, actorId: MEM, characterId: "c-alpha", amountMinor: "10" });
  const [first, second] = await Promise.all([ask(), ask()]);
  assert.equal(store.state.withdrawals.length, before + 1, "two presses must not make two withdrawal requests");
  assert.equal(second.id, first.id);
  assert.equal(second.duplicate, true);
  // Cancelled, then asked again: a new request (the guard only matches one still open).
  await store.cancelWithdrawal({ guildId: G, actorId: MEM, id: first.id });
  const third = await ask();
  assert.notEqual(third.id, first.id);
  assert.equal(store.state.withdrawals.length, before + 2);
});

test("a reward form key is claimed once; a release lets the same press go again", async () => {
  const store = createFixtureStore();
  const terms = { once: "0f8d3a54-6c1e-4d2b-9a7e-1b2c3d4e5f60" };
  assert.equal(await store.claimRewardRecord({ guildId: G, actorId: OP, terms }), true);
  assert.equal(await store.claimRewardRecord({ guildId: G, actorId: OP, terms }), false, "the same key twice is a repeat");
  assert.equal(await store.claimRewardRecord({ guildId: G, actorId: OP, terms: { once: "1f8d3a54-6c1e-4d2b-9a7e-1b2c3d4e5f60" } }), true);
  await store.releaseRewardRecord({ guildId: G, actorId: OP, terms });
  assert.equal(await store.claimRewardRecord({ guildId: G, actorId: OP, terms }), true);
});
