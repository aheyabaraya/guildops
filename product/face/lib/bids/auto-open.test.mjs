import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "../data/fixture.js";
import {
  auctionArgsFromLoot,
  autoOpenGradedLoot,
  listedLoot,
  ruleBadgeLabel,
  shouldAutoOpenLoot,
  startMinorFromSale,
} from "./auto-open.js";

test("auctionArgsFromLoot maps sale to start and empty sale to 0", () => {
  assert.equal(startMinorFromSale(""), 0);
  assert.equal(startMinorFromSale(null), 0);
  assert.equal(startMinorFromSale("0"), 0);
  assert.equal(startMinorFromSale("41"), 41);
  const args = auctionArgsFromLoot({
    eventId: "e-new",
    item: {
      id: 9,
      itemName: "synthetic-auto-blade",
      category: "무기",
      quantity: 2,
      saleMinor: "41",
    },
  });
  assert.deepEqual(args, {
    eventId: "e-new",
    lootId: 9,
    item: "synthetic-auto-blade",
    category: "무기",
    qty: 2,
    startMinor: 41,
  });
});

test("shouldAutoOpenLoot only allows recorded graded items", () => {
  assert.equal(shouldAutoOpenLoot({ grade: "영웅", status: "recorded" }), true);
  assert.equal(shouldAutoOpenLoot({ grade: "영웅" }), true);
  assert.equal(shouldAutoOpenLoot({ grade: "", status: "recorded" }), false);
  assert.equal(shouldAutoOpenLoot({ grade: "영웅", status: "unresolved" }), false);
  assert.equal(shouldAutoOpenLoot({ status: "unresolved" }), false);
  assert.equal(shouldAutoOpenLoot(null), false);
});

test("listedLoot hides rows that already have an auction", () => {
  const loot = [
    { id: 1, itemName: "synthetic-open" },
    { id: 2, itemName: "synthetic-pending" },
  ];
  const listed = listedLoot(loot, [{ lootId: 1 }, { lootId: null }]);
  assert.equal(listed.length, 1);
  assert.equal(listed[0].id, 2);
});

test("ruleBadgeLabel is empty for the default rule", () => {
  assert.equal(ruleBadgeLabel("none"), "");
  assert.equal(ruleBadgeLabel("combat_power"), "전투력 우선");
  assert.equal(ruleBadgeLabel("class"), "클래스 우선");
});

test("autoOpenGradedLoot opens graded items once and skips unresolved", async () => {
  const store = createFixtureStore();
  const before = (await store.listAuctions("g-zeus", "u-zeus-op")).auctions.length;
  const result = await autoOpenGradedLoot({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    eventId: "e-open",
    items: [
      { id: 21, itemName: "synthetic-auto-blade", grade: "영웅", status: "recorded", saleMinor: "41", category: "무기" },
      { id: 22, itemName: "synthetic-ungraded-ore", grade: null, status: "unresolved", saleMinor: "9" },
    ],
  });
  assert.equal(result.failed, 0);
  assert.equal(result.opened, 1);
  const packed = await store.listAuctions("g-zeus", "u-zeus-op");
  const opened = packed.auctions.filter((row) => row.item === "synthetic-auto-blade");
  assert.equal(packed.auctions.length, before + 1);
  assert.equal(opened.length, 1);
  assert.equal(opened[0].startMinor, 41);
  const delta = Date.parse(opened[0].closesAt) - Date.now();
  assert.ok(delta > 23 * 3600e3);
  assert.ok(delta < 25 * 3600e3);
  const again = await autoOpenGradedLoot({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    eventId: "e-open",
    items: [{ id: 21, itemName: "synthetic-auto-blade", grade: "영웅", status: "recorded", saleMinor: "41" }],
  });
  assert.equal(again.opened, 0);
  const after = await store.listAuctions("g-zeus", "u-zeus-op");
  assert.equal(after.auctions.filter((row) => row.item === "synthetic-auto-blade").length, 1);
});

test("autoOpenGradedLoot keeps going when one open fails", async () => {
  const calls = [];
  const store = {
    async listAuctions() {
      return { auctions: [], loot: [] };
    },
    async openAuction(args) {
      calls.push(args.item);
      if (args.item === "synthetic-fail-open") throw new Error("open_failed");
      return { ok: true, id: `a-${args.lootId}` };
    },
  };
  const result = await autoOpenGradedLoot({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    eventId: "e-open",
    items: [
      { id: 31, itemName: "synthetic-fail-open", grade: "영웅", status: "recorded", saleMinor: "7" },
      { id: 32, itemName: "synthetic-ok-blade", grade: "희귀", status: "recorded", saleMinor: "8" },
    ],
  });
  assert.equal(result.failed, 1);
  assert.equal(result.opened, 1);
  assert.deepEqual(calls, ["synthetic-fail-open", "synthetic-ok-blade"]);
});

test("a loot row's sale price, category and quantity become the auction's start, kind and count (B6-2)", async () => {
  const { auctionArgsFromLoot } = await import("./auto-open.js");
  const args = auctionArgsFromLoot({ eventId: "evt", item: { id: 7, itemName: "synthetic-ring", category: "장신구", quantity: 2, saleMinor: "120" } });
  assert.equal(args.startMinor, 120);
  assert.equal(args.category, "장신구");
  assert.equal(args.qty, 2);
  const blank = auctionArgsFromLoot({ eventId: "evt", item: { id: 8, itemName: "synthetic-ring", saleMinor: "" } });
  assert.equal(blank.startMinor, 0, "a blank sale price opens at 0, the existing rule");
});
