import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "./data/fixture.js";
import { POWER_COLUMN_MISSING_TEXT, powerColumnNote } from "./roster-power.js";

test("QA 2026-12-01 #5: no power column in the confirmed sheet -> one sentence; operator gets the photo link", () => {
  assert.equal(POWER_COLUMN_MISSING_TEXT, "시트에서 전투력(장비점수·스펙 등) 열을 찾지 못했어요.");
  const op = powerColumnNote({ status: "none" }, "operator");
  assert.deepEqual(op, { text: POWER_COLUMN_MISSING_TEXT, action: "전투력 사진 올리기", link: true });
  const member = powerColumnNote({ status: "none" }, "member");
  assert.equal(member.link, false);
  assert.match(member.text, /총무가 전투력 사진으로 넣으면/);
  assert.equal(powerColumnNote({ status: "ambiguous" }, "approver").link, false, "전투력 올리기 is the operator's");
  // nothing when the column was found, or when nothing is known (no confirmed sheet, a database without 050)
  assert.equal(powerColumnNote({ status: "found" }, "operator"), null);
  assert.equal(powerColumnNote(null, "operator"), null);
  assert.equal(powerColumnNote({ status: null }, "member"), null);
});

test("the fixture store answers members of the guild only", async () => {
  const store = createFixtureStore();
  const op = await store.sessionForRole("g-zeus", "operator");
  const member = await store.sessionForRole("g-zeus", "member");
  assert.equal(await store.sheetPowerStatus({ guildId: "g-zeus", userId: member.userId }), null);
  store.setSheetPowerStatus("g-zeus", "none");
  assert.equal((await store.sheetPowerStatus({ guildId: "g-zeus", userId: member.userId })).status, "none");
  assert.equal((await store.sheetPowerStatus({ guildId: "g-zeus", userId: op.userId })).status, "none");
  assert.equal(await store.sheetPowerStatus({ guildId: "g-zeus", userId: "u-nobody" }), null);
  assert.equal(await store.sheetPowerStatus({ guildId: "g-zeus", userId: "" }), null);
});
