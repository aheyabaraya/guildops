// QA 2026-11-30 (F2): a reward written before its roster never reached the approver.
// The adopted flow, through the shipped fixture store and the fixture face_read:
//   operator reward (no one checked) -> roster save makes the draft -> roster confirm -> 반영 대기 of a different
//   approver (not the author) -> approve -> ledger -> member's share.
// The Postgres side of the same rule (040) is product/service/test_v07_reward_roster_remote.py.
import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "./data/fixture.js";
import { buildFixtureFaceRead } from "./data/face-read-fixture.js";
import { extrasFromStaff } from "./data/staff.js";
import { raidStateLabel } from "./display.js";
import { rewardWithoutRoster } from "./reward-terms.js";

const GUILD = "g-zeus";
const OP = "u-zeus-op";
const AP = "u-zeus-ap";
const PEOPLE = ["c-alpha", "c-bravo", "c-charlie"];

process.env.GUILDOPS_FACE_DEV_ROLE = "1";

async function rewardWithNoOne(store, { method = "equal_split", sale = "90", boss = "합성 대기 보상" } = {}) {
  return store.recordAttendance({
    guildId: GUILD,
    actorId: OP,
    boss,
    contentKind: "boss",
    participants: [],
    saleMinor: sale,
    splitMethod: method,
  });
}

async function queueFor(store, role) {
  const { payload } = await buildFixtureFaceRead(store, { guild: GUILD, roleHint: role, area: "home" });
  const extras = await extrasFromStaff(payload, { store: { name: "fixture-read" }, guild: GUILD });
  return extras.pendingRuns || [];
}

test("a reward with no one checked makes no draft, keeps its terms, and is not 'calculated'", async () => {
  const store = createFixtureStore();
  const runsBefore = store.state.runs.length;
  const out = await rewardWithNoOne(store);
  assert.equal(out.awaitsRoster, true);
  assert.equal(out.runId, undefined);
  assert.equal(store.state.runs.length, runsBefore, "no 0-person draft");
  const event = store.state.attendance.find((row) => row.id === out.eventId);
  assert.deepEqual(event.rewardTerms, { method: "equal_split", budget_minor: 90 });
  // A record with no run is "분배 전" on 내 현황, never "승인 대기" (nothing waits for an approver).
  assert.equal(raidStateLabel("pending").text, "분배 전");
  assert.notEqual(raidStateLabel("pending").status, "승인 대기");
  assert.equal(raidStateLabel("calculated").status, "승인 대기");
});

test("confirming a reward's empty roster is refused; nothing is locked", async () => {
  const store = createFixtureStore();
  const { eventId } = await rewardWithNoOne(store);
  await assert.rejects(store.confirmRoster({ guildId: GUILD, actorId: OP, eventId }), /reward_awaits_roster/);
  assert.equal(store.state.attendance.find((row) => row.id === eventId).rosterStatus, "draft");
});

test("roster save -> draft from the terms -> confirm -> other approver's queue -> approve -> ledger", async () => {
  const store = createFixtureStore();
  const { eventId } = await rewardWithNoOne(store);
  const saved = await store.setRoster({ guildId: GUILD, actorId: OP, eventId, characterIds: PEOPLE });
  assert.equal(saved.fromTerms, true);
  assert.equal(saved.recalculated, 1);
  const runs = store.state.runs.filter((row) => row.eventId === eventId);
  assert.equal(runs.length, 1);
  const run = runs[0];
  assert.equal(run.status, "draft");
  assert.equal(run.budget, 90);
  assert.deepEqual(
    run.lines.filter((l) => l.kind === "credit").map((l) => [l.characterId, l.amount]),
    PEOPLE.map((id) => [id, 30]),
  );

  // Before confirm: in the approver's queue, marked 명단 확정 전 (not approvable).
  let queue = await queueFor(store, "approver");
  let item = queue.find((row) => row.runId === run.id);
  assert.ok(item, "the draft is in 반영 대기");
  assert.equal(item.rosterStatus, "draft");
  assert.equal(item.boss, "합성 대기 보상", "the desk names the record (not a fixed 침공)");
  assert.equal(item.totalMinor, 90);
  await assert.rejects(store.approveAndPost({ guildId: GUILD, actorId: AP, runId: run.id }), /roster_not_confirmed/);

  await store.confirmRoster({ guildId: GUILD, actorId: OP, eventId });
  queue = await queueFor(store, "approver");
  item = queue.find((row) => row.runId === run.id);
  assert.equal(item.rosterStatus, "confirmed");
  assert.equal(item.createdBy, "other", "the approver did not write it");
  const authorView = (await queueFor(store, "operator")).find((row) => row.runId === run.id);
  assert.equal(authorView.createdBy, "me", "the operator sees it as their own draft");

  // The author cannot approve their own draft; nothing reaches the ledger.
  const ledgerBefore = store.state.ledger.length;
  await assert.rejects(store.approveAndPost({ guildId: GUILD, actorId: OP, runId: run.id }), /approver_must_differ/);
  assert.equal(store.state.ledger.length, ledgerBefore);
  assert.equal(run.status, "draft");

  const posted = await store.approveAndPost({ guildId: GUILD, actorId: AP, runId: run.id, idemKey: run.id });
  assert.equal(posted.ok, true);
  const mine = store.state.ledger.filter((row) => row.runId === run.id && row.characterId === "c-alpha");
  assert.deepEqual(
    mine.map((row) => row.amount),
    [30],
  );
  assert.equal((await queueFor(store, "approver")).some((row) => row.runId === run.id), false, "posted leaves the queue");
});

