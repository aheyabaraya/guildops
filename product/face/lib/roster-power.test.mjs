import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "./data/fixture.js";
import { publicRosterRows } from "./roster-filter.js";
import { powerGapText, powerSourceText, unmatchedPowerRows, withRosterPower } from "./roster-power.js";

// 046 shape (combat_power_roster). Synthetic.
const POWER = {
  characters: [
    { character_id: "c-alpha", value: 1000, source: "sheet", sheet_tab: "길드원", sheet_cell: "C2", sheet_column: "장비 점수", gap: null },
    { character_id: "c-bravo", value: null, source: null, gap: { reason: "blank", sheet_tab: "길드원", sheet_cell: "C3" } },
    { character_id: "c-charlie", value: 1500, source: "screenshot_read", sheet_tab: null, sheet_cell: null, gap: null },
  ],
  unmatched: [{ sheet_name: "synthetic-zeus-echo", sheet_tab: "길드원", sheet_cell: "C5", reason: "unknown_character" }],
};
const ROWS = [
  { character_id: "c-alpha", name: "synthetic-alpha", power: 1000, attend_n: 1, attend_of: 2 },
  { character_id: "c-bravo", name: "synthetic-bravo", power: null, attend_n: 1, attend_of: 2 },
  { character_id: "c-charlie", name: "synthetic-charlie", power: 1500, attend_n: 1, attend_of: 2 },
];

test("each roster power says where it came from: sheet tab!cell (header) or a screenshot", () => {
  const rows = publicRosterRows(withRosterPower(ROWS, POWER));
  assert.equal(rows[0].power_source, "시트 · 길드원!C2 (장비 점수)");
  assert.equal(rows[2].power_source, "사진");
  assert.equal(rows[0].power, 1000);
});

test("a blank sheet cell stays missing with its reason, never shown as 0", () => {
  const [, bravo] = publicRosterRows(withRosterPower(ROWS, POWER));
  assert.equal(bravo.power, null);
  assert.equal(bravo.power_gap, "시트 칸이 비어 있어요 · 길드원!C3");
  assert.equal(bravo.power_source, undefined);
});

test("a row without a recorded source gets no made-up source", () => {
  const rows = withRosterPower(ROWS, { characters: [{ character_id: "c-alpha", value: 100, source: null, gap: null }] });
  assert.equal(rows[0].power_source, undefined);
  assert.equal(powerSourceText("made_up", "x"), "");
  assert.equal(powerGapText({ reason: "made_up" }), "");
});

test("sheet names that match no character are listed for staff, never as a power", () => {
  assert.deepEqual(unmatchedPowerRows(POWER), [{ name: "synthetic-zeus-echo", text: "명단에 없는 이름이에요 · 길드원!C5" }]);
  assert.deepEqual(unmatchedPowerRows({ unmatched: [] }), []);
  assert.deepEqual(unmatchedPowerRows(null), []);
});

test("fixture store answers the same shape for its guild only", async () => {
  const store = createFixtureStore();
  await store.insertCombatPowerSnapshot({ guildId: "g-zeus", characterId: "c-alpha", value: 4200, source: "screenshot_read", confirmedBy: "u" });
  const zeus = await store.rosterPower({ guildId: "g-zeus" });
  const alpha = zeus.characters.find((row) => row.character_id === "c-alpha");
  assert.equal(alpha.value, 4200);
  assert.equal(alpha.source, "screenshot_read");
  const lords = await store.rosterPower({ guildId: "g-lords" });
  assert.ok(lords.characters.every((row) => row.character_id !== "c-alpha"));
});
