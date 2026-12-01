// The derived-total flow on a real database, through the release entry points:
//   record (sale total + scores) -> draft -> other approver's approval (lift, then apply, then the store) ->
//   ledger -> personal bank -> member CSV, with the cut before and after its approval, a reject that restores,
//   and bad cases. Every amount is checked against the engine's answer and against the hand-worked number.
//
// Runs only when all of these are set (skipped otherwise, so `npm test` stays offline):
//   GUILDOPS_V07_LIVE_FLOW=1
//   GUILDOPS_DATABASE_URL       a local database with the v07 migrations and examples/db/derived-flow/seed.sql applied
//   GUILDOPS_JOB_URL            the work server, serving the ratio case's work folder (ax-agent/pipeline/ratio_cases.py,
//                               lordsnine_total_like, guild synth-lordsnine_total_like)
//   GUILDOPS_JOB_TOKEN          that server's token (passed in the environment, never printed or committed)
import assert from "node:assert/strict";
import { after, test } from "node:test";

import { applyDraftOnServer } from "../ratio/approve.js";
import { createPostgresStore, getSql } from "./postgres.js";

const LIVE = process.env.GUILDOPS_V07_LIVE_FLOW === "1";
const SKIP = LIVE ? false : "set GUILDOPS_V07_LIVE_FLOW=1 with a database, a work server and the derived-flow seed (see header)";
const GUILD = "synth-lordsnine_total_like";
const GUILD_ID = "bbbbbbbb-0007-4000-8000-000000000001";
const OP = "cccccccc-0001-4000-8000-000000000001";
const AP = "cccccccc-0001-4000-8000-000000000002";
const MEM = "cccccccc-0001-4000-8000-000000000003";
const ROSTER = [1, 2, 3, 4, 5].map((n) => `합성인물${n}`);
const IDS = [1, 2].map((n) => `dddddddd-0007-4000-8000-00000000000${n}`);
const VALUES = { "value:합성인물1": "3", "value:합성인물2": "5" };
const TOTAL = "800";

const store = LIVE ? createPostgresStore() : null;

