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

// 2026-12-01 walkthrough #3 (Hit2 shape): the column is there and empty. 명단's top said "열을 찾지 못했어요", the rows
// said only "아직 연결 전", and the intake item said "찾지 못했거나 그 칸이 비어 있어요". One status, one sentence.
test("an empty power column reads the same on 명단, its rows and the intake item", async () => {
  const { withSheetPowerStatus, POWER_COLUMN_TEXT } = await import("./roster-power.js");
  const { jobItems } = await import("./jobs/actions.js");
  const note = powerColumnNote({ status: "empty" }, "operator");
  assert.equal(note.text, "시트의 전투력 칸은 찾았지만 비어 있어요.");
  assert.doesNotMatch(note.text, /찾지 못했어요/);
  const rows = withSheetPowerStatus(
    [
      { character_id: "c1", name: "synthetic-party1-a", power: null },
      { character_id: "c2", name: "synthetic-party1-b", power: 410, power_source: "사진" },
      { character_id: "c3", name: "synthetic-party1-c", power: null, power_gap: "시트 값이 0이에요" },
    ],
    { status: "empty" },
  );
  assert.deepEqual(rows.map((r) => r.power_gap || ""), ["시트 칸이 비어 있어요", "", "시트 값이 0이에요"]);
  assert.equal(withSheetPowerStatus([{ power: null }], { status: "none" })[0].power_gap, undefined, "none: the column note says it");
  const job = { job_id: "j1", status: "confirmed", issues: [] };
  for (const code of ["empty", "none", "ambiguous"]) {
    job.issues = [{ kind: "power_unresolved", code, guild_apply: "blocked", severity: "warn" }];
    const [item] = jobItems(job, { guild: "g-syn" });
    assert.ok(item.meaning.startsWith(POWER_COLUMN_TEXT[code]), code);
    assert.doesNotMatch(item.meaning, /찾지 못했거나/, code);
  }
  job.issues = [{ kind: "power_unresolved", guild_apply: "blocked" }];
  assert.doesNotMatch(jobItems(job, { guild: "g-syn" })[0].meaning, /찾지 못했거나/);
});
