import assert from "node:assert/strict";
import { test } from "node:test";

import { APPROVE_MESSAGES, approveDraftOnServer, liftKeysOf } from "./approve.js";
import { reasonSentence } from "../record/engine-reasons.js";

const ENV = { GUILDOPS_JOB_URL: "http://127.0.0.1:8790/", GUILDOPS_JOB_TOKEN: "test-token-not-real" };
const PROPOSER = "11111111-1111-4111-8111-111111111111";
const APPROVER = "22222222-2222-4222-8222-222222222222";
const RATIOS = [{ key: "w1", pct: 70 }, { key: "w2", pct: 30 }];
const POLICY_DERIVED = {
  ratios: [
    { key: "w1", group: "weights", adjustable: true, value: 0.5 },
    { key: "c1", group: "factors", adjustable: false, derived_by: "r1", source: { kind: "formula_literal" } },
    { key: "c2", group: "factors", adjustable: false, derived_by: "r1", source: { kind: "formula_literal" } },
    { key: "r1", group: "cut", adjustable: true, value: 0.2 },
  ],
};
const POLICY_LIFTED = {
  ratios: [
    { key: "c1", group: "factors", adjustable: true, lifted: true, derived_by: "r1", source: { kind: "input_cell" } },
    { key: "r1", group: "cut", adjustable: true, value: 0.2 },
  ],
};
const POLICY_PLAIN = { ratios: [{ key: "w1", group: "weights", adjustable: true, value: 0.5 }] };

// A fake work server: routes are "METHOD /path" -> {status, body}. Records every call in order.
function fakeServer(routes, { throwOn = null } = {}) {
  const calls = [];
  const fetchImpl = async (url, init = {}) => {
    const path = new URL(url).pathname;
    const key = `${init.method || "GET"} ${path}`;
    calls.push({ key, url, init, body: init.body ? JSON.parse(init.body) : undefined });
    if (throwOn && key === throwOn) throw new Error("connection refused");
    const route = routes[key];
    if (!route) throw new Error(`no route for ${key}`);
    return { status: route.status, json: async () => route.body };
  };
  fetchImpl.calls = calls;
  return fetchImpl;
}

const ok200 = (body = {}) => ({ status: 200, body });
const fail = (status, detail) => ({ status, body: { detail } });
const keysOfCalls = (fetchImpl) => fetchImpl.calls.map((c) => c.key);

test("the lift is asked of the server with the proposer as actor and the approver as approved_by, before apply", async () => {
  const f = fakeServer({
    "GET /policy/g-test": ok200(POLICY_DERIVED),
    "POST /policy/lift": ok200({ lifted: [] }),
    "POST /policy/apply": ok200({ changed: ["w1"] }),
  });
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: f });
  assert.deepEqual(got, { ok: true, lifted: ["c1", "c2"] });
  assert.deepEqual(keysOfCalls(f), ["GET /policy/g-test", "POST /policy/lift", "POST /policy/apply"]);
  assert.deepEqual(f.calls[1].body, { guild: "g-test", keys: ["c1", "c2"], actor: PROPOSER, approved_by: APPROVER });
  assert.deepEqual(f.calls[2].body, { guild: "g-test", ratios: RATIOS, actor: APPROVER });
  assert.equal(f.calls[1].init.headers["x-job-token"], ENV.GUILDOPS_JOB_TOKEN);
});

test("a derived number already lifted is not lifted again; apply still runs", async () => {
  const f = fakeServer({ "GET /policy/g-test": ok200(POLICY_LIFTED), "POST /policy/apply": ok200({}) });
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: f });
  assert.deepEqual(got, { ok: true, lifted: [] });
  assert.deepEqual(keysOfCalls(f), ["GET /policy/g-test", "POST /policy/apply"]);
});

