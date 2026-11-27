import assert from "node:assert/strict";
import { test } from "node:test";

import { isRosterOnly } from "./content-kind.js";
import { createFixtureStore } from "./data/fixture.js";
import { faceRead } from "./data/read.js";
import { participationTabLabel, ratioText } from "./participation.js";
import { guildTabsFor } from "./query.js";

test("ratioText shows n/of and never invents a zero", () => {
  assert.equal(ratioText(3, 4), "3/4");
  assert.equal(ratioText(0, 4), "0/4");
  assert.equal(ratioText(null, 4), "—");
  assert.equal(ratioText(undefined, 4), "—");
  assert.equal(ratioText(-1, 4), "—");
});

test("participation tab is 명단 기록 for staff and 참여 내역 for members", () => {
  assert.equal(participationTabLabel("operator"), "명단 기록");
  assert.equal(participationTabLabel("approver"), "명단 기록");
  assert.equal(participationTabLabel("member"), "참여 내역");
  const member = Object.fromEntries(guildTabsFor("member"));
  const operator = Object.fromEntries(guildTabsFor("operator"));
  assert.equal(member.raids, "참여 내역");
  assert.equal(operator.raids, "명단 기록");
  assert.deepEqual(Object.keys(member), Object.keys(operator));
});

test("roster-only: no items and no sale means no draft", () => {
  assert.equal(isRosterOnly({ loot: [], saleMinor: "" }), true);
  assert.equal(isRosterOnly({ loot: [], saleMinor: "0" }), true);
  assert.equal(isRosterOnly({ loot: [], saleMinor: "100" }), false);
  assert.equal(isRosterOnly({ loot: [{ itemName: "x" }], saleMinor: "" }), false);
  assert.equal(isRosterOnly({ rosterOnly: true, loot: [{ itemName: "x" }], saleMinor: "100" }), true);
});

async function raids(store, roleHint, period = "7d") {
  const { payload } = await faceRead({ store, guild: "g-zeus", area: "guild", tab: "raids", period, roleHint });
  return payload;
}

test("member reads own attendance and counts, never other names", async () => {
  const store = createFixtureStore();
  const payload = await raids(store, "member");
  const { rows, summary } = payload.data;
  assert.ok(rows.length > 0);
  assert.ok(rows.every((row) => row.roster === null));
  assert.ok(rows.some((row) => row.attended_me === true));
  assert.ok(rows.some((row) => row.attended_me === false));
  assert.equal(summary.events, rows.length);
  assert.equal(summary.attended_me, rows.filter((row) => row.attended_me).length);
  assert.ok(summary.events_all >= summary.events);
  assert.ok(summary.attended_me_all >= summary.attended_me);
  assert.equal(JSON.stringify(payload.data).includes("synthetic-bravo"), false);
});

test("operator reads the roster names per event", async () => {
  const store = createFixtureStore();
  const { rows } = (await raids(store, "operator")).data;
  for (const row of rows) {
    assert.ok(Array.isArray(row.roster));
    assert.equal(row.roster.length, row.attendees);
  }
  assert.ok(rows.some((row) => row.roster.some((person) => person.name === "synthetic-bravo")));
});

test("a roster-only record shows in 명단 기록 and makes no draft", async () => {
  const store = createFixtureStore();
  const runs = store.state.runs.length;
  const before = (await raids(store, "operator", "1d")).data.summary.events;
  const result = await store.recordAttendance({
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    boss: "합성 공성",
    contentKind: "siege",
    participants: ["c-alpha", "c-charlie"],
    saleMinor: "",
    loot: [],
  });
  assert.equal(result.rosterOnly, true);
  assert.equal(store.state.runs.length, runs);
  const after = await raids(store, "operator", "1d");
  assert.equal(after.data.summary.events, before + 1);
  const row = after.data.rows.find((item) => item.boss === "합성 공성");
  assert.equal(row.content_kind, "siege");
  assert.equal(row.attendees, 2);
  const member = await raids(store, "member", "1d");
  assert.equal(member.data.rows.find((item) => item.boss === "합성 공성").attended_me, true);
});
