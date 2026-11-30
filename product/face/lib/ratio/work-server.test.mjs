import assert from "node:assert/strict";
import { test } from "node:test";

import { applySheetDefault, mapServerRatios, readSheetPolicy } from "./work-server.js";

const ENV = { GUILDOPS_JOB_URL: "http://127.0.0.1:8790/", GUILDOPS_JOB_TOKEN: "test-token-not-real" };
const SERVER_POLICY = {
  guild: "예시길드",
  proof: { pass: true, diff: 0 },
  text_conflicts: [{ adopted: "input_cell" }],
  ratios: [
    { key: "w1", label: "전투력 비율", role: "power", group: "weights", pct: 50, adjustable: true, source: { kind: "input_cell", tab_index: 3, cell: "B2" }, value: 0.5 },
    { key: "w2", label: "참여 비율", role: "participation", group: "weights", pct: 50, adjustable: true, source: { kind: "input_cell", tab_index: 3, cell: "B3" }, value: 0.5 },
    { key: "f1", label: "수식 안 비율", group: "factors", pct: null, adjustable: false },
  ],
};
const DB_DEFAULT = { version: 1, ratios: [{ key: "w1", label: "전투력 비율", pct: 60, adjustable: true }] };

function fakeFetch(status, body) {
  const calls = [];
  const fn = async (url, init) => {
    calls.push({ url, init });
    if (body instanceof Error) throw body;
    return { status, json: async () => body };
  };
  fn.calls = calls;
  return fn;
}

test("the sheet default comes from GET /policy/{guild} with the token in a header and the guild name encoded", async () => {
  const fetchImpl = fakeFetch(200, SERVER_POLICY);
  const read = await readSheetPolicy("예시길드", { env: ENV, fetchImpl });
  assert.equal(read.source, "work_server");
  assert.equal(fetchImpl.calls[0].url, `http://127.0.0.1:8790/policy/${encodeURIComponent("예시길드")}`);
  assert.equal(fetchImpl.calls[0].init.headers["x-job-token"], "test-token-not-real");
  // The server's proof stays on the server. A number written inside a formula (pct null) is listed, not adjustable.
  assert.deepEqual(read.ratios.map((row) => row.key), ["w1", "w2", "f1"]);
  assert.equal(read.ratios[2].pct, null);
  assert.equal(read.ratios[2].adjustable, false);
  assert.equal(read.ratios[0].pct, 50);
  assert.equal(read.ratios[0].source.cell, "B2");
  assert.equal(JSON.stringify(read).includes("test-token-not-real"), false, "the token is never returned");
});

test("with the server off (no URL or token) the default is the store's first version and no request is sent", async () => {
  const fetchImpl = fakeFetch(200, SERVER_POLICY);
  const out = await applySheetDefault({ approved: null, sheet_default: DB_DEFAULT }, "예시길드", { staff: true, env: {}, fetchImpl });
  assert.equal(fetchImpl.calls.length, 0);
  assert.equal(out.sheetSource, "db_first_version");
  assert.equal(out.sheetSourceReason, "off");
  assert.equal(out.sheet_default.version, 1);
});

test("a 404 from the server (no policy file) falls back to the store's first version and says so", async () => {
  const out = await applySheetDefault({ sheet_default: DB_DEFAULT }, "예시길드", { staff: true, env: ENV, fetchImpl: fakeFetch(404, { detail: "no_policy" }) });
  assert.equal(out.sheetSource, "db_first_version");
  assert.equal(out.sheetSourceReason, "no_policy");
  assert.equal(out.sheet_default.ratios[0].pct, 60);
});

test("a network failure or a server error counts as unavailable, not as a policy", async () => {
  const down = await applySheetDefault({ sheet_default: DB_DEFAULT }, "예시길드", { staff: true, env: ENV, fetchImpl: fakeFetch(0, new Error("refused")) });
  assert.equal(down.sheetSourceReason, "unavailable");
  const bad = await applySheetDefault({ sheet_default: DB_DEFAULT }, "예시길드", { staff: true, env: ENV, fetchImpl: fakeFetch(500, {}) });
  assert.equal(bad.sheetSourceReason, "unavailable");
  assert.equal(bad.sheet_default.version, 1);
});

test("with the server up, the default takes the server's percents and keeps the store's version for the adjusted check", async () => {
  const out = await applySheetDefault({ approved: { version: 2 }, sheet_default: DB_DEFAULT }, "예시길드", { staff: true, env: ENV, fetchImpl: fakeFetch(200, SERVER_POLICY) });
  assert.equal(out.sheetSource, "work_server");
  assert.equal(out.sheet_default.from, "work_server");
  assert.equal(out.sheet_default.version, 1);
  assert.equal(out.sheet_default.ratios[0].pct, 50, "server value, not the stored 60");
});

test("with no store version and a server policy, the default has no version number", async () => {
  const out = await applySheetDefault({ sheet_default: null }, "예시길드", { staff: true, env: ENV, fetchImpl: fakeFetch(200, SERVER_POLICY) });
  assert.equal(out.sheet_default.version, null);
  assert.equal(out.sheetSource, "work_server");
});

test("members never trigger the server read, and the view keeps its own data", async () => {
  const fetchImpl = fakeFetch(200, SERVER_POLICY);
  const ratio = { approved: { version: 1 }, sheet_default: null };
  const out = await applySheetDefault(ratio, "예시길드", { staff: false, env: ENV, fetchImpl });
  assert.equal(fetchImpl.calls.length, 0);
  assert.equal(out, ratio);
});

test("mapServerRatios keeps formula numbers (pct null), drops rows without a key or with a non-numeric pct", () => {
  const rows = mapServerRatios([{ key: "a", pct: 40 }, { key: "b", pct: null }, { key: "c", pct: "10" }, { pct: 10 }, null]);
  assert.deepEqual(rows.map((row) => [row.key, row.label, row.role, row.pct]), [["a", "a", "unknown", 40], ["b", "b", "unknown", null]]);
});
