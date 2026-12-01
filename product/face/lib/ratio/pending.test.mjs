import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "../data/fixture.js";
import { extrasFromStaff } from "../data/staff.js";
import { pendingRatioDrafts } from "./pending.js";

test("a waiting ratio draft is listed with version, method, proposer and time", () => {
  const rows = pendingRatioDrafts(
    { id: 7, version: 3, method: "sheet_formula", origin: "sheet", created_at: "2026-12-01T03:04:00Z", created_by_me: false, proposer: "합성 총무" },
    null,
  );
  assert.deepEqual(rows, [{ id: "7", version: 3, method: "시트 공식", proposer: "합성 총무 님이 만든 초안", createdAt: "2026-12-01 12:04", createdByMe: false }]);
  // Without 050 the policy read's draft still lists it (no time, no name).
  const fallback = pendingRatioDrafts(null, { id: 7, version: 3, method: "equal_split", origin: "template", created_by_me: true });
  assert.equal(fallback[0].proposer, "내가 만든 초안");
  assert.equal(fallback[0].createdAt, "");
  assert.deepEqual(pendingRatioDrafts(null, null), []);
});

test("QA 2026-12-01 #3: 반영 대기 gets the ratio draft that waits (fixture store end to end)", async () => {
  const store = createFixtureStore();
  const guild = "g-zeus";
  const op = await store.sessionForRole(guild, "operator");
  const ap = await store.sessionForRole(guild, "approver");
  const before = await extrasFromStaff({ staff: { pending_runs: [] } }, { store, guild, userId: ap.userId });
  assert.deepEqual(before.ratioDrafts, [], "no draft yet: nothing listed");
  await store.proposeRatioDraft({ guildId: guild, actorId: op.userId, note: "", method: null, ratios: [{ key: "w1", pct: 60 }, { key: "w2", pct: 40 }], sheet: null });
  const after = await extrasFromStaff({ staff: { pending_runs: [] } }, { store, guild, userId: ap.userId });
  assert.equal(after.ratioDrafts.length, 1, "the bad case: the desk said 대기 중인 초안이 없어요");
  assert.equal(after.ratioDrafts[0].createdByMe, false);
  assert.match(after.ratioDrafts[0].createdAt, /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/);
  const member = await store.sessionForRole(guild, "member");
  const seen = await extrasFromStaff({ staff: null }, { store, guild, userId: member.userId });
  assert.equal(seen.ratioDrafts, undefined, "members never get it");
});
