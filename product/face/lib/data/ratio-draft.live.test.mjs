// A ratio draft for a guild without sheet ratios, on a real database, through the release entry points
// (QA 2026-11-30): POST handler propose -> the author is refused -> a different approver approves -> the next reward
// draft's default method (face_read staff.split_method_default, what lib/data/read.js gives the page) is the approved one, and recordAttendance with that
// method splits by it. Synthetic seed only (003: g-zeus, three synthetic characters).
//
// Runs only when both are set (skipped otherwise, so `npm test` stays offline):
//   GUILDOPS_V07_LIVE_RATIO=1
//   GUILDOPS_DATABASE_URL   a throwaway local database with the v07 migrations 001-043 applied (product/db/v07/README.md)
// The work server is not used (a template draft has no policy file there). The test deletes g-zeus's ratio versions,
// guild policy and power snapshots first, so it only belongs on a throwaway database.
import assert from "node:assert/strict";
import { after, test } from "node:test";

import { handleRatioPost } from "../ratio/handle.js";
import { createPostgresStore, getSql } from "./postgres.js";
import { hash } from "./session.js";
import { randomBytes } from "node:crypto";

const LIVE = process.env.GUILDOPS_V07_LIVE_RATIO === "1";
const SKIP = LIVE ? false : "set GUILDOPS_V07_LIVE_RATIO=1 with a throwaway local database (see header)";
const GUILD = "g-zeus";
const GUILD_ID = "bbbbbbbb-0001-4000-8000-000000000001";
const OP = "cccccccc-0001-4000-8000-000000000001";
const AP = "cccccccc-0001-4000-8000-000000000002";
const MEM = "cccccccc-0001-4000-8000-000000000003";
const CHARS = ["dddddddd-0001-4000-8000-000000000001", "dddddddd-0001-4000-8000-000000000002", "dddddddd-0001-4000-8000-000000000003"];
const POWERS = [100, 200, 700];
const NO_SERVER = {};

const store = LIVE ? createPostgresStore() : null;
const sql = LIVE ? getSql() : null;
after(async () => {
  if (sql) await sql.end({ timeout: 5 });
});

const form = (entries) => new Map(Object.entries(entries));
const post = (role, actorId, entries) =>
  handleRatioPost({ store, guild: GUILD, role, actorId, form: form(entries), backend: "postgres", env: NO_SERVER, fetchImpl: async () => { throw new Error("no work server"); } });

async function reset() {
  const host = new URL(process.env.GUILDOPS_DATABASE_URL).hostname;
  assert.ok(["127.0.0.1", "localhost", "::1"].includes(host), "only a local throwaway database");
  await sql`delete from guildops_v07.distribution_policy_versions where guild_id = ${GUILD_ID}::uuid`;
  await sql`delete from guildops_v07.guild_policies where guild_id = ${GUILD_ID}::uuid`;
  await sql`delete from guildops_v07.combat_power_snapshots where guild_id = ${GUILD_ID}::uuid`;
  for (const [i, id] of CHARS.entries()) {
    await sql`insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)
              values (${GUILD_ID}::uuid, ${id}::uuid, ${POWERS[i]}, now(), 'manual', ${OP}::uuid)`;
  }
}

async function rewardDefault() {
  // A synthetic session row (the throwaway database only), so face_read answers as the operator.
  const token = randomBytes(24).toString("hex");
  await sql`insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at) values (${OP}::uuid, ${hash(token)}, 'invite', now() + interval '1 hour')`;
  // face_read is what the page reads (lib/data/read.js); the app role, as the app's login would have.
  const rows = await sql.begin(async (tx) => {
    await tx`set local role guildops_app`;
    return tx`select guildops_v07.face_read(${hash(token)}, ${GUILD}, 'raid', '', '7d') as r`;
  });
  const payload = typeof rows[0].r === "string" ? JSON.parse(rows[0].r) : rows[0].r;
  return payload.staff?.split_method_default;
}

