// G3 (SQL 043) on a real database through the release entry points: the ratio POST handler proposes 60/40, a
// different approver approves, the staff extras start the reward form on 참여·전투력 비율, recordAttendance makes the
// draft by the weights with ratio version 1, the roster is confirmed, another approver posts it, and the member's
// 정산 내역 says "참여 60 / 전투력 40, 비율 버전 1". An equal-split reward stays equal. Missing combat power makes no
// draft (never 0). Synthetic seed only (003: g-zeus, three synthetic characters). Expected amounts are worked out by
// hand from the inputs.
//
// Runs only when both are set (skipped otherwise, so `npm test` stays offline):
//   GUILDOPS_V07_LIVE_RATIO=1
//   GUILDOPS_DATABASE_URL   a throwaway local database with the v07 migrations 001-043 applied (product/db/v07/README.md)
// It deletes g-zeus's ratio versions, guild policy and power snapshots first, so it only belongs on a throwaway database.
// With ratio-draft.live.test.mjs in the same run, pass --test-concurrency=1: both reset the same synthetic guild.
// The DSN is the database owner (the reset deletes rows); the store still switches to guildops_app per query.
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { after, test } from "node:test";

import { handleRatioPost } from "../ratio/handle.js";
import { RATIO_METHOD, runBasisLabel, runIdsOf, withRunBasis } from "../ratio/reward.js";
import { createPostgresStore, getSql } from "./postgres.js";
import { hash } from "./session.js";
import { extrasFromStaff } from "./staff.js";

const LIVE = process.env.GUILDOPS_V07_LIVE_RATIO === "1";
const SKIP = LIVE ? false : "set GUILDOPS_V07_LIVE_RATIO=1 with a throwaway local database (see header)";
const GUILD = "g-zeus";
const GUILD_ID = "bbbbbbbb-0001-4000-8000-000000000001";
const OP = "cccccccc-0001-4000-8000-000000000001";
const AP = "cccccccc-0001-4000-8000-000000000002";
const MEM = "cccccccc-0001-4000-8000-000000000003";
const CHARS = ["dddddddd-0001-4000-8000-000000000001", "dddddddd-0001-4000-8000-000000000002", "dddddddd-0001-4000-8000-000000000003"];
const POWERS = [100, 200, 300];

const store = LIVE ? createPostgresStore() : null;
const sql = LIVE ? getSql() : null;
after(async () => {
  if (sql) await sql.end({ timeout: 5 });
});

const form = (entries) => new Map(Object.entries(entries));
const post = (role, actorId, entries) =>
  handleRatioPost({ store, guild: GUILD, role, actorId, form: form(entries), backend: "postgres", env: {}, fetchImpl: async () => { throw new Error("no work server"); } });

async function reset({ powers = POWERS } = {}) {
  const host = new URL(process.env.GUILDOPS_DATABASE_URL).hostname;
  assert.ok(["127.0.0.1", "localhost", "::1"].includes(host), "only a local throwaway database");
  await sql`delete from guildops_v07.distribution_policy_versions where guild_id = ${GUILD_ID}::uuid`;
  await sql`delete from guildops_v07.guild_policies where guild_id = ${GUILD_ID}::uuid`;
  await sql`delete from guildops_v07.combat_power_snapshots where guild_id = ${GUILD_ID}::uuid`;
  for (const [i, id] of CHARS.entries()) {
    if (powers[i] == null) continue;
    await sql`insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)
              values (${GUILD_ID}::uuid, ${id}::uuid, ${powers[i]}, now(), 'manual', ${OP}::uuid)`;
  }
  assert.deepEqual(await post("operator", OP, { action: "propose", ratio_method: "sheet_formula", pct_w1: "60", pct_w2: "40" }), { ok: true });
  assert.equal((await post("operator", OP, { action: "approve" })).kind, "denied", "the author cannot approve");
  assert.deepEqual(await post("approver", AP, { action: "approve" }), { ok: true });
}

async function faceReadAs(userId, area, tab) {
  const token = randomBytes(24).toString("hex");
  await sql`insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at) values (${userId}::uuid, ${hash(token)}, 'invite', now() + interval '1 hour')`;
  const rows = await sql.begin(async (tx) => {
    await tx`set local role guildops_app`;
    return tx`select guildops_v07.face_read(${hash(token)}, ${GUILD}, ${area}, ${tab}, '7d') as r`;
  });
  return typeof rows[0].r === "string" ? JSON.parse(rows[0].r) : rows[0].r;
}

async function linesOf(eventId) {
  const runs = await sql`select id, method, remainder_minor, params from guildops_v07.settlement_runs where event_id = ${eventId}::uuid`;
  const out = [];
  for (const run of runs) {
    const lines = await sql`select character_id, amount_minor, kind from guildops_v07.settlement_lines where run_id = ${run.id} order by kind, character_id`;
    out.push({
      run,
      credits: lines.filter((l) => l.kind === "credit").map((l) => [String(l.character_id), Number(l.amount_minor)]),
      remainder: lines.filter((l) => l.kind === "remainder").map((l) => [l.character_id, Number(l.amount_minor)]),
    });
  }
  return out;
}

