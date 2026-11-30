// QA 2026-11-30 run 4 (G3): an approved 참여 60% / 전투력 40% showed as "지금 적용 중" but the next reward draft was
// still 엔빵. Through the shipped fixture store, face_read and the staff extras:
//   operator proposes 60/40 -> a different approver approves -> the reward form starts on 참여·전투력 비율 ->
//   the draft splits by the weights and records ratio version 1 -> roster confirm -> other approver posts ->
//   ledger -> member share. An equal-split reward stays equal. A member without combat power makes no draft.
// Expected numbers are worked out by hand below from the inputs (budget, weights, powers), not by calling the split.
// The Postgres side (SQL 043) is product/service/test_v07_ratio_reward_remote.py and lib/data/ratio-reward.live.test.mjs.
import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "./data/fixture.js";
import { buildFixtureFaceRead } from "./data/face-read-fixture.js";
import { extrasFromStaff } from "./data/staff.js";
import { RATIO_METHOD, approvedWeights, runBasisLabel } from "./ratio/reward.js";

const GUILD = "g-zeus";
const OP = "u-zeus-op";
const AP = "u-zeus-ap";
const PEOPLE = ["c-alpha", "c-bravo", "c-charlie"]; // fixture powers 100, 200, 300

process.env.GUILDOPS_FACE_DEV_ROLE = "1";

// The guild has no sheet ratio here (the fixture's seeded sheet version is removed), so the draft is a template one.
async function approve6040(store) {
  store.state.ratioVersions = [];
  await store.proposeRatioDraft({ guildId: GUILD, actorId: OP, note: "합성", method: "sheet_formula", ratios: [{ key: "w1", pct: 60 }, { key: "w2", pct: 40 }] });
  const draft = (await store.distributionPolicyRead({ guildId: GUILD, userId: OP })).draft;
  await assert.rejects(store.approveDistributionVersion({ guildId: GUILD, actorId: OP, policyId: draft.id }), /not_approver/);
  await store.approveDistributionVersion({ guildId: GUILD, actorId: AP, policyId: draft.id });
}

async function staffExtras(store, role, userId) {
  const { payload } = await buildFixtureFaceRead(store, { guild: GUILD, roleHint: role, area: "home" });
  return extrasFromStaff(payload, { store, guild: GUILD, userId });
}

const credits = (run) => run.lines.filter((line) => line.kind === "credit").map((line) => [line.characterId, line.amount]);

test("an approved 60/40 is the reward form's default method and splits the new draft by the weights", async () => {
  const store = createFixtureStore();
  await approve6040(store);
  const extras = await staffExtras(store, "operator", OP);
  assert.deepEqual(extras.ratioWeights, { version: 1, participation: 60, power: 40 });
  assert.equal(extras.splitMethod, RATIO_METHOD, "the form starts on 참여·전투력 비율, not 엔빵 or the engine's 시트 공식");

  const out = await store.recordAttendance({
    guildId: GUILD, actorId: OP, boss: "합성 비율 보상", contentKind: "boss", participants: PEOPLE, saleMinor: "1000", splitMethod: extras.splitMethod,
  });
  assert.equal(out.ratioVersion, 1);
  const run = store.state.runs.find((row) => row.id === out.runId);
  // By hand: 60% of 1000 = 600 shared equally by 3 -> 200 each. 40% of 1000 = 400 by power 100:200:300 of 600 ->
  // 66.67, 133.33, 200. alpha 266.67 -> 266, bravo 333.33 -> 333, charlie 400 -> 400. 1000 - 999 = 1 to the guild.
  assert.deepEqual(credits(run), [["c-alpha", 266], ["c-bravo", 333], ["c-charlie", 400]]);
  assert.equal(run.remainder, 1);
  const remainderLine = run.lines.find((line) => line.kind === "remainder");
  assert.deepEqual([remainderLine.characterId, remainderLine.amount], [null, 1], "the remainder is the guild's line, not a member's");
  assert.notDeepEqual(credits(run).map(([, amount]) => amount), [333, 333, 333], "not 엔빵");
  // The draft records which ratio version and weights made it, and the screens say so.
  assert.deepEqual(run.params, { source: "ratio", ratio_version: 1, w_participation_pct: 60, w_power_pct: 40 });
  const [basis] = await store.runBases({ guildId: GUILD, userId: AP, runIds: [run.id] });
  assert.equal(runBasisLabel(basis), "참여 60 / 전투력 40, 비율 버전 1");

  // Confirm -> the approver's 반영 대기 names the method and version -> approve -> ledger -> member share.
  await store.confirmRoster({ guildId: GUILD, actorId: OP, eventId: out.eventId });
  const queued = (await staffExtras(store, "approver", AP)).pendingRuns.find((row) => row.runId === run.id);
  assert.equal(queued.basisLabel, "참여 60 / 전투력 40, 비율 버전 1");
  await assert.rejects(store.approveAndPost({ guildId: GUILD, actorId: OP, runId: run.id }), /approver_must_differ/);
  await store.approveAndPost({ guildId: GUILD, actorId: AP, runId: run.id, idemKey: run.id });
  const ledger = store.state.ledger.filter((row) => row.runId === run.id);
  assert.deepEqual(ledger.filter((row) => row.characterId === "c-alpha").map((row) => row.amount), [266]);
  assert.deepEqual(ledger.filter((row) => row.characterId === "c-charlie").map((row) => row.amount), [400]);
  assert.equal(ledger.filter((row) => row.characterId === null).reduce((sum, row) => sum + row.amount, 0), 1);
  // A member reads the posted run's basis too.
  const [memberBasis] = await store.runBases({ guildId: GUILD, userId: "u-zeus-mem", runIds: [run.id] });
  assert.equal(runBasisLabel(memberBasis), "참여 60 / 전투력 40, 비율 버전 1");
});

