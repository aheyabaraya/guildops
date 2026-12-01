import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "../data/fixture.js";
import { LOCATION_HEADER, REQUEST_TIMEOUT_MS } from "../submit-lock.js";
import {
  APPLYING_TEXT,
  SUBMIT_TIMEOUT_MS,
  draftAppliedOnServer,
  elapsedText,
  forgetSent,
  rememberSent,
  sendApprove,
  sentRecently,
  stateOutcome,
} from "./approve-flow.js";
import { applyDraftOnServer, ratiosAlreadyApplied } from "./approve.js";
import { handleRatioPost, ratioState } from "./handle.js";

const ENV = { GUILDOPS_JOB_URL: "http://127.0.0.1:8790", GUILDOPS_JOB_TOKEN: "test-token-not-real" };
const form = (entries) => new Map(Object.entries(entries));

test("the press says what is happening, with the seconds", () => {
  assert.equal(elapsedText(0), `${APPLYING_TEXT} · 0초`);
  assert.equal(elapsedText(75_400), "적용 중이에요 · 큰 시트는 1–2분 걸려요 · 75초");
  // the bad case: the general submit lock gave up after 45 s while the route waits up to 120 s for the work server
  assert.ok(SUBMIT_TIMEOUT_MS > 120_000 && SUBMIT_TIMEOUT_MS > REQUEST_TIMEOUT_MS);
});

function fakeTimer() {
  return { set: () => 1, clear: () => {} };
}

test("an answer is shown without a reload: applied, refused with the reason, or lost", async () => {
  const ok = await sendApprove({
    fetch: async () => new Response(JSON.stringify({ location: "/g/g1?area=guild&tab=ratio&notice=ratio-approved", notice: "분배 비율을 승인했어요." }), {
      status: 200,
      headers: { [LOCATION_HEADER]: "/g/g1?area=guild&tab=ratio&notice=ratio-approved" },
    }),
    url: "/g/g1/ratio",
    body: null,
    timer: fakeTimer(),
  });
  assert.deepEqual(ok, { kind: "done", location: "/g/g1?area=guild&tab=ratio&notice=ratio-approved", notice: "분배 비율을 승인했어요." });
  const refused = await sendApprove({
    fetch: async () => new Response('<main id="unavailable"><p>작업 서버에 연결하지 못했어요. 지금은 반영할 수 없어요.</p></main>', { status: 503 }),
    url: "/g/g1/ratio",
    body: null,
    timer: fakeTimer(),
  });
  assert.deepEqual(refused, { kind: "refused", message: "작업 서버에 연결하지 못했어요. 지금은 반영할 수 없어요." });
  const lost = await sendApprove({ fetch: async () => { throw Object.assign(new Error("x"), { name: "AbortError" }); }, url: "/g/g1/ratio", body: null, timer: fakeTimer() });
  assert.deepEqual(lost, { kind: "lost", timeout: true });
});

test("the default timer works with this-sensitive timers (the browser's 'Illegal invocation')", async () => {
  const realSet = globalThis.setTimeout;
  const realClear = globalThis.clearTimeout;
  // Like the browser: setTimeout/clearTimeout throw when called as a method of another object.
  globalThis.setTimeout = function strictSet(fn, ms) {
    if (this !== undefined && this !== globalThis) throw new TypeError("Illegal invocation");
    return realSet(fn, ms);
  };
  globalThis.clearTimeout = function strictClear(id) {
    if (this !== undefined && this !== globalThis) throw new TypeError("Illegal invocation");
    return realClear(id);
  };
  try {
    const out = await sendApprove({
      fetch: async () => new Response("{}", { status: 200, headers: { [LOCATION_HEADER]: "/g/g1?notice=ratio-approved" } }),
      url: "/g/g1/ratio",
      body: null,
    });
    assert.equal(out.kind, "done");
  } finally {
    globalThis.setTimeout = realSet;
    globalThis.clearTimeout = realClear;
  }
});

test("the state read decides, not the page the browser loaded", () => {
  // pressing on a waiting draft (id 5) with version 1 applied
  const watch = { draftId: "5", approvedVersion: 1 };
  assert.equal(stateOutcome({ ok: true, draft: null, approved_version: 2 }, watch), "applied");
  assert.equal(stateOutcome({ ok: true, draft: { id: "6", version: 3 }, approved_version: 1 }, watch), "applied");
  assert.equal(stateOutcome({ ok: true, draft: { id: "5", applied_on_server: true }, approved_version: 1 }, watch), "server_applied");
  assert.equal(stateOutcome({ ok: true, draft: { id: "5", applied_on_server: false }, approved_version: 1 }, watch), "waiting");
  // the usual press: the form makes the draft (no id yet)
  const fresh = { draftId: null, approvedVersion: 1 };
  assert.equal(stateOutcome({ ok: true, draft: null, approved_version: 1 }, fresh), "waiting", "nothing happened yet");
  assert.equal(stateOutcome({ ok: true, draft: { id: "7", applied_on_server: false }, approved_version: 1 }, fresh), "waiting");
  assert.equal(stateOutcome({ ok: true, draft: { id: "7", applied_on_server: true }, approved_version: 1 }, fresh), "server_applied");
  assert.equal(stateOutcome({ ok: true, draft: null, approved_version: 2 }, fresh), "applied");
  assert.equal(stateOutcome({ ok: true, draft: null, approved_version: 1 }, { draftId: null, approvedVersion: null }), "applied", "first version ever");
  assert.equal(stateOutcome(null, watch), "unknown");
});

