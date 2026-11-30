import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "./fixture.js";

const OP = "u-zeus-op";
const AP = "u-zeus-ap";
const MEM = "u-zeus-mem";
const LOWER = [{ key: "w1", pct: 60 }, { key: "w2", pct: 40 }];

test("the seeded synthetic version is approved, with w1 and w2 at 50 and one formula literal", async () => {
  const store = createFixtureStore();
  const read = await store.distributionPolicyRead({ guildId: "g-zeus", userId: OP });
  assert.equal(read.approved.version, 1);
  assert.equal(read.approved.ratios.filter((r) => r.adjustable).length, 2);
  assert.equal(read.approved.ratios.find((r) => r.key === "c1").pct, null);
});

test("only the operator proposes; a member is refused", async () => {
  const store = createFixtureStore();
  await assert.rejects(store.proposeDistributionVersion({ guildId: "g-zeus", actorId: MEM, note: "", ratios: LOWER }), { code: "not_operator" });
});

test("a bad case: 99% is refused with pct_not_100, a fixed row cannot move, 150% is refused", async () => {
  const store = createFixtureStore();
  await assert.rejects(store.proposeDistributionVersion({ guildId: "g-zeus", actorId: OP, note: "", ratios: [{ key: "w1", pct: 49 }, { key: "w2", pct: 50 }] }), { code: "pct_not_100" });
  await assert.rejects(store.proposeDistributionVersion({ guildId: "g-zeus", actorId: OP, note: "", ratios: [{ key: "c1", pct: 10 }] }), { code: "not_adjustable" });
  await assert.rejects(store.proposeDistributionVersion({ guildId: "g-zeus", actorId: OP, note: "", ratios: [{ key: "w1", pct: 150 }] }), { code: "bad_percent" });
  const read = await store.distributionPolicyRead({ guildId: "g-zeus", userId: OP });
  assert.equal(read.draft, null, "nothing stored after a refusal");
});

test("one draft at a time; the approved version changes only after a different approver approves", async () => {
  const store = createFixtureStore();
  const { id } = await store.proposeDistributionVersion({ guildId: "g-zeus", actorId: OP, note: "", ratios: LOWER });
  await assert.rejects(store.proposeDistributionVersion({ guildId: "g-zeus", actorId: OP, note: "", ratios: LOWER }), { code: "draft_exists" });
  await assert.rejects(store.approveDistributionVersion({ guildId: "g-zeus", actorId: OP, policyId: id }), { code: "not_approver" });
  assert.equal((await store.distributionPolicyRead({ guildId: "g-zeus", userId: MEM })).approved.version, 1, "not applied before approval");
  await store.approveDistributionVersion({ guildId: "g-zeus", actorId: AP, policyId: id });
  const after = await store.distributionPolicyRead({ guildId: "g-zeus", userId: MEM });
  assert.equal(after.approved.version, 2);
  assert.equal(after.approved.ratios.find((r) => r.key === "w1").pct, 60);
});

test("members read the approved version without source cells; staff see sources, the draft and history", async () => {
  const store = createFixtureStore();
  const { id } = await store.proposeDistributionVersion({ guildId: "g-zeus", actorId: OP, note: "", ratios: LOWER });
  const member = await store.distributionPolicyRead({ guildId: "g-zeus", userId: MEM });
  assert.equal(member.draft, null);
  assert.equal(member.history, null);
  assert.equal(member.approved.ratios.every((r) => !("source" in r)), true);
  const staff = await store.distributionPolicyRead({ guildId: "g-zeus", userId: OP });
  assert.ok(staff.draft && staff.draft.id === id);
  assert.ok(staff.approved.ratios.some((r) => r.source));
  assert.equal(staff.history.length, 2);
});

test("an approval supersedes the old version and keeps it in history", async () => {
  const store = createFixtureStore();
  const { id } = await store.proposeDistributionVersion({ guildId: "g-zeus", actorId: OP, note: "", ratios: LOWER });
  await store.approveDistributionVersion({ guildId: "g-zeus", actorId: AP, policyId: id });
  const staff = await store.distributionPolicyRead({ guildId: "g-zeus", userId: OP });
  assert.deepEqual(staff.history.map((row) => row.status), ["approved", "superseded"]);
});

test("a member cannot approve, and the sheet default reaches staff only", async () => {
  const store = createFixtureStore();
  const { id } = await store.proposeDistributionVersion({ guildId: "g-zeus", actorId: OP, note: "", ratios: LOWER });
  await assert.rejects(store.approveDistributionVersion({ guildId: "g-zeus", actorId: MEM, policyId: id }), { code: "not_approver" });
  const staff = await store.distributionPolicyRead({ guildId: "g-zeus", userId: OP });
  assert.equal(staff.sheet_default.version, 1);
  assert.equal(staff.sheet_default.ratios.find((r) => r.key === "w1").pct, 50);
  const member = await store.distributionPolicyRead({ guildId: "g-zeus", userId: MEM });
  assert.equal(member.sheet_default, null);
});

test("the Postgres ratio store names the SQL refusal code that asUser leaves generic", async () => {
  const { ratioCodeOf } = await import("./ratio-postgres.js");
  const wrapped = Object.assign(new Error("v07_query_failed"), { cause: new Error("method_fixed_by_sheet") });
  assert.equal(ratioCodeOf(wrapped), "method_fixed_by_sheet");
  assert.equal(ratioCodeOf(Object.assign(new Error("v07_query_failed"), { cause: new Error("pct_not_100") })), "pct_not_100");
  assert.equal(ratioCodeOf(new Error("something else")), null);
});
