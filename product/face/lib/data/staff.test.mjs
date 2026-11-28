import assert from "node:assert/strict";
import { test } from "node:test";

import { extrasFromStaff } from "./staff.js";

const run = (id, state) => ({ run_id: id, state, content_kind: "boss", roster_status: "confirmed", method: "equal_split", created_by_me: false });

test("face_read state maps to the approve view: pending is a draft, calculated is approved", async () => {
  const payload = { staff: { split_method_default: "equal_split", pending_runs: [run("r1", "pending"), run("r2", "calculated")] } };
  const extras = await extrasFromStaff(payload, { store: { name: "postgres" }, guild: "g-zeus", userId: "u" });
  assert.deepEqual(extras.pendingRuns.map((row) => [row.id, row.status]), [["r1", "draft"], ["r2", "approved"]]);
});

test("the Postgres store supplies the staff roster and the latest split; members get neither", async () => {
  const calls = [];
  const store = {
    name: "postgres",
    listRoster: async (guild, userId) => {
      calls.push(["roster", guild, userId]);
      return [{ id: "c1", name: "synthetic-alpha" }];
    },
    splitPreviewRead: async ({ guildId, userId }) => {
      calls.push(["split", guildId, userId]);
      return { runId: "r1", status: "draft", lines: [{ characterId: "c1", amount: 50, kind: "credit" }], remainder: 0, label: "계산됨 · 승인 전" };
    },
  };
  const staffOut = await extrasFromStaff({ staff: { pending_runs: [] } }, { store, guild: "g-zeus", userId: "u-op" });
  assert.equal(staffOut.roster[0].name, "synthetic-alpha");
  assert.equal(staffOut.splitPreview.runId, "r1");
  assert.deepEqual(calls, [["roster", "g-zeus", "u-op"], ["split", "g-zeus", "u-op"]]);
  calls.length = 0;
  const memberOut = await extrasFromStaff({}, { store, guild: "g-zeus", userId: "u-mem" });
  assert.equal(memberOut.roster, undefined);
  assert.equal(memberOut.splitPreview, undefined);
  assert.equal(calls.length, 0, "no staff reads for a member");
});