test("the tab remembers a sent approval for a while; no storage is fine", () => {
  const box = new Map();
  const storage = { getItem: (k) => box.get(k) ?? null, setItem: (k, v) => box.set(k, v), removeItem: (k) => box.delete(k) };
  rememberSent(storage, 5, 1000);
  assert.equal(sentRecently(storage, 5, 2000), true);
  assert.equal(sentRecently(storage, 6, 2000), false);
  assert.equal(sentRecently(storage, 5, 1000 + 400_000), false);
  forgetSent(storage);
  assert.equal(sentRecently(storage, 5, 2000), false);
  const broken = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); }, removeItem: () => {} };
  rememberSent(broken, 5);
  assert.equal(sentRecently(broken, 5), false);
  assert.equal(sentRecently(null, 5), false);
});

test("a draft whose ratios the work server already has reads as applied on the server", () => {
  const draft = { id: 2, origin: "sheet", ratios: [{ key: "w1", pct: 60, adjustable: true }, { key: "w2", pct: 40, adjustable: true }, { key: "c1", pct: null, adjustable: false }] };
  const server = (w1, w2) => ({ ratios: [{ key: "w1", pct: w1 }, { key: "w2", pct: w2 }] });
  assert.equal(draftAppliedOnServer({ draft, sheetSource: "work_server", sheet_doc: server(60, 40) }), true);
  assert.equal(draftAppliedOnServer({ draft, sheetSource: "work_server", sheet_doc: server(50, 50) }), false);
  assert.equal(draftAppliedOnServer({ draft, sheetSource: "db_first_version", sheet_doc: server(60, 40) }), false, "no server read: never claimed");
  assert.equal(draftAppliedOnServer({ draft: { ...draft, origin: "template" }, sheetSource: "work_server", sheet_doc: server(60, 40) }), false);
  assert.equal(ratiosAlreadyApplied(server(60, 40), [{ key: "w1", pct: 60 }, { key: "w2", pct: 40 }]), true);
  assert.equal(ratiosAlreadyApplied(server(60, 40), []), false);
});

test("pressing again after a lost answer records the version without recalculating the sheet", async () => {
  const calls = [];
  const fetchImpl = async (url, init = {}) => {
    calls.push(`${init.method || "GET"} ${new URL(url).pathname}`);
    return new Response(JSON.stringify({ ratios: [{ key: "w1", pct: 60, adjustable: true }, { key: "w2", pct: 40, adjustable: true }] }), { status: 200 });
  };
  const out = await applyDraftOnServer({ guild: "g-zeus", actorId: "a", ratios: [{ key: "w1", pct: 60 }, { key: "w2", pct: 40 }], env: ENV, fetchImpl });
  assert.deepEqual(out, { ok: true, lifted: [], already: true });
  assert.deepEqual(calls, ["GET /policy/g-zeus"], "no second POST /policy/apply");
});

test("QA 2026-12-01 #4: after the server applied, the state read says so; after the operator's record the draft is gone", async () => {
  const store = createFixtureStore();
  await handleRatioPost({ store, guild: "g-zeus", role: "operator", actorId: "u-zeus-op", form: form({ action: "propose", pct_w1: "60", pct_w2: "40" }), backend: "fixture", env: {} });
  const read = await store.distributionPolicyRead({ guildId: "g-zeus", userId: "u-zeus-op" });
  const applied = async () => new Response(JSON.stringify({ ratios: [{ key: "w1", pct: 60, adjustable: true }, { key: "w2", pct: 40, adjustable: true }] }), { status: 200 });
  const before = async () => new Response(JSON.stringify({ ratios: [{ key: "w1", pct: 50, adjustable: true }, { key: "w2", pct: 50, adjustable: true }] }), { status: 200 });
  const waiting = await ratioState({ store, guild: "g-zeus", userId: "u-zeus-op", env: ENV, fetchImpl: before });
  assert.deepEqual(waiting.draft, { id: String(read.draft.id), version: read.draft.version, applied_on_server: false });
  const mid = await ratioState({ store, guild: "g-zeus", userId: "u-zeus-op", env: ENV, fetchImpl: applied });
  assert.equal(mid.draft.applied_on_server, true, "the bad case: the reloaded page showed 승인 대기 with the button");
  assert.equal(stateOutcome(mid, { draftId: read.draft.id, approvedVersion: 1 }), "server_applied");
  const out = await handleRatioPost({ store, guild: "g-zeus", role: "operator", actorId: "u-zeus-op", form: form({ action: "apply" }), backend: "postgres", env: ENV, fetchImpl: applied });
  assert.deepEqual(out, { ok: true });
  const after = await ratioState({ store, guild: "g-zeus", userId: "u-zeus-op", env: ENV, fetchImpl: applied });
  assert.equal(after.draft, null);
  assert.equal(stateOutcome(after, { draftId: read.draft.id, approvedVersion: 1 }), "applied");
});
