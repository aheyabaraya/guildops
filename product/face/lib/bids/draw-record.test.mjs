import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";

import { auctionLiveRead } from "../data/auction-live.js";
import { packRow } from "../data/bids-postgres.js";
import { createFixtureStore } from "../data/fixture.js";
import { ACTOR } from "../fixture.js";
import { DRAW_RECIPE, drawVerification } from "./draw-record.js";
import { drawIndex } from "./rules.js";

function hexOf(buf) {
  return Buffer.from(buf).toString("hex");
}

async function listFor(store, userId) {
  return (await store.listAuctions("g-zeus", userId)).auctions;
}

test("an open auction never carries its seed or hash into the screen data, live payload or draw record", async () => {
  const store = createFixtureStore();
  const open = store.state.auctions.find((row) => row.id === "a-open");
  const seedHex = hexOf(open.seed);
  const hashHex = hexOf(open.seedHash);
  for (const userId of [ACTOR.member, ACTOR.operator, ACTOR.approver]) {
    const rows = await listFor(store, userId);
    const packed = rows.find((row) => row.id === "a-open");
    assert.equal(packed.seed, null);
    assert.equal(packed.seedHash, "");
    assert.equal(drawVerification(packed), null);
    const dump = JSON.stringify(rows.filter((row) => row.status === "open"));
    assert.equal(dump.includes(seedHex), false, "seed leaked");
    assert.equal(dump.includes(hashHex), false, "hash leaked before close");
  }
  const live = await auctionLiveRead({ store, guild: "g-zeus", auctionId: "a-open", roleHint: "member" });
  assert.equal(live.seed_hash, null);
  assert.equal(JSON.stringify(live).includes(seedHex), false);
  assert.equal(JSON.stringify(live).includes(hashHex), false);
});

test("the Postgres read keeps seed and hash back until closed_at is set", () => {
  const seed = Buffer.alloc(32, 7);
  const hash = createHash("sha256").update(seed).digest();
  const base = { id: "00000000-0000-0000-0000-000000000001", item_name: "synthetic", start_minor: 100, status: "open", seed_hash: hash, seed };
  const open = packRow({ ...base, closed_at: null }, [], [], null, 0);
  assert.equal(open.seed, null);
  assert.equal(open.seedHash, "");
  const closed = packRow({ ...base, status: "closed", closed_at: "2026-11-30T00:00:00Z" }, [], [], null, 0);
  assert.equal(closed.seed, seed.toString("hex"));
  assert.equal(closed.seedHash, hash.toString("hex"));
});

test("a tied close publishes the seed and a recomputation that reproduces the recorded winner", async () => {
  const store = createFixtureStore();
  const item = await store.openAuction({
    guildId: "g-zeus",
    eventId: "e-open",
    item: "synthetic-draw-item",
    category: "장신구",
    qty: 1,
    startMinor: 100,
    actorId: ACTOR.operator,
  });
  const auctionId = item.id;
  await store.placeBid({ auctionId, characterId: "c-alpha", min: 100, max: 200, actorId: ACTOR.member });
  await store.placeBid({ auctionId, characterId: "c-bravo", min: 100, max: 200, actorId: ACTOR.operator });
  const sealed = await store.auctionDetail(auctionId, ACTOR.member);
  assert.equal(drawVerification(sealed), null, "sealed auction shows no draw record");
  await store.closeAuction({ auctionId, actorId: ACTOR.operator });

  for (const userId of [ACTOR.member, ACTOR.approver, ACTOR.operator]) {
    const packed = await store.auctionDetail(auctionId, userId);
    const record = drawVerification(packed);
    assert.equal(record.drawn, true);
    assert.equal(record.hashOk, true);
    assert.equal(record.seed.length, 64);
    assert.equal(record.auctionId, auctionId);
    assert.deepEqual(record.candidates, ["c-alpha", "c-bravo"]);
    assert.equal(record.index, drawIndex(record.seed, auctionId, 2));
    const winner = packed.results.find((row) => row.rank === 1 && row.decidedBy === "draw");
    assert.equal(record.picked[0], winner.characterId);
    assert.equal(record.candidates[record.index], winner.characterId);
    assert.equal(record.recipe, DRAW_RECIPE);
  }
  const live = await auctionLiveRead({ store, guild: "g-zeus", auctionId, roleHint: "member" });
  assert.equal(live.seed_hash, hexOf(store.state.auctions.find((row) => row.id === auctionId).seedHash));
});

test("a draw record whose seed does not match its hash, or does not reproduce the winner, is not vouched for", async () => {
  const store = createFixtureStore();
  const closed = await store.auctionDetail("a-closed", ACTOR.member);
  const plain = drawVerification(closed);
  assert.equal(plain.drawn, false, "a proxy-priced sale has no draw");
  assert.equal(plain.hashOk, true);
  assert.equal(plain.candidates, null);

  const tampered = { ...closed, seed: "ff".repeat(32) };
  assert.equal(drawVerification(tampered).hashOk, false);

  const drawn = {
    ...closed,
    results: [{ id: 1, characterId: "c-alpha", rank: 1, decidedBy: "draw", cancelled: false }],
    bids: [
      { characterId: "c-alpha", min: 1, max: 5, withdrawn: false },
      { characterId: "c-bravo", min: 1, max: 5, withdrawn: false },
    ],
  };
  const real = drawVerification(drawn);
  const index = drawIndex(real.seed, drawn.id, 2);
  const loser = ["c-alpha", "c-bravo"][1 - index];
  const wrong = drawVerification({ ...drawn, results: [{ ...drawn.results[0], characterId: loser }] });
  assert.equal(wrong.drawn, true);
  assert.equal(wrong.candidates, null, "a wrong winner must not get a recomputation");
});
