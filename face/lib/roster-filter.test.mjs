import assert from "node:assert/strict";
import { test } from "node:test";

import {
  attendDisplay,
  classChoices,
  filterRoster,
  powerDisplay,
  publicRosterRows,
  sortRosterRows,
} from "./roster-filter.js";

const ROWS = [
  {
    character_id: "c-alpha",
    name: "synthetic-alpha",
    class: "궁수",
    role: null,
    power: null,
    attend_n: 4,
    attend_of: 7,
    secret: "do-not-copy",
  },
  {
    character_id: "c-bravo",
    name: "synthetic-bravo",
    class: "기사",
    role: null,
    power: null,
    attend_n: 7,
    attend_of: 7,
  },
  {
    character_id: "c-charlie",
    name: "synthetic-charlie",
    class: "마법사",
    role: null,
    power: null,
    attend_n: 5,
    attend_of: 7,
  },
];

test("public roster rows keep provided fields and drop extras", () => {
  const publicRows = publicRosterRows(ROWS);
  assert.equal(publicRows.length, 3);
  assert.equal(publicRows[0].name, "synthetic-alpha");
  assert.equal(publicRows[0].power, null);
  assert.equal(publicRows[0].attend_n, 4);
  assert.equal("secret" in publicRows[0], false);
  assert.equal("measured_at" in publicRows[0], false);
});

test("roster filter does not change values and empty query restores the list", () => {
  const snapshot = JSON.stringify(ROWS);
  const filtered = filterRoster(ROWS, "alpha", "");
  assert.equal(filtered.length, 1);
  assert.equal(filtered[0], ROWS[0]);
  assert.equal(filtered[0].power, null);
  assert.equal(filtered[0].attend_n, 4);
  assert.equal(JSON.stringify(ROWS), snapshot);
  const byClass = filterRoster(ROWS, "", "기사");
  assert.equal(byClass.length, 1);
  assert.equal(byClass[0].name, "synthetic-bravo");
  assert.equal(byClass[0].attend_n, 7);
  const restored = filterRoster(ROWS, "   ", "");
  assert.equal(restored.length, 3);
  assert.equal(restored[0].power, null);
  assert.equal(powerDisplay(restored[0]), "아직 연결 전");
  assert.equal(attendDisplay(restored[0]), "4/7");
  assert.equal(filterRoster(ROWS, "궁수", "").length, 0);
  assert.equal(JSON.stringify(ROWS), snapshot);
});

test("missing combat stays unlinked and class choices come from current rows", () => {
  assert.equal(powerDisplay({ power: null }), "아직 연결 전");
  assert.equal(powerDisplay({ power: undefined }), "아직 연결 전");
  assert.notEqual(powerDisplay({ power: null }), "0");
  assert.equal(attendDisplay({ attend_n: null, attend_of: 7 }), "아직 연결 전");
  assert.deepEqual(classChoices(ROWS), ["궁수", "기사", "마법사"]);
  const attend = sortRosterRows(ROWS, "attend");
  assert.equal(attend[0].name, "synthetic-bravo");
  assert.equal(attend[0].attend_n, 7);
  assert.equal(attend.find((row) => row.name === "synthetic-alpha").power, null);
});