test("approve 60/40 -> weighted draft with ratio version 1 -> approve -> ledger -> member share and label", { skip: SKIP }, async () => {
  await reset();
  const extras = await extrasFromStaff(await faceReadAs(OP, "raid", ""), { store, guild: GUILD, userId: OP });
  assert.deepEqual(extras.ratioWeights, { version: 1, participation: 60, power: 40 });
  assert.equal(extras.splitMethod, RATIO_METHOD);

  const made = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "합성 비율 보상", contentKind: "boss", participants: CHARS, saleMinor: "1000", splitMethod: extras.splitMethod });
  assert.equal(made.ratioVersion, 1);
  const [draft] = await linesOf(made.eventId);
  // By hand: 600 equally -> 200 each; 400 by 100:200:300 -> 66.67, 133.33, 200. Floors 266, 333, 400; 1 to the guild.
  assert.deepEqual(draft.credits, [[CHARS[0], 266], [CHARS[1], 333], [CHARS[2], 400]]);
  assert.deepEqual(draft.remainder, [[null, 1]], "the remainder is the guild's line");
  assert.equal(Number(draft.run.remainder_minor), 1);
  assert.equal(draft.run.params.source, "ratio");
  assert.equal(draft.run.params.ratio_version, 1);
  assert.deepEqual([draft.run.params.w_participation_pct, draft.run.params.w_power_pct], [60, 40]);

  // 반영 대기 for a different approver says the method and version.
  await store.confirmRoster({ guildId: GUILD, actorId: OP, eventId: made.eventId });
  const queue = await extrasFromStaff(await faceReadAs(AP, "approve", ""), { store, guild: GUILD, userId: AP });
  const queued = queue.pendingRuns.find((row) => String(row.runId) === String(draft.run.id));
  assert.equal(queued.basisLabel, "참여 60 / 전투력 40, 비율 버전 1");
  await assert.rejects(store.approveAndPost({ guildId: GUILD, actorId: OP, runId: String(draft.run.id) }));
  await store.approveAndPost({ guildId: GUILD, actorId: AP, runId: String(draft.run.id) });
  const ledger = await sql`select character_id, amount_minor, kind from guildops_v07.ledger_entries where run_id = ${draft.run.id}`;
  const share = (id) => ledger.filter((row) => String(row.character_id) === id).reduce((sum, row) => sum + Number(row.amount_minor), 0);
  assert.equal(share(CHARS[0]), 266);
  assert.equal(share(CHARS[2]), 400);

  // The member's 정산 내역 row for it says the method and version (the page applies the same labels).
  const memberBank = await faceReadAs(MEM, "bank", "split");
  const rows = withRunBasis(memberBank.data.rows, await store.runBases({ guildId: GUILD, userId: MEM, runIds: runIdsOf(memberBank.data.rows) }));
  assert.equal(rows.find((row) => row.id === String(draft.run.id)).note, "참여 60 / 전투력 40, 비율 버전 1");
});

test("an equal-split reward stays 엔빵 after 60/40 is approved", { skip: SKIP }, async () => {
  await reset();
  const made = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "합성 엔빵", contentKind: "boss", participants: CHARS, saleMinor: "1000", splitMethod: "equal_split" });
  const [draft] = await linesOf(made.eventId);
  assert.equal(draft.run.method, "equal_split");
  assert.deepEqual(draft.credits.map(([, amount]) => amount), [333, 333, 333]);
  assert.deepEqual(draft.remainder, [[null, 1]]);
  const [basis] = await store.runBases({ guildId: GUILD, userId: OP, runIds: [String(draft.run.id)] });
  assert.equal(runBasisLabel(basis), "엔빵");
});

test("missing combat power: no draft, never 0, the reward waits; power added -> roster save makes it", { skip: SKIP }, async () => {
  await reset({ powers: [100, null, 300] });
  const made = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "합성 전투력 없음", contentKind: "boss", participants: CHARS, saleMinor: "1000", splitMethod: RATIO_METHOD });
  assert.equal(made.runId, undefined);
  assert.equal(made.ratioUnresolved.reason, "missing_power");
  assert.deepEqual(made.ratioUnresolved.missing, ["synthetic-zeus-bravo"]);
  assert.deepEqual(await linesOf(made.eventId), [], "no draft with a 0 in its place");
  await assert.rejects(store.confirmRoster({ guildId: GUILD, actorId: OP, eventId: made.eventId }), { code: "reward_awaits_roster" });

  await sql`insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)
            values (${GUILD_ID}::uuid, ${CHARS[1]}::uuid, 200, now(), 'manual', ${OP}::uuid)`;
  const saved = await store.setRoster({ guildId: GUILD, actorId: OP, eventId: made.eventId, characterIds: CHARS });
  assert.equal(saved.fromTerms, true);
  const [draft] = await linesOf(made.eventId);
  assert.deepEqual(draft.credits.map(([, amount]) => amount), [266, 333, 400]);
  assert.equal(draft.run.params.ratio_version, 1);
});

test("참여·전투력 비율 without approved weights is refused and writes nothing", { skip: SKIP }, async () => {
  await reset();
  await sql`delete from guildops_v07.distribution_policy_versions where guild_id = ${GUILD_ID}::uuid`;
  const before = await sql`select count(*)::int as n from guildops_v07.events where guild_id = ${GUILD_ID}::uuid`;
  await assert.rejects(
    store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "합성", contentKind: "boss", participants: CHARS, saleMinor: "1000", splitMethod: RATIO_METHOD }),
    { code: "not_template_weights" },
  );
  const afterRows = await sql`select count(*)::int as n from guildops_v07.events where guild_id = ${GUILD_ID}::uuid`;
  assert.equal(afterRows[0].n, before[0].n);
});
