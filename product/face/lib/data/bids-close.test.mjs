// Auction close through the shipped fixture store (open → bid → close → listAuctions), synthetic only.
// 2026-11-30 run 4: a valid range bid came back as "입찰이 없어 미거래예요". These cases fail on that code.
import assert from "node:assert/strict";
import test from "node:test";

import { createFixtureStore } from "./fixture.js";
import { ACTOR } from "../fixture.js";
import { closedSummary } from "../bids/closed-card.js";
import { DECIDED_BY_KO } from "../bids/rules.js";

const OP = ACTOR.operator;

function credit(store, characterId, amount) {
  store.state.ledger.push({ guildId: "g-zeus", characterId, amount, kind: "credit" });
}

async function openSkill(store, category = "스킬류", start = 2000) {
  const out = await store.openAuction({
    guildId: "g-zeus",
    eventId: "e-open",
    lootId: "",
    item: "합성 아이템 R4",
    category,
    qty: 1,
    startMinor: start,
    actorId: OP,
  });
  return out.id;
}

async function closedCard(store, id, userId = ACTOR.member) {
  await store.closeAuction({ auctionId: id, actorId: OP });
  const listed = await store.listAuctions("g-zeus", userId);
  return listed.auctions.find((row) => row.id === id);
}

function text(card) {
  const summary = closedSummary(card);
  return [...summary.bids.flatMap((b) => [b.line, ...b.reasons.map((r) => r.text)]), ...summary.results.map((r) => r.line), ...summary.notes].join("\n");
}

test("run 4: skill item, no combat power, balance short → 미거래 for balance, never 입찰이 없어", async () => {
  const store = createFixtureStore();
  store.state.powers = {};
  credit(store, "c-alpha", 33);
  const id = await openSkill(store);
  await store.placeBid({ auctionId: id, characterId: "c-alpha", min: 2100, max: 2500, actorId: ACTOR.member });
  const card = await closedCard(store, id);
  assert.equal(card.rule, "combat_power");
  assert.equal(card.results.length, 1);
  assert.equal(card.results[0].characterId, null);
  assert.equal(card.results[0].decidedBy, "no_payable");
  assert.deepEqual(
    card.excluded.map((row) => row.reason),
    ["no_power", "balance_short"],
  );
  const shown = text(card);
  assert.doesNotMatch(shown, /입찰이 없어/);
  assert.match(shown, /synthetic-alpha · 2100–2500/);
  assert.match(shown, /전투력 정보가 없어 우선순위에서 빠졌어요/);
  assert.match(shown, /은행 잔액이 낙찰가보다 적어/);
  assert.match(shown, /일반 경매 규칙으로 정했어요/);
});

test("one valid bid with enough balance wins at max(own min, start)", async () => {
  const store = createFixtureStore();
  credit(store, "c-alpha", 5000);
  const id = await openSkill(store, "장신구");
  await store.placeBid({ auctionId: id, characterId: "c-alpha", min: 2100, max: 2500, actorId: ACTOR.member });
  const card = await closedCard(store, id);
  assert.deepEqual(
    card.results.map((row) => [row.characterId, row.price, row.decidedBy]),
    [["c-alpha", 2100, "single"]],
  );
  assert.match(text(card), new RegExp(`synthetic-alpha · 2100 · ${DECIDED_BY_KO.single}`));
});

test("tie on max → public draw at the tied max, with the draw record", async () => {
  const store = createFixtureStore();
  for (const c of ["c-alpha", "c-bravo", "c-charlie"]) credit(store, c, 9000);
  const id = await openSkill(store, "장신구");
  await store.placeBid({ auctionId: id, characterId: "c-alpha", min: 2500, max: 3000, actorId: ACTOR.member });
  await store.placeBid({ auctionId: id, characterId: "c-bravo", min: 2600, max: 3000, actorId: OP });
  await store.placeBid({ auctionId: id, characterId: "c-charlie", min: 2270, max: 3000, actorId: OP });
  const card = await closedCard(store, id);
  assert.equal(card.results.length, 1);
  assert.equal(card.results[0].decidedBy, "draw");
  assert.equal(card.results[0].price, 3000);
  assert.ok(["c-alpha", "c-bravo", "c-charlie"].includes(card.results[0].characterId));
  assert.ok(card.draw && card.draw.seedReveal);
});

test("priority kind with combat power: highest power wins at the start price", async () => {
  const store = createFixtureStore();
  store.state.powers = { "c-alpha": 100, "c-bravo": 200 };
  const id = await openSkill(store);
  await store.placeBid({ auctionId: id, characterId: "c-alpha", min: 2000, max: 9000, actorId: ACTOR.member });
  await store.placeBid({ auctionId: id, characterId: "c-bravo", min: 2000, max: 2100, actorId: OP });
  await store.placeBid({ auctionId: id, characterId: "c-charlie", min: 2000, max: 9500, actorId: OP });
  store.state.powers = { "c-alpha": 100, "c-bravo": 200 }; // charlie has none
  const card = await closedCard(store, id);
  assert.deepEqual(
    card.results.map((row) => [row.characterId, row.price, row.decidedBy]),
    [["c-bravo", 2000, "priority_power"]],
  );
  assert.deepEqual(card.excluded, [{ characterId: "c-charlie", name: "synthetic-charlie", reason: "no_power" }]);
  const shown = text(card);
  assert.match(shown, /synthetic-charlie · 2000–9500\n전투력 정보가 없어 우선순위에서 빠졌어요/);
  assert.doesNotMatch(shown, /일반 경매 규칙으로 정했어요/);
});

test("priority kind without any combat power falls to the general auction and says so", async () => {
  const store = createFixtureStore();
  store.state.powers = {};
  credit(store, "c-alpha", 9000);
  const id = await openSkill(store);
  await store.placeBid({ auctionId: id, characterId: "c-alpha", min: 2100, max: 2500, actorId: ACTOR.member });
  const card = await closedCard(store, id);
  assert.deepEqual(
    card.results.map((row) => [row.characterId, row.price, row.decidedBy]),
    [["c-alpha", 2100, "single"]],
  );
  assert.match(text(card), /입찰자 모두 전투력 정보가 없어/);
});

test("no bids → 미거래 with 입찰이 없어", async () => {
  const store = createFixtureStore();
  const id = await openSkill(store, "장신구");
  const card = await closedCard(store, id);
  assert.deepEqual(
    card.results.map((row) => [row.characterId, row.price, row.decidedBy]),
    [[null, null, "no_bids"]],
  );
  assert.match(text(card), /미거래 · — · 입찰이 없어 미거래예요/);
});

test("closed auction: extend and bid are refused, close again changes nothing", async () => {
  const store = createFixtureStore();
  const id = await openSkill(store, "장신구");
  await store.closeAuction({ auctionId: id, actorId: OP });
  await assert.rejects(store.extendAuction({ auctionId: id, actorId: OP, hours: 24 }), { code: "auction_closed" });
  await assert.rejects(
    store.placeBid({ auctionId: id, characterId: "c-alpha", min: 2100, max: 2500, actorId: ACTOR.member }),
    { code: "auction_closed" },
  );
  const again = await store.closeAuction({ auctionId: id, actorId: OP });
  assert.equal(again.count, 1);
  const listed = await store.listAuctions("g-zeus", OP);
  assert.equal(listed.auctions.find((row) => row.id === id).results.length, 1);
});