test("draft -> author refused -> other approver -> the next reward draft uses the approved method", { skip: SKIP }, async () => {
  await reset();
  assert.equal(await rewardDefault(), "equal_split");
  // Bad: weights not summing to 100, and a ratio on a method without one.
  const off = await post("operator", OP, { action: "propose", ratio_method: "sheet_formula", pct_w1: "60", pct_w2: "30" });
  assert.equal(off.kind, "bad");
  await assert.rejects(store.proposeRatioDraft({ guildId: GUILD, actorId: OP, method: "sheet_formula", ratios: [{ key: "w1", pct: 60 }, { key: "w2", pct: 30 }] }), { code: "pct_not_100" });
  await assert.rejects(store.proposeRatioDraft({ guildId: GUILD, actorId: OP, method: "equal_split", ratios: [{ key: "w1", pct: 100 }] }), { code: "not_adjustable" });

  assert.deepEqual(await post("operator", OP, { action: "propose", ratio_method: "combat_power", note: "합성 메모" }), { ok: true });
  const read = await store.distributionPolicyRead({ guildId: GUILD, userId: OP });
  assert.equal(read.basis, "none");
  assert.equal(read.draft.origin, "template");
  assert.equal(read.draft.method, "combat_power");
  // Bad: the author cannot approve (role), and the store refuses the author too.
  assert.equal((await post("operator", OP, { action: "approve" })).kind, "denied");
  await assert.rejects(store.approveDistributionVersion({ guildId: GUILD, actorId: OP, policyId: read.draft.id }), { code: "not_approver" });
  assert.equal(await rewardDefault(), "equal_split", "nothing changes before approval");

  assert.deepEqual(await post("approver", AP, { action: "approve" }), { ok: true });
  const member = await store.distributionPolicyRead({ guildId: GUILD, userId: MEM });
  assert.equal(member.approved.method, "combat_power");
  assert.equal(member.draft, null);

  // The next reward draft starts from the approved method, and splits by it.
  const method = await rewardDefault();
  assert.equal(method, "combat_power");
  const made = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "합성 보스", contentKind: "boss", participants: CHARS, saleMinor: "1000", splitMethod: method });
  const runs = await sql`select r.id, r.method, r.remainder_minor from guildops_v07.settlement_runs r where r.event_id = ${made.eventId}::uuid`;
  assert.equal(runs.length, 1);
  assert.equal(runs[0].method, "combat_power");
  const lines = await sql`select character_id, amount_minor from guildops_v07.settlement_lines where run_id = ${runs[0].id} and kind = 'credit' order by amount_minor`;
  assert.deepEqual(lines.map((l) => Number(l.amount_minor)), [100, 200, 700]);
});

test("approved template weights: split_template_weights gives the participation/power shares of the pot (043)", { skip: SKIP }, async () => {
  await reset();
  assert.deepEqual(await post("operator", OP, { action: "propose", ratio_method: "sheet_formula", pct_w1: "70", pct_w2: "30" }), { ok: true });
  assert.deepEqual(await post("approver", AP, { action: "approve" }), { ok: true });
  assert.equal(await rewardDefault(), "sheet_formula");
  const made = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "합성 보스", contentKind: "boss", participants: CHARS, saleMinor: "", rosterOnly: true });
  const shares = await sql.begin(async (tx) => {
    await tx`set local role guildops_app`;
    await tx`select set_config('app.user_id', ${OP}, true)`;
    return tx`select member_id, member_share, guild_remainder from guildops_v07.split_template_weights(${GUILD}, ${made.eventId}::uuid, 1000)`;
  });
  const byId = Object.fromEntries(shares.map((row) => [row.member_id, Number(row.member_share)]));
  // 043: shares of the pot. 70% of 1000 = 700 equally by 3 -> 233.33 each; 30% = 300 by power 100:200:700 of 1000
  // -> 30, 60, 210. Floors 263, 293, 443; 1000 - 999 = 1 guild residue.
  assert.deepEqual(byId, { [CHARS[0]]: 263, [CHARS[1]]: 293, [CHARS[2]]: 443 });
  assert.equal(Number(shares[0].guild_remainder), 1);
});
