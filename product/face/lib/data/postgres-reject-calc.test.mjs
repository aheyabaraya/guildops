import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import { createPostgresStore, setSqlForTest } from "./postgres.js";

// The Postgres reject runs the calc undo path: reject_settlement_draft (032) returns the calc params,
// the store puts the record back through the work server's POST /records/restore, and if that cannot be done
// the whole transaction (the reject too) is rolled back. The SQL side is checked by
// product/service/test_v07_reject_remote.py (it stops at the token); this drives the store's entry point
// with a fake SQL client and a fake work server, so the restore step and its failure are covered offline.
const GUILD = "g-zeus";
const APPROVER = "cccccccc-0001-4000-8000-000000000002";
const RUN = "ffffffff-0032-4000-8000-000000000001";
const TOKEN = [{ tab: "분배 계산", cell: "F2", kind: "number", num: 0, txt: null }];
const ENV_KEYS = ["GUILDOPS_JOB_URL", "GUILDOPS_JOB_TOKEN"];
const saved = Object.fromEntries(ENV_KEYS.map((key) => [key, process.env[key]]));
const realFetch = globalThis.fetch;

let rejectReturns;
let committed;
let rolledBack;
let restoreCalls;
let engine;

function fakeSql() {
  const tx = async (strings, ...values) => {
    const text = strings.join("?");
    if (text.includes("reject_settlement_draft")) {
      assert.equal(values[0], RUN);
      assert.equal(values[1], APPROVER);
      return [{ r: rejectReturns }];
    }
    return [];
  };
  return { begin: async (fn) => { try { const out = await fn(tx); committed += 1; return out; } catch (err) { rolledBack += 1; throw err; } } };
}

beforeEach(() => {
  committed = 0;
  rolledBack = 0;
  restoreCalls = [];
  engine = { down: false, refuse: false };
  process.env.GUILDOPS_JOB_URL = "http://engine.test";
  process.env.GUILDOPS_JOB_TOKEN = "t";
  globalThis.fetch = async (url, init = {}) => {
    const path = String(url).replace(/^http:\/\/[^/]+/, "");
    if (path !== "/records/restore") return new Response("{}", { status: 404 });
    if (engine.down) throw new Error("connection refused");
    restoreCalls.push(JSON.parse(init.body));
    // the client judges the restore by the HTTP status
    return new Response(JSON.stringify({ ok: !engine.refuse, restored: 1 }), { status: engine.refuse ? 500 : 200 });
  };
  setSqlForTest(fakeSql());
});

afterEach(() => {
  setSqlForTest(null);
  globalThis.fetch = realFetch;
  for (const key of ENV_KEYS) {
    if (saved[key] === undefined) delete process.env[key];
    else process.env[key] = saved[key];
  }
});

const reject = () => createPostgresStore().rejectDraft({ guildId: GUILD, actorId: APPROVER, runId: RUN, reason: "합성 반려" });

test("rejecting a calc draft puts its record back through the engine with the stored restore token", async () => {
  rejectReturns = { status: "rejected", params: { source: "calc", record: { budget: "240" }, restore: TOKEN } };
  assert.deepEqual(await reject(), { ok: true, restored: true });
  assert.equal(restoreCalls.length, 1);
  assert.deepEqual(restoreCalls[0].restore, TOKEN, "the token the draft stored is the token sent back");
  assert.equal(restoreCalls[0].guild, GUILD);
  assert.equal(restoreCalls[0].actor, APPROVER);
  assert.equal(committed, 1);
});

test("a draft that was not made by the calc is rejected without touching the engine", async () => {
  rejectReturns = { status: "rejected", params: { source: "sql" } };
  assert.deepEqual(await reject(), { ok: true, restored: false });
  assert.equal(restoreCalls.length, 0);
  rejectReturns = { status: "rejected", params: null };
  assert.deepEqual(await reject(), { ok: true, restored: false });
  assert.equal(restoreCalls.length, 0);
});

test("when the engine cannot put the record back, nothing is rejected: the whole transaction rolls back", async () => {
  rejectReturns = { status: "rejected", params: { source: "calc", restore: TOKEN } };
  engine.refuse = true;
  await assert.rejects(reject, { code: "calc_unresolved" });
  assert.equal(rolledBack, 1);
  assert.equal(committed, 0);

  engine.refuse = false;
  engine.down = true;
  await assert.rejects(reject, { code: "calc_unresolved" });
  assert.equal(rolledBack, 2);
  assert.equal(committed, 0);

  // the engine switched off (no work server configured) is refused the same way, and never called
  delete process.env.GUILDOPS_JOB_URL;
  engine.down = false;
  restoreCalls.length = 0;
  await assert.rejects(reject, { code: "calc_unresolved" });
  assert.equal(rolledBack, 3);
  assert.equal(restoreCalls.length, 0);
  assert.equal(committed, 0);

  // and once the engine answers, the same reject goes through
  process.env.GUILDOPS_JOB_URL = "http://engine.test";
  assert.deepEqual(await reject(), { ok: true, restored: true });
  assert.equal(committed, 1);
});