test("a policy with no derived ratio asks for no lift at all", async () => {
  const f = fakeServer({ "GET /policy/g-test": ok200(POLICY_PLAIN), "POST /policy/apply": ok200({}) });
  assert.equal((await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: f })).ok, true);
  assert.deepEqual(liftKeysOf(POLICY_PLAIN), []);
  assert.deepEqual(keysOfCalls(f), ["GET /policy/g-test", "POST /policy/apply"]);
});

test("bad case: the same person cannot approve, and no server call is made", async () => {
  const f = fakeServer({});
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: PROPOSER, ratios: RATIOS, env: ENV, fetchImpl: f });
  assert.equal(got.ok, false);
  assert.equal(got.stage, "check");
  assert.equal(got.message, APPROVE_MESSAGES.same_person);
  assert.equal(f.calls.length, 0);
});

test("bad case: when the lift is refused, apply is never called", async () => {
  for (const [status, detail, message] of [
    [400, "approver_must_differ", APPROVE_MESSAGES.approver_must_differ],
    [409, "proof_diff", APPROVE_MESSAGES.proof_diff],
    [400, "bad_targets", APPROVE_MESSAGES.bad_targets],
  ]) {
    const f = fakeServer({
      "GET /policy/g-test": ok200(POLICY_DERIVED),
      "POST /policy/lift": fail(status, detail),
      "POST /policy/apply": ok200({}),
    });
    const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: f });
    assert.deepEqual([got.ok, got.stage, got.status, got.message], [false, "lift", status, message], detail);
    assert.equal(keysOfCalls(f).includes("POST /policy/apply"), false, `apply must not run after ${detail}`);
  }
});

test("bad case: a key that belongs to another guild is refused by the lift, and apply is never called", async () => {
  // The server answers not_liftable for a key this guild's policy does not hold (another guild's key, or a made-up one).
  const f = fakeServer({
    "GET /policy/g-test": ok200(POLICY_DERIVED),
    "POST /policy/lift": fail(400, "not_liftable"),
    "POST /policy/apply": ok200({}),
  });
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: f });
  assert.deepEqual([got.ok, got.stage, got.message], [false, "lift", APPROVE_MESSAGES.not_liftable]);
  assert.equal(keysOfCalls(f).includes("POST /policy/apply"), false);
});

test("bad case: without a known proposer the lift is not requested and apply is not called", async () => {
  const f = fakeServer({ "GET /policy/g-test": ok200(POLICY_DERIVED), "POST /policy/apply": ok200({}) });
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: null, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: f });
  assert.deepEqual([got.ok, got.stage, got.message], [false, "lift", APPROVE_MESSAGES.proposer_unknown]);
  assert.deepEqual(keysOfCalls(f), ["GET /policy/g-test"]);
});

test("a failed apply after a good lift is reported at the apply stage, with the lift already on the server", async () => {
  const f = fakeServer({
    "GET /policy/g-test": ok200(POLICY_DERIVED),
    "POST /policy/lift": ok200({}),
    "POST /policy/apply": fail(400, "pct_not_100"),
  });
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: f });
  assert.deepEqual([got.ok, got.stage, got.status, got.message], [false, "apply", 400, APPROVE_MESSAGES.pct_not_100]);
});

test("the server off, unreachable, or without a policy file refuses before any change", async () => {
  const off = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: {}, fetchImpl: fakeServer({}) });
  assert.deepEqual([off.ok, off.stage], [false, "off"]);
  const down = fakeServer({}, { throwOn: "GET /policy/g-test" });
  const unreachable = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: down });
  assert.deepEqual([unreachable.ok, unreachable.status, unreachable.message], [false, 503, APPROVE_MESSAGES.unavailable]);
  const none = fakeServer({ "GET /policy/g-test": fail(404, "no_policy") });
  const nopolicy = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, env: ENV, fetchImpl: none });
  assert.deepEqual([nopolicy.ok, nopolicy.status], [false, 404]);
  assert.deepEqual(keysOfCalls(none), ["GET /policy/g-test"]);
});

