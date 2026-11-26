import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "../data/fixture.js";
import { confirmRead, rowsFromForm } from "./confirm.js";

test("rowsFromForm keeps row_kind and sale_minor", () => {
  const rows = rowsFromForm({
    row_text: ["synthetic-alpha", "synthetic-ring"],
    row_name: ["synthetic-alpha", ""],
    row_kind: ["participation", "loot"],
    row_sale: ["", "40"],
    row_grade: ["", "영웅"],
  });
  assert.equal(rows.length, 2);
  assert.equal(rows[0].row_kind, "participation");
  assert.equal(rows[1].row_kind, "loot");
  assert.equal(rows[1].sale_minor, "40");
  assert.equal(rows[1].item_grade, "영웅");
});

test("raid confirm makes one draft from participation and loot rows", async () => {
  const store = createFixtureStore();
  const beforeRuns = store.dump().runs.length;
  const beforePeople = store.dump().characters.length;
  const result = await confirmRead({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    kind: "raid",
    splitMethod: "equal_split",
    rows: [
      { row_kind: "participation", text: "synthetic-alpha", name_guess: "synthetic-alpha" },
      { row_kind: "participation", text: "synthetic-bravo", name_guess: "synthetic-bravo" },
      { row_kind: "loot", text: "synthetic-ring", item_grade: "영웅", sale_minor: "40" },
      { row_kind: "loot", text: "synthetic-gem", item_grade: "희귀", sale_minor: "60" },
    ],
  });
  const dump = store.dump();
  assert.equal(result.ok, true);
  assert.equal(dump.runs.length, beforeRuns + 1);
  const run = dump.runs.at(-1);
  const credits = run.lines.filter((line) => line.kind === "credit");
  assert.equal(credits.length, 2);
  assert.equal(
    credits.reduce((sum, line) => sum + Number(line.amount), 0),
    100,
  );
  assert.equal(dump.characters.length, beforePeople);
});

test("raid confirm skips unknown names and does not invent people", async () => {
  const store = createFixtureStore();
  const beforePeople = store.dump().characters.length;
  await confirmRead({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    kind: "raid",
    saleMinor: "90",
    splitMethod: "equal_split",
    rows: [
      { row_kind: "participation", text: "synthetic-alpha", name_guess: "synthetic-alpha" },
      { row_kind: "participation", text: "synthetic-unknown-nick", name_guess: "synthetic-unknown-nick" },
    ],
  });
  const dump = store.dump();
  assert.equal(dump.characters.length, beforePeople);
  assert.equal(
    dump.characters.some((row) => row.name === "synthetic-unknown-nick"),
    false,
  );
  const run = dump.runs.at(-1);
  const credits = run.lines.filter((line) => line.kind === "credit");
  assert.equal(credits.length, 1);
  assert.equal(credits[0].amount, 90);
});

test("legacy participation loot and combat_power confirm still write separately", async () => {
  const store = createFixtureStore();
  const beforeRuns = store.dump().runs.length;
  await confirmRead({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    kind: "participation",
    saleMinor: "20",
    rows: [{ text: "synthetic-alpha", name_guess: "synthetic-alpha" }],
  });
  await confirmRead({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    kind: "loot",
    rows: [{ text: "synthetic-ring", item_grade: "영웅", sale_minor: "30", name_guess: "synthetic-bravo" }],
  });
  await confirmRead({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    kind: "combat_power",
    rows: [{ text: "synthetic-alpha 111", name_guess: "synthetic-alpha", combat_power: 111 }],
  });
  const dump = store.dump();
  assert.equal(dump.runs.length, beforeRuns + 1);
  assert.equal(dump.lootRecords.some((row) => row.itemName === "synthetic-ring"), true);
  assert.equal(dump.powerSnapshots.some((row) => row.value === 111), true);
});

test("raid confirm auto-opens one auction per graded item", async () => {
  const store = createFixtureStore();
  const result = await confirmRead({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    kind: "raid",
    splitMethod: "equal_split",
    rows: [
      { row_kind: "participation", text: "synthetic-alpha", name_guess: "synthetic-alpha" },
      { row_kind: "loot", text: "synthetic-auto-blade", item_grade: "영웅", item_category: "무기", sale_minor: "41" },
      { row_kind: "loot", text: "synthetic-auto-gem", item_grade: "희귀", item_category: "장신구", sale_minor: "42" },
      { row_kind: "loot", text: "synthetic-ungraded-ore", sale_minor: "9" },
    ],
  });
  assert.equal(result.ok, true);
  assert.equal(result.auctionFailed, 0);
  assert.equal(result.auctionOpened, 2);
  const packed = await store.listAuctions("g-zeus", "u-zeus-op");
  const blade = packed.auctions.filter((row) => row.item === "synthetic-auto-blade");
  const gem = packed.auctions.filter((row) => row.item === "synthetic-auto-gem");
  const ore = packed.auctions.filter((row) => row.item === "synthetic-ungraded-ore");
  assert.equal(blade.length, 1);
  assert.equal(gem.length, 1);
  assert.equal(ore.length, 0);
  assert.equal(blade[0].startMinor, 41);
  assert.equal(gem[0].startMinor, 42);
  const delta = Date.parse(blade[0].closesAt) - Date.now();
  assert.ok(delta > 23 * 3600e3);
  assert.ok(delta < 25 * 3600e3);
  assert.equal(packed.loot.some((row) => row.itemName === "synthetic-ungraded-ore"), true);
  assert.equal(packed.loot.some((row) => row.itemName === "synthetic-auto-blade"), false);
});

test("raid confirm draft survives auction open failure", async () => {
  const store = createFixtureStore();
  const beforeRuns = store.dump().runs.length;
  const result = await confirmRead({
    store,
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    kind: "raid",
    splitMethod: "equal_split",
    rows: [
      { row_kind: "participation", text: "synthetic-alpha", name_guess: "synthetic-alpha" },
      { row_kind: "loot", text: "synthetic-fail-open", item_grade: "영웅", sale_minor: "55" },
    ],
  });
  const dump = store.dump();
  assert.equal(result.ok, true);
  assert.equal(result.auctionFailed, 1);
  assert.equal(dump.runs.length, beforeRuns + 1);
  const packed = await store.listAuctions("g-zeus", "u-zeus-op");
  assert.equal(packed.auctions.some((row) => row.item === "synthetic-fail-open"), false);
  assert.equal(packed.loot.some((row) => row.itemName === "synthetic-fail-open"), true);
});
