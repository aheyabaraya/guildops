import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "../data/fixture.js";
import { faceRead } from "../data/read.js";
import { handleRatioPost } from "./handle.js";

// POST /g/[guild]/ratio through its handler, on the fixture store. g-lords has no ratio version and no sheet policy
// (the QA walkthrough's situation); g-zeus has an approved synthetic sheet version.
const OFF = {}; // no work server configured
const LORDS = { op: "u-lords-op", ap: "u-lords-ap", mem: "u-lords-mem" };
const form = (entries) => new Map(Object.entries(entries));
const post = (store, guild, role, actorId, entries, extra = {}) =>
  handleRatioPost({ store, guild, role, actorId, form: form(entries), backend: "fixture", env: OFF, fetchImpl: failFetch, ...extra });
async function failFetch() {
  throw new Error("no network in this test");
}

test("bad case: a guild without sheet ratios can start a draft (template), and only the operator can", async () => {
  const store = createFixtureStore();
  assert.equal((await post(store, "g-lords", "approver", LORDS.ap, { action: "propose", ratio_method: "combat_power" })).kind, "denied");
  const out = await post(store, "g-lords", "operator", LORDS.op, { action: "propose", ratio_method: "combat_power", note: "합성 메모" });
  assert.deepEqual(out, { ok: true });
  const read = await store.distributionPolicyRead({ guildId: "g-lords", userId: LORDS.op });
  assert.equal(read.draft.origin, "template");
  assert.equal(read.draft.method, "combat_power");
  assert.equal(read.draft.note, "합성 메모");
  assert.equal(read.approved, null, "nothing applied before approval");
  const again = await post(store, "g-lords", "operator", LORDS.op, { action: "propose", ratio_method: "equal_split" });
  assert.equal(again.kind, "bad");
  assert.match(again.message, /이미 검토 중인 초안/);
});

test("bad case: weights that do not sum to 100 are refused, and nothing is stored", async () => {
  const store = createFixtureStore();
  const lords = await post(store, "g-lords", "operator", LORDS.op, { action: "propose", ratio_method: "sheet_formula", pct_w1: "60", pct_w2: "30" });
  assert.equal(lords.kind, "bad");
  assert.match(lords.message, /90%/);
  const zeus = await post(store, "g-zeus", "operator", "u-zeus-op", { action: "propose", pct_w1: "49", pct_w2: "50" });
  assert.equal(zeus.kind, "bad");
  assert.match(zeus.message, /99%/);
  // The store refuses the same on its own (a request that skips the form check).
  await assert.rejects(store.proposeRatioDraft({ guildId: "g-lords", actorId: LORDS.op, method: "sheet_formula", ratios: [{ key: "w1", pct: 60 }, { key: "w2", pct: 30 }] }), { code: "pct_not_100" });
  await assert.rejects(store.proposeRatioDraft({ guildId: "g-lords", actorId: LORDS.op, method: "equal_split", ratios: [{ key: "w1", pct: 100 }] }), { code: "not_adjustable" });
  await assert.rejects(store.proposeRatioDraft({ guildId: "g-lords", actorId: LORDS.op, method: "custom", ratios: [] }), { code: "method_unknown" });
  await assert.rejects(store.proposeRatioDraft({ guildId: "g-zeus", actorId: "u-zeus-op", method: "equal_split", ratios: [{ key: "w1", pct: 60 }, { key: "w2", pct: 40 }] }), { code: "method_fixed_by_sheet" });
  assert.equal((await store.distributionPolicyRead({ guildId: "g-lords", userId: LORDS.op })).draft, null);
  assert.equal((await store.distributionPolicyRead({ guildId: "g-zeus", userId: "u-zeus-op" })).draft, null);
});

test("bad case: the author cannot approve their own draft; a different approver must", async () => {
  const store = createFixtureStore();
  await post(store, "g-lords", "operator", LORDS.op, { action: "propose", ratio_method: "sheet_formula", pct_w1: "70", pct_w2: "30" });
  // The author (operator) asking to approve is denied.
  assert.equal((await post(store, "g-lords", "operator", LORDS.op, { action: "approve" })).kind, "denied");
  // An approver who made the draft is refused as well.
  const draft = store.state.ratioVersions.find((row) => row.guildId === "g-lords" && row.status === "draft");
  draft.createdBy = LORDS.ap;
  const own = await post(store, "g-lords", "approver", LORDS.ap, { action: "approve" });
  assert.equal(own.kind, "bad");
  assert.match(own.message, /초안을 만든 사람은 승인할 수 없어요/);
  await assert.rejects(store.approveDistributionVersion({ guildId: "g-lords", actorId: LORDS.ap, policyId: draft.id }), { code: "approver_must_differ" });
  assert.equal((await store.distributionPolicyRead({ guildId: "g-lords", userId: LORDS.mem })).approved, null);
});