test("a rejected draft leaves 반영 대기 (same rows as SQL face_read)", async () => {
  const store = createFixtureStore();
  const { eventId } = await rewardWithNoOne(store, { boss: "합성 반려" });
  await store.setRoster({ guildId: GUILD, actorId: OP, eventId, characterIds: ["c-alpha"] });
  await store.confirmRoster({ guildId: GUILD, actorId: OP, eventId });
  const run = store.state.runs.find((row) => row.eventId === eventId);
  await store.rejectDraft({ guildId: GUILD, actorId: AP, runId: run.id, reason: "합성 이유" });
  assert.equal((await queueFor(store, "approver")).some((row) => row.runId === run.id), false);
});

test("custom percent and sheet formula with no one checked make nothing and say so", async () => {
  for (const method of ["custom", "sheet_formula"]) {
    const store = createFixtureStore();
    const runsBefore = store.state.runs.length;
    const out = await rewardWithNoOne(store, { method });
    assert.equal(out.noDraft, "needs_participants", method);
    assert.equal(out.awaitsRoster, undefined, method);
    assert.equal(store.state.runs.length, runsBefore, method);
    assert.equal(store.state.attendance.find((row) => row.id === out.eventId).rewardTerms, undefined, method);
  }
  // A roster-only record (no sale) is still just a roster.
  assert.deepEqual(rewardWithoutRoster({ participants: [], onlyRoster: true, splitMethod: "equal_split" }).result, {});
});

test("a manual candidate joins the guild roster only; the record's attendance does not change", async () => {
  const store = createFixtureStore();
  const { eventId } = await rewardWithNoOne(store, { boss: "합성 후보" });
  const { id } = await store.proposeCandidate({ guildId: GUILD, actorId: OP, name: "synthetic-zeus-echo", source: "manual" });
  const decided = await store.decideCandidate({ guildId: GUILD, actorId: OP, candidateId: id, approve: true });
  assert.equal(decided.addedToEvent, false, "the route says 길드 명단 only (candidate-approved), not the record");
  assert.deepEqual(store.state.attendance.find((row) => row.id === eventId).participants, []);
  assert.equal(store.state.runs.some((row) => row.eventId === eventId), false);
});

test("a candidate read on the record joins its attendance, and the waiting reward becomes a draft", async () => {
  const store = createFixtureStore();
  const { eventId } = await rewardWithNoOne(store, { boss: "합성 사진 후보" });
  const { id } = await store.proposeCandidate({
    guildId: GUILD,
    actorId: OP,
    name: "synthetic-zeus-foxtrot",
    source: "screenshot",
    eventId,
  });
  const decided = await store.decideCandidate({ guildId: GUILD, actorId: OP, candidateId: id, approve: true });
  assert.equal(decided.addedToEvent, true);
  const run = store.state.runs.find((row) => row.eventId === eventId);
  assert.ok(run, "the reward's draft was made with the new member");
  assert.equal(run.lines.filter((l) => l.kind === "credit").length, 1);
});
