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

// 명단 이름과 정확히 같을 때만 연결한다. 동명 둘이면 미정, 추정 금지(본문 글자로 맞추지 않는다).
const ROSTER = [
  { id: "c-alpha", name: "synthetic-alpha" },
  { id: "c-bravo", name: "synthetic-bravo" },
  { id: "c-twin-1", name: "synthetic-twin" },
  { id: "c-twin-2", name: "synthetic-twin" },
];

function recordingStore() {
  const calls = { attendance: [], candidates: [] };
  return {
    calls,
    async listRoster() {
      return ROSTER;
    },
    async recordAttendance(args) {
      calls.attendance.push(args);
      return { eventId: "evt-synthetic", loot: args.loot || [] };
    },
    async proposeCandidate(args) {
      calls.candidates.push(args.name);
      return { ok: true };
    },
  };
}

function participation(name, text = name) {
  return { row_kind: "participation", text, name_guess: name, confidence: "sure" };
}

test("an exact roster name links the participation row to that character", async () => {
  const store = recordingStore();
  await confirmRead({ store, guildId: "g-zeus", actorId: "u-op", kind: "participation", rows: [participation("synthetic-alpha")], contentKind: "boss", saleMinor: "0" });
  assert.deepEqual(store.calls.attendance[0].participants, ["c-alpha"]);
  assert.deepEqual(store.calls.candidates, []);
});

test("a name that is not on the roster is not linked; it stays a new-member candidate", async () => {
  const store = recordingStore();
  await confirmRead({ store, guildId: "g-zeus", actorId: "u-op", kind: "participation", rows: [participation("synthetic-ghost")], contentKind: "boss", saleMinor: "0" });
  assert.deepEqual(store.calls.attendance[0].participants, []);
  assert.deepEqual(store.calls.candidates, ["synthetic-ghost"]);
});

test("two roster members with the same name leave the row unresolved and are not proposed as new", async () => {
  const store = recordingStore();
  await confirmRead({ store, guildId: "g-zeus", actorId: "u-op", kind: "participation", rows: [participation("synthetic-twin")], contentKind: "boss", saleMinor: "0" });
  assert.deepEqual(store.calls.attendance[0].participants, []);
  assert.deepEqual(store.calls.candidates, []);
});

test("a roster name that appears only in the read text (no name_guess) is never guessed", async () => {
  const store = recordingStore();
  const row = { row_kind: "participation", text: "synthetic-alpha 150", name_guess: null, confidence: "unsure" };
  await confirmRead({ store, guildId: "g-zeus", actorId: "u-op", kind: "participation", rows: [row], contentKind: "boss", saleMinor: "0" });
  assert.deepEqual(store.calls.attendance[0].participants, []);
});

test("loot rows follow the same rule: exact and unique links, duplicate or missing stays unresolved", async () => {
  const store = recordingStore();
  const loot = (name) => ({ row_kind: "loot", text: "synthetic-ring", name_guess: name, item_grade: null, confidence: "sure", sale_minor: "" });
  await confirmRead({ store, guildId: "g-zeus", actorId: "u-op", kind: "loot", rows: [loot("synthetic-bravo"), loot("synthetic-twin"), loot("synthetic-ghost")], contentKind: "boss", saleMinor: "0" });
  const [linked, twin, ghost] = store.calls.attendance[0].loot;
  assert.equal(linked.characterId, "c-bravo");
  assert.equal(twin.characterId, null);
  assert.equal(ghost.characterId, null);
});

test("the form's explicit pick is a character id, so a duplicate name can still be resolved by the operator", () => {
  const rows = rowsFromForm({
    row_text: ["synthetic-line"],
    row_read: ["synthetic-twin"],
    row_name: ["c-twin-2"],
    row_kind: ["participation"],
  });
  assert.equal(rows[0].characterId, "c-twin-2");
  assert.equal(rows[0].name_guess, "synthetic-twin");
});

test("the operator can mark an exactly matching row as 모름(미확정): it is not linked and not proposed", async () => {
  const store = recordingStore();
  const rows = rowsFromForm({ row_kind: ["participation"], row_text: ["synthetic-alpha"], row_read: ["synthetic-alpha"], row_name: ["__unresolved__"] });
  assert.equal(rows[0].unresolved, true);
  await confirmRead({ store, guildId: "g-zeus", actorId: "u-op", kind: "participation", rows, contentKind: "boss", saleMinor: "0" });
  assert.deepEqual(store.calls.attendance[0].participants, []);
  assert.deepEqual(store.calls.candidates, []);
});

test("a blank pick keeps the exact-name default; only the explicit 모름 choice overrides it", () => {
  const rows = rowsFromForm({ row_text: ["synthetic-alpha"], row_read: ["synthetic-alpha"], row_name: [""] });
  assert.equal(rows[0].unresolved, false);
  assert.equal(rows[0].name_guess, "synthetic-alpha");
});