// Close the pool when the file is done, so the test process can exit by itself.
after(async () => {
  if (sql) await sql.end({ timeout: 5 });
});
const sql = LIVE ? getSql() : null;
const base = () => String(process.env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
const token = () => String(process.env.GUILDOPS_JOB_TOKEN || "");

async function engine(record) {
  const res = await fetch(`${base()}/records/calc`, {
    method: "POST",
    headers: { "content-type": "application/json", "x-job-token": token() },
    body: JSON.stringify({ guild: GUILD, record, roster: ROSTER, actor: "synthetic-operator" }),
  });
  return { status: res.status, body: await res.json() };
}
// The engine's remainder is against the pool it shares out (a row group's budget is the sum of its lines), so the
// guild's share is the sale total less the pool: the cut.
const guildCutOf = (body) => body.derived.total - body.derived.pool;
const recordOf = (extra = {}) => ({ group: "g1", total: 800, "value:합성인물1": 3, "value:합성인물2": 5, ...extra });
// The engine answers with the shares only (the guild remainder is its own field).
const creditsOf = (lines) => lines.map((l) => [l.name, Number(l.amount)]);

async function as(user, fn) {
  return sql.begin(async (tx) => {
    await tx`set local role guildops_app`;
    await tx`select set_config('app.user_id', ${user}, true)`;
    return fn(tx);
  });
}
async function draftLines(runId) {
  const rows = await sql`select c.name, sl.amount_minor, sl.kind from guildops_v07.settlement_lines sl left join guildops_v07.characters c on c.id = sl.character_id where sl.run_id = ${runId}::uuid order by sl.kind, c.name nulls last`;
  return rows.map((r) => ({ name: r.name || "길드 잔여", amount: Number(r.amount_minor), kind: r.kind }));
}
const creditsOfDraft = async (runId) => (await draftLines(runId)).filter((l) => l.kind === "credit").map((l) => [l.name, l.amount]);
const remainderOf = async (runId) => (await draftLines(runId)).filter((l) => l.kind === "remainder").reduce((s, l) => s + l.amount, 0);
const ledgerCount = async () => (await sql`select count(*)::int n from guildops_v07.ledger_entries where guild_id = ${GUILD_ID}::uuid`)[0].n;

// The route's 적용해요 (D94: the operator alone), in the same order: the work server (lift, then apply) first, then the
// store records it (050 apply_ratio_draft).
async function approveRatioDraft(operator) {
  const who = await store.distributionPolicyRead({ guildId: GUILD, userId: operator });
  const draft = who.draft;
  const applied = await applyDraftOnServer({
    guild: GUILD,
    actorId: operator,
    ratios: draft.ratios.filter((row) => row.adjustable).map((row) => ({ key: row.key, pct: row.pct })),
  });
  if (applied.ok) await store.applyRatioDraft({ guildId: GUILD, actorId: operator, policyId: String(draft.id) });
  return { applied, draft };
}

async function settle(runId, note) {
  const [ev] = await sql`select event_id from guildops_v07.settlement_runs where id = ${runId}::uuid`;
  await as(OP, (tx) => tx`select guildops_v07.confirm_roster(${GUILD}, ${OP}::uuid, ${ev.event_id}::uuid)`);
  await as(AP, (tx) => tx`select guildops_v07.approve_settlement(${runId}::uuid, ${AP}::uuid)`);
  await as(AP, (tx) => tx`select guildops_v07.post_settlement(${runId}::uuid, ${note})`);
}
async function bankOf(name) {
  const rows = await sql`select guildops_v07.personal_balance(${GUILD_ID}::uuid, c.id) as bank from guildops_v07.characters c where c.guild_id = ${GUILD_ID}::uuid and c.name = ${name}`;
  return Number(rows[0].bank);
}

test("derived total: record, operator apply (lift then apply), ledger, bank, CSV, cut change, reject, bad cases", { skip: SKIP, timeout: 300000 }, async () => {
  // 0) bad case: a derived number not lifted yet is refused by the engine, and no draft is made
  const before = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "flow-0", contentKind: "boss", participants: IDS, saleMinor: TOTAL, groupId: "g1", values: VALUES, splitMethod: "sheet_formula" });
  assert.equal(before.runId, undefined, "no draft before the lift");
  assert.deepEqual(before.calcUnresolved, ["rate_not_lifted"]);

  // 1) the lift comes with the first ratio apply: the sheet's cut (20%) is proposed unchanged and applied by the operator (D94)
  await store.proposeDistributionVersion({ guildId: GUILD, actorId: OP, note: "flow: lift and sheet cut", ratios: [{ key: "r1", pct: 20 }] });
  const first = await approveRatioDraft(OP);
  assert.equal(first.applied.ok, true, JSON.stringify(first.applied));
  assert.deepEqual(first.applied.lifted, ["c1", "c2"], "the two formula numbers of the derived groups are lifted, c3 (fixed) is not");

  // 2) record A at the sheet's cut (20%): draft = engine answer = 240 / 400, guild remainder 160
  const e20 = await engine(recordOf());
  assert.equal(e20.body.ok, true, JSON.stringify(e20.body));
  const A = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "flow-A", contentKind: "boss", participants: IDS, saleMinor: TOTAL, groupId: "g1", values: VALUES, splitMethod: "sheet_formula" });
  assert.ok(A.runId, JSON.stringify(A.calcUnresolved));
  assert.deepEqual(await creditsOfDraft(A.runId), [["합성인물1", 240], ["합성인물2", 400]]);
  assert.deepEqual(await creditsOfDraft(A.runId), creditsOf(e20.body.lines).map(([n, a]) => [n, Math.round(a)]));
  assert.equal(await remainderOf(A.runId), 160);
  assert.equal(guildCutOf(e20.body), 160, "the engine's pool is 640; the cut 160 is the guild's");

  // 3) A is approved by the other approver and posted: ledger = draft, bank and CSV follow
  await settle(A.runId, "flow-A");
  assert.deepEqual((await draftLines(A.runId)).map((l) => [l.name, l.amount]).sort(), (await sql`select coalesce(c.name, '길드 잔여') as name, le.amount_minor::bigint as amount from guildops_v07.ledger_entries le left join guildops_v07.characters c on c.id = le.character_id where le.run_id = ${A.runId}::uuid`).map((r) => [r.name, Number(r.amount)]).sort());
  assert.equal(await bankOf("합성인물1"), 240);
  assert.equal(await bankOf("합성인물2"), 400);
  const csvA = await as(MEM, (tx) => tx`select guildops_v07.export_rows(${GUILD}, ${MEM}::uuid, 'splits', '7d') as x`);
  assert.ok(csvA[0].x.length >= 1, "member CSV has the posted split");

  // 4) the cut changes to 25%: proposed, approved, applied on the work server; record B = 225 / 375, remainder 200
  await store.proposeDistributionVersion({ guildId: GUILD, actorId: OP, note: "flow: cut 25", ratios: [{ key: "r1", pct: 25 }] });
  const cut25 = await approveRatioDraft(OP);
  assert.equal(cut25.applied.ok, true, JSON.stringify(cut25.applied));
  assert.deepEqual(cut25.applied.lifted, [], "no second lift: the numbers are already lifted");
  const e25 = await engine(recordOf());
  const B = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "flow-B", contentKind: "boss", participants: IDS, saleMinor: TOTAL, groupId: "g1", values: VALUES, splitMethod: "sheet_formula" });
  assert.deepEqual(await creditsOfDraft(B.runId), [["합성인물1", 225], ["합성인물2", 375]]);
  assert.deepEqual(await creditsOfDraft(B.runId), creditsOf(e25.body.lines).map(([n, a]) => [n, Math.round(a)]));
  assert.equal(await remainderOf(B.runId), 200);
  assert.equal(guildCutOf(e25.body), 200);
  await settle(B.runId, "flow-B");
  assert.equal(await bankOf("합성인물1"), 465, "240 + 225");
  assert.equal(await bankOf("합성인물2"), 775, "400 + 375");

  // 5) an unapproved cut (10%) changes nothing: the record still comes to 225 / 375
  await store.proposeDistributionVersion({ guildId: GUILD, actorId: OP, note: "flow: cut 10, not approved", ratios: [{ key: "r1", pct: 10 }] });
  const C = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "flow-C", contentKind: "boss", participants: IDS, saleMinor: TOTAL, groupId: "g1", values: VALUES, splitMethod: "sheet_formula" });
  assert.deepEqual(await creditsOfDraft(C.runId), [["합성인물1", 225], ["합성인물2", 375]]);

  // 6) bad case: an approver cannot apply ratios (D94: the operator does), and nothing is recorded
  const draft10 = (await store.distributionPolicyRead({ guildId: GUILD, userId: OP })).draft;
  await assert.rejects(store.applyRatioDraft({ guildId: GUILD, actorId: AP, policyId: String(draft10.id) }), /not_operator/);
  const stillDraft = await store.distributionPolicyRead({ guildId: GUILD, userId: AP });
  assert.ok(stillDraft.draft, "the 10% draft is still waiting");

  // 7) reject C: restore puts the record back, the ledger does not change, the engine answers 225 / 375 again
  const ledgerBefore = await ledgerCount();
  await store.rejectDraft({ guildId: GUILD, actorId: AP, runId: C.runId, reason: "flow reject" });
  assert.equal(await ledgerCount(), ledgerBefore, "reject leaves the ledger as it was");
  const back = await engine(recordOf());
  assert.deepEqual(creditsOf(back.body.lines).map(([n, a]) => [n, Math.round(a)]), [["합성인물1", 225], ["합성인물2", 375]]);

  // 8) bad cases on the record: no sale total, scores that sum to 0, a fixed group with a total
  const noTotal = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "flow-bad1", contentKind: "boss", participants: IDS, saleMinor: "", groupId: "g1", values: VALUES, splitMethod: "sheet_formula" });
  assert.deepEqual([noTotal.runId, noTotal.calcUnresolved?.[0]], [undefined, "total_missing"]);
  const zero = await store.recordAttendance({ guildId: GUILD, actorId: OP, boss: "flow-bad2", contentKind: "boss", participants: IDS, saleMinor: TOTAL, groupId: "g1", values: { "value:합성인물1": "0", "value:합성인물2": "0" }, splitMethod: "sheet_formula" });
  assert.deepEqual([zero.runId, zero.calcUnresolved?.[0]], [undefined, "value_sum_zero"]);
  const fixed = await engine({ group: "g3", total: 800, "value:합성인물1": 3 });
  assert.equal(fixed.body.ok, false);
  assert.ok((fixed.body.unresolved || []).some((c) => c === "rate_unexplained" || c === "total_not_accepted"), JSON.stringify(fixed.body));
});