test("draft -> a different approver approves -> the next reward draft starts from the approved method", async () => {
  const store = createFixtureStore();
  const before = await faceRead({ store, guild: "g-lords", area: "raid", period: "7d", roleHint: "operator" });
  assert.equal(before.payload.staff.split_method_default, "equal_split");
  await post(store, "g-lords", "operator", LORDS.op, { action: "propose", ratio_method: "combat_power" });
  // A template draft has no policy file on the work server; even off the fixture backend it is approved without it.
  const approved = await post(store, "g-lords", "approver", LORDS.ap, { action: "approve" }, { backend: "postgres" });
  assert.deepEqual(approved, { ok: true });
  const after = await faceRead({ store, guild: "g-lords", area: "raid", period: "7d", roleHint: "operator" });
  assert.equal(after.payload.staff.split_method_default, "combat_power");
  const read = await store.distributionPolicyRead({ guildId: "g-lords", userId: LORDS.mem });
  assert.equal(read.approved.method, "combat_power");
  assert.equal(read.approved.origin, "template");
  assert.equal(read.basis, "template");
});

test("an approved template weights version keeps its weights as params for the next draft", async () => {
  const store = createFixtureStore();
  await post(store, "g-lords", "operator", LORDS.op, { action: "propose", ratio_method: "sheet_formula", pct_w1: "70", pct_w2: "30" });
  await post(store, "g-lords", "approver", LORDS.ap, { action: "approve" });
  const read = await store.distributionPolicyRead({ guildId: "g-lords", userId: LORDS.op });
  assert.deepEqual(read.split_default, { method: "sheet_formula", params: { w_participation: 0.7, w_power: 0.3 } });
  assert.deepEqual(read.approved.ratios.map((r) => [r.key, r.pct]), [["w1", 70], ["w2", 30]]);
});

test("a sheet draft is applied on the work server before the approval is recorded; a refusal records nothing", async () => {
  const store = createFixtureStore();
  await post(store, "g-zeus", "operator", "u-zeus-op", { action: "propose", pct_w1: "60", pct_w2: "40" });
  const calls = [];
  const env = { GUILDOPS_JOB_URL: "http://127.0.0.1:8790", GUILDOPS_JOB_TOKEN: "test-token-not-real" };
  const refusing = async (url, init) => {
    calls.push(url);
    if (url.endsWith("/policy/g-zeus")) return new Response(JSON.stringify({ ratios: [] }), { status: 200 });
    return new Response(JSON.stringify({ detail: "no_calc_store" }), { status: 404 });
  };
  const out = await post(store, "g-zeus", "approver", "u-zeus-ap", { action: "approve" }, { backend: "postgres", env, fetchImpl: refusing });
  assert.equal(out.kind, "refusal");
  assert.ok(calls.some((url) => url.endsWith("/policy/apply")));
  assert.equal((await store.distributionPolicyRead({ guildId: "g-zeus", userId: "u-zeus-op" })).approved.version, 1, "not recorded");
});

test("a first sheet draft starts from the work server's sheet values, read on the server", async () => {
  const store = createFixtureStore();
  const env = { GUILDOPS_JOB_URL: "http://127.0.0.1:8790", GUILDOPS_JOB_TOKEN: "test-token-not-real" };
  const policy = {
    method: "sheet_formula",
    params: { w_power: 0.5, w_participation: 0.5 },
    ratios: [
      { key: "w1", role: "power", group: "weights", label: "합성 전투력 비율", value: 0.5, pct: 50, adjustable: true, source: { kind: "input_cell", tab_index: 1, cell: "B2" } },
      { key: "w2", role: "participation", group: "weights", label: "합성 참여 비율", value: 0.5, pct: 50, adjustable: true, source: { kind: "input_cell", tab_index: 1, cell: "B3" } },
    ],
  };
  const fetchImpl = async () => new Response(JSON.stringify(policy), { status: 200 });
  const out = await post(store, "g-lords", "operator", LORDS.op, { action: "propose", pct_w1: "60", pct_w2: "40", ratio_method: "equal_split" }, { env, fetchImpl });
  assert.deepEqual(out, { ok: true }, "a sheet guild's method field is ignored; the sheet decides the method");
  const read = await store.distributionPolicyRead({ guildId: "g-lords", userId: LORDS.op });
  assert.equal(read.draft.origin, "sheet");
  assert.deepEqual(read.draft.ratios.map((r) => [r.key, r.pct]), [["w1", 60], ["w2", 40]]);
  assert.deepEqual(read.sheet_default.ratios.map((r) => [r.key, r.pct]), [["w1", 50], ["w2", 50]], "the sheet's own values stay the default");
});