const EVIDENCE = { group: "g3", tab_index: 2, total_cell: "E2", distribute_cell: "F2", cut: 0.2, cut_key: "r2", workbook_ref: "/uploads/book.xlsx" };
const ADOPTED = { cut_key: "r2", dry_run: false };
const POLICY_AFTER_ADOPTION = { ratios: [
  { key: "c1", group: "factors", adjustable: false, derived_by: "r2", source: { kind: "formula_literal" } },
  { key: "r2", group: "cut", adjustable: true, value: 0.2 },
] };

test("a nomination is adopted first (proposer as actor, approver as approved_by), then lift, then apply, in that order", async () => {
  const f = fakeServer({
    "POST /rates/evidence": ok200(ADOPTED),
    "GET /policy/g-test": ok200(POLICY_AFTER_ADOPTION),
    "POST /policy/lift": ok200({}),
    "POST /policy/apply": ok200({}),
  });
  const ratios = [{ key: "r2", pct: 20 }];
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios, evidence: EVIDENCE, workbookRef: EVIDENCE.workbook_ref, env: ENV, fetchImpl: f });
  assert.equal(got.ok, true, JSON.stringify(got));
  assert.deepEqual(keysOfCalls(f), ["POST /rates/evidence", "GET /policy/g-test", "POST /policy/lift", "POST /policy/apply"]);
  assert.deepEqual(f.calls[0].body, { guild: "g-test", group: "g3", workbook_ref: "/uploads/book.xlsx", tab_index: 2, total_cell: "E2", distribute_cell: "F2", actor: PROPOSER, approved_by: APPROVER, dry_run: false });
  assert.deepEqual(f.calls[2].body, { guild: "g-test", keys: ["c1"], actor: PROPOSER, approved_by: APPROVER });
});

test("bad case: a refused adoption stops before lift and apply, and the message is the server's sentence", async () => {
  const f = fakeServer({
    "POST /rates/evidence": fail(409, "rate_named_proof_diff"),
    "GET /policy/g-test": ok200(POLICY_AFTER_ADOPTION),
    "POST /policy/lift": ok200({}),
    "POST /policy/apply": ok200({}),
  });
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: [{ key: "r2", pct: 20 }], evidence: EVIDENCE, workbookRef: EVIDENCE.workbook_ref, env: ENV, fetchImpl: f });
  assert.deepEqual([got.ok, got.stage, got.status], [false, "adopt", 409]);
  assert.equal(got.message, reasonSentence("rate_named_proof_diff"));
  assert.deepEqual(keysOfCalls(f), ["POST /rates/evidence"]);
});

test("bad case: an adoption that gives a different cut than the draft shows is refused before apply", async () => {
  const f = fakeServer({
    "POST /rates/evidence": ok200({ cut_key: "r5", dry_run: false }),
    "GET /policy/g-test": ok200(POLICY_AFTER_ADOPTION),
    "POST /policy/apply": ok200({}),
  });
  const got = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: [{ key: "r2", pct: 20 }], evidence: EVIDENCE, workbookRef: EVIDENCE.workbook_ref, env: ENV, fetchImpl: f });
  assert.deepEqual([got.ok, got.stage], [false, "adopt"]);
  assert.equal(got.message, reasonSentence("evidence_changed"));
  assert.equal(keysOfCalls(f).includes("POST /policy/apply"), false);
});

test("bad case: a nomination without a workbook, or by the same person, makes no server call", async () => {
  const f = fakeServer({});
  const noBook = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: APPROVER, ratios: RATIOS, evidence: EVIDENCE, workbookRef: "", env: ENV, fetchImpl: f });
  assert.deepEqual([noBook.ok, noBook.stage], [false, "adopt"]);
  const same = await approveDraftOnServer({ guild: "g-test", proposerId: PROPOSER, approverId: PROPOSER, ratios: RATIOS, evidence: EVIDENCE, workbookRef: EVIDENCE.workbook_ref, env: ENV, fetchImpl: f });
  assert.equal(same.stage, "check");
  assert.equal(f.calls.length, 0);
});