test("an equal-split reward stays equal after 60/40 is approved, and says 엔빵", async () => {
  const store = createFixtureStore();
  await approve6040(store);
  const out = await store.recordAttendance({
    guildId: GUILD, actorId: OP, boss: "합성 엔빵", contentKind: "boss", participants: PEOPLE, saleMinor: "1000", splitMethod: "equal_split",
  });
  const run = store.state.runs.find((row) => row.id === out.runId);
  // By hand: 1000 / 3 = 333 each, 1 to the guild.
  assert.deepEqual(credits(run), [["c-alpha", 333], ["c-bravo", 333], ["c-charlie", 333]]);
  assert.equal(run.remainder, 1);
  const [basis] = await store.runBases({ guildId: GUILD, userId: OP, runIds: [run.id] });
  assert.equal(runBasisLabel(basis), "엔빵");
});

test("missing combat power is never 0: no draft, the reward waits, the answer names who; power added -> draft", async () => {
  const store = createFixtureStore();
  await approve6040(store);
  delete store.state.powers["c-bravo"];
  const out = await store.recordAttendance({
    guildId: GUILD, actorId: OP, boss: "합성 전투력 없음", contentKind: "boss", participants: PEOPLE, saleMinor: "1000", splitMethod: RATIO_METHOD,
  });
  assert.equal(out.runId, undefined);
  assert.equal(out.ratioUnresolved.reason, "missing_power");
  assert.deepEqual(out.ratioUnresolved.missing, ["synthetic-bravo"]);
  assert.equal(store.state.runs.some((row) => row.eventId === out.eventId), false, "no draft with a 0 in its place");
  assert.deepEqual(store.state.attendance.find((row) => row.id === out.eventId).rewardTerms, { method: RATIO_METHOD, budget_minor: 1000 });
  await assert.rejects(store.confirmRoster({ guildId: GUILD, actorId: OP, eventId: out.eventId }), /reward_awaits_roster/);

  // Still missing: a roster save makes nothing and says so.
  const again = await store.setRoster({ guildId: GUILD, actorId: OP, eventId: out.eventId, characterIds: PEOPLE });
  assert.equal(again.ratioUnresolved.reason, "missing_power");
  assert.equal(again.fromTerms, false);

  await store.insertCombatPowerSnapshot({ guildId: GUILD, characterId: "c-bravo", value: 200, source: "manual", confirmedBy: OP });
  const saved = await store.setRoster({ guildId: GUILD, actorId: OP, eventId: out.eventId, characterIds: PEOPLE });
  assert.equal(saved.fromTerms, true);
  assert.equal(saved.ratioUnresolved, null);
  const run = store.state.runs.find((row) => row.eventId === out.eventId);
  assert.deepEqual(credits(run), [["c-alpha", 266], ["c-bravo", 333], ["c-charlie", 400]]);
  assert.equal(run.params.ratio_version, 1);
});

test("참여·전투력 비율 without approved weights is refused before anything is written", async () => {
  const store = createFixtureStore(); // seeded approved version is a sheet one, not template weights
  assert.equal(approvedWeights(await store.distributionPolicyRead({ guildId: GUILD, userId: OP })), null);
  const before = store.state.attendance.length;
  await assert.rejects(
    store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "합성", contentKind: "boss", participants: PEOPLE, saleMinor: "1000", splitMethod: RATIO_METHOD }),
    /not_template_weights/,
  );
  assert.equal(store.state.attendance.length, before);
  const extras = await staffExtras(store, "operator", OP);
  assert.equal(extras.ratioWeights, null);
  assert.notEqual(extras.splitMethod, RATIO_METHOD);
});

test("a ratio draft remade by a roster save takes the version approved now and records it", async () => {
  const store = createFixtureStore();
  await approve6040(store);
  const out = await store.recordAttendance({
    guildId: GUILD, actorId: OP, boss: "합성 재계산", contentKind: "boss", participants: PEOPLE.slice(0, 2), saleMinor: "900", splitMethod: RATIO_METHOD,
  });
  await store.proposeRatioDraft({ guildId: GUILD, actorId: OP, method: "sheet_formula", ratios: [{ key: "w1", pct: 100 }, { key: "w2", pct: 0 }] });
  const draft = (await store.distributionPolicyRead({ guildId: GUILD, userId: OP })).draft;
  await store.approveDistributionVersion({ guildId: GUILD, actorId: AP, policyId: draft.id });
  const saved = await store.setRoster({ guildId: GUILD, actorId: OP, eventId: out.eventId, characterIds: PEOPLE });
  assert.equal(saved.recalculated, 1);
  const run = store.state.runs.find((row) => row.eventId === out.eventId);
  // By hand: version 2 is 참여 100 / 전투력 0 -> 900 / 3 = 300 each, nothing left.
  assert.deepEqual(credits(run), [["c-alpha", 300], ["c-bravo", 300], ["c-charlie", 300]]);
  assert.deepEqual(run.params, { source: "ratio", ratio_version: 2, w_participation_pct: 100, w_power_pct: 0 });
});
