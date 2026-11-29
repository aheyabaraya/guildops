import assert from "node:assert/strict";
import { test } from "node:test";

import { callRecordCalc, callRecordRestore } from "./engine-client.js";

const ENV = { GUILDOPS_JOB_URL: "http://127.0.0.1:8790/", GUILDOPS_JOB_TOKEN: "t" };
const REQ = { guild: "g-zeus", record: { budget: "1000", "mark:synthetic-a": 1 }, roster: [{ name: "synthetic-a" }], actor: "u" };

function stub(status, body) {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    return { status, json: async () => body };
  };
  return { fetchImpl, calls };
}

test("no URL or token: no call is made and the engine is off", async () => {
  const { fetchImpl, calls } = stub(200, {});
  assert.deepEqual(await callRecordCalc(REQ, { env: {}, fetchImpl }), { status: "engine_off" });
  assert.equal(calls.length, 0);
});

test("a 404 from the server (endpoint not there yet) is engine_missing, not an empty success", async () => {
  const { fetchImpl } = stub(404, { detail: "not_found" });
  assert.equal((await callRecordCalc(REQ, { env: ENV, fetchImpl })).status, "engine_missing");
});

test("a network failure is engine_unavailable", async () => {
  const fetchImpl = async () => { throw new Error("refused"); };
  assert.equal((await callRecordCalc(REQ, { env: ENV, fetchImpl })).status, "engine_unavailable");
});

test("ok answer maps lines, totals, remainder, sum check, and the restore token", async () => {
  const body = {
    ok: true,
    lines: [{ name: "synthetic-a", amount: 600 }],
    totals: { budget: 1000 },
    remainder: 400,
    sum_check: null,
    group: "g1",
    shape: "budget_marks",
    restore: [{ tab: "T", cell: "B2", kind: "number", num: 0, txt: null }],
    unresolved: [],
  };
  const { fetchImpl, calls } = stub(200, body);
  const out = await callRecordCalc(REQ, { env: ENV, fetchImpl });
  assert.equal(out.status, "ok");
  assert.deepEqual(out.lines, [{ name: "synthetic-a", amount: 600 }]);
  assert.equal(out.remainder, 400);
  assert.equal(out.group, "g1");
  assert.equal(out.restore.length, 1);
  assert.equal(calls[0].url, "http://127.0.0.1:8790/records/calc");
  assert.equal(calls[0].init.headers["x-job-token"], "t");
  assert.deepEqual(JSON.parse(calls[0].init.body).roster, ["synthetic-a"]);
});

test("ok false is unresolved with the server's reasons; nothing is treated as a draft", async () => {
  const { fetchImpl } = stub(200, { ok: false, unresolved: ["sum_mismatch"], lines: [] });
  assert.deepEqual(await callRecordCalc(REQ, { env: ENV, fetchImpl }), { status: "unresolved", unresolved: ["sum_mismatch"] });
});

test("restore posts the token and reports failure as not ok", async () => {
  const ok = stub(200, { ok: true });
  assert.equal((await callRecordRestore({ guild: "g", restore: [], actor: "u" }, { env: ENV, fetchImpl: ok.fetchImpl })).ok, true);
  const bad = stub(500, {});
  assert.equal((await callRecordRestore({ guild: "g", restore: [], actor: "u" }, { env: ENV, fetchImpl: bad.fetchImpl })).ok, false);
  assert.equal((await callRecordRestore({ guild: "g", restore: [], actor: "u" }, { env: {}, fetchImpl: bad.fetchImpl })).reason, "engine_off");
});

import { readRecordLayout } from "./engine-client.js";

test("the layout list maps groups and the default group; 404 is no_layout", async () => {
  const body = {
    default_group: null,
    groups: [
      { id: "g1", shape: "rate_rows", content: "other", tab_index: 1, tab: "보스 가격", rows: 3, fields: ["value:합성품목1", "value:합성품목2"], has_total: false },
      { id: "g2", shape: "rate_rows", content: "other", tab_index: 1, tab: "보스 가격", rows: 3, fields: ["value:합성품목1"], has_total: true },
    ],
  };
  const { fetchImpl, calls } = stub(200, body);
  const out = await readRecordLayout("g-hit", { env: ENV, fetchImpl });
  assert.equal(out.status, "ok");
  assert.equal(out.defaultGroup, null);
  assert.equal(out.groups.length, 2);
  assert.equal(out.groups[1].hasTotal, true);
  assert.deepEqual(out.groups[0].fields, ["value:합성품목1", "value:합성품목2"]);
  assert.equal(calls[0].url, "http://127.0.0.1:8790/records/layout/g-hit");
  assert.equal(calls[0].init.headers["x-job-token"], "t");
  const none = stub(404, {});
  assert.equal((await readRecordLayout("g-hit", { env: ENV, fetchImpl: none.fetchImpl })).status, "no_layout");
  assert.equal((await readRecordLayout("g-hit", { env: {}, fetchImpl })).status, "engine_off");
});
