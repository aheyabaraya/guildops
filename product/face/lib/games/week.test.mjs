import assert from "node:assert/strict";
import { test } from "node:test";

import { WEEKLY_RESET, weeklyResetFor } from "./calendar.js";
import { groupByWeek, weekRange } from "./week.js";

const THU_0500 = { weekday: 4, time: "05:00", timezone: "Asia/Seoul", status: "verified", source: "synthetic" };

test("no reset value falls back to Monday 00:00 KST and is unverified", () => {
  const range = weekRange("2026-11-26T10:00:00+09:00", null);
  assert.equal(range.start, "2026-11-22T15:00:00.000Z"); // Mon 11-23 00:00 KST
  assert.equal(range.key, "2026-11-23");
  assert.equal(range.unverified, true);
});

test("boundary just before and just after a synthetic Thursday 05:00 reset", () => {
  const before = weekRange("2026-11-26T04:59:00+09:00", THU_0500);
  const after = weekRange("2026-11-26T05:00:00+09:00", THU_0500);
  assert.equal(before.key, "2026-11-19");
  assert.equal(after.key, "2026-11-26");
  assert.notEqual(before.key, after.key);
  assert.equal(after.unverified, false);
});

test("the same moment lands in different weeks for different game resets", () => {
  const when = "2026-11-25T12:00:00+09:00"; // Wednesday
  assert.notEqual(weekRange(when, null).key, weekRange(when, THU_0500).key);
});

test("groupByWeek orders weeks newest first and keeps rows", () => {
  const groups = groupByWeek(
    [
      { id: 1, date: "2026-11-23" },
      { id: 2, date: "2026-11-20" },
      { id: 3, date: "2026-11-17" },
      { id: 4, date: "2026-11-24" },
    ],
    null,
  );
  assert.deepEqual(groups.map((g) => g.key), ["2026-11-23", "2026-11-16"]);
  assert.deepEqual(groups[0].rows.map((r) => r.id), [1, 4]);
  assert.deepEqual(groups[1].rows.map((r) => r.id), [2, 3]);
});

test("game resets stay null until confirmed", () => {
  for (const game of ["zeus", "lordsnine", "hit2"]) assert.equal(weeklyResetFor(game), null);
  assert.equal(Object.keys(WEEKLY_RESET).length, 3);
});

test("the unverified-reset note says plainly what is unknown and what is assumed", async () => {
  const { WEEK_UNVERIFIED_NOTE } = await import("./week.js");
  assert.match(WEEK_UNVERIFIED_NOTE, /주간 초기화 시각을 아직 확인하지 못했어요/);
  assert.match(WEEK_UNVERIFIED_NOTE, /월요일 00:00\(한국 시간\)으로 가정/);
});
