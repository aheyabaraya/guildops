// The derived-total flow on a real database, through the release entry points, for two synthetic guilds:
//   synth-lordsnine_total_like  the sheet already explains the number (cut 20%, then 25%, a draft left unapproved, a reject)
//   synth-nomination            week 3's number is named by a person (check, request, approve), then a re-upload keeps it,
//                               and a drift on re-upload blocks it
// Each: record (sale total + scores) -> draft -> other approver's approval (adopt if nominated, lift, apply, store) ->
// ledger -> personal bank -> member CSV. Amounts are checked against the engine's answer and against numbers worked out
// here by hand (the same formulas, not the code under test).
//
// Runs only when all of these are set (skipped otherwise, so `npm test` stays offline):
//   GUILDOPS_V07_LIVE_FLOW=1
//   GUILDOPS_DATABASE_URL       a local database with the v07 migrations and examples/db/derived-flow/seed*.sql applied
//   GUILDOPS_JOB_URL            the work server, serving the work folder that holds both synthetic guilds
//   GUILDOPS_JOB_TOKEN          that server's token (passed in the environment, never printed or committed)
//   GUILDOPS_NOMINATION_DIR     the folder the nomination case was built in (nomination_case.py build --out DIR)
//   GUILDOPS_PIPELINE_PYTHON    python for the re-upload runs (default: python3)
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { after, test } from "node:test";
import { fileURLToPath } from "node:url";
import path from "node:path";

import { approveDraftOnServer } from "../ratio/approve.js";
import { checkNomination, cutRowFor } from "../ratio/evidence.js";
import { createPostgresStore, getSql } from "./postgres.js";

const LIVE = process.env.GUILDOPS_V07_LIVE_FLOW === "1";
const SKIP = LIVE ? false : "set GUILDOPS_V07_LIVE_FLOW=1 with a database, a work server and the derived-flow seeds (see header)";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const CASE_SCRIPT = path.resolve(HERE, "../../../../examples/db/derived-flow/nomination_case.py");

const LORDS = { slug: "synth-lordsnine_total_like", id: "bbbbbbbb-0007-4000-8000-000000000001", ids: [1, 2].map((n) => `dddddddd-0007-4000-8000-00000000000${n}`) };
const NOM = { slug: "synth-nomination", id: "bbbbbbbb-0008-4000-8000-000000000001", ids: [1, 2].map((n) => `dddddddd-0008-4000-8000-00000000000${n}`) };
const OP = "cccccccc-0001-4000-8000-000000000001";
const AP = "cccccccc-0001-4000-8000-000000000002";
const MEM = "cccccccc-0001-4000-8000-000000000003";
const ROSTER = [1, 2, 3, 4, 5].map((n) => `합성인물${n}`);
const TOTAL = "800";
const VALUES = { "value:합성인물1": "3", "value:합성인물2": "5" };

const store = LIVE ? createPostgresStore() : null;
const sql = LIVE ? getSql() : null;
// The pool is closed when the file is done, so the test process can exit by itself.
after(async () => {
  if (sql) await sql.end({ timeout: 5 });
});
const base = () => String(process.env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
const token = () => String(process.env.GUILDOPS_JOB_TOKEN || "");

async function work(method, p, body) {
  const res = await fetch(`${base()}${p}`, {
    method,
    headers: { "content-type": "application/json", "x-job-token": token() },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: res.status, body: await res.json().catch(() => null) };
}
async function engine(guild, record) {
  return work("POST", "/records/calc", { guild, record, roster: ROSTER, actor: "synthetic-operator" });
}
const creditsOf = (lines) => lines.map((l) => [l.name, Math.round(Number(l.amount) * 100) / 100]);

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
const ledgerCount = async (guild) => (await sql`select count(*)::int n from guildops_v07.ledger_entries where guild_id = ${guild.id}::uuid`)[0].n;
const bankOf = async (guild, name) => Number((await sql`select guildops_v07.personal_balance(${guild.id}::uuid, c.id) as bank from guildops_v07.characters c where c.guild_id = ${guild.id}::uuid and c.name = ${name}`)[0].bank);

async function settle(guild, runId, note) {
  const [ev] = await sql`select event_id from guildops_v07.settlement_runs where id = ${runId}::uuid`;
  await as(OP, (tx) => tx`select guildops_v07.confirm_roster(${guild.slug}, ${OP}::uuid, ${ev.event_id}::uuid)`);
  await as(AP, (tx) => tx`select guildops_v07.approve_settlement(${runId}::uuid, ${AP}::uuid)`);
  await as(AP, (tx) => tx`select guildops_v07.post_settlement(${runId}::uuid, ${note})`);
}

// The route's approval, in its order: adopt (when nominated), lift, apply on the work server; then the store records it.
async function approveRatioDraft(guild, approver) {
  const draft = (await store.distributionPolicyRead({ guildId: guild.slug, userId: approver })).draft;
  const applied = await approveDraftOnServer({
    guild: guild.slug,
    proposerId: draft.created_by,
    approverId: approver,
    ratios: draft.ratios.filter((row) => row.adjustable).map((row) => ({ key: row.key, pct: row.pct })),
    evidence: draft.evidence || null,
    workbookRef: draft.evidence?.workbook_ref || "",
  });
  if (applied.ok) await store.approveDistributionVersion({ guildId: guild.slug, actorId: approver, policyId: String(draft.id) });
  return { applied, draft };
}

const groupIdOf = async (guild, tabName) => (await work("GET", `/records/layout/${guild.slug}`)).body.groups.find((g) => g.tab === tabName);

test("lordsnine derived total: cut 20% and 25% before and after approval, an unapproved cut, reject, bad cases", { skip: SKIP, timeout: 300000 }, async () => {
  const guild = LORDS;
  const recordOf = (extra = {}) => ({ group: "g1", total: 800, "value:합성인물1": 3, "value:합성인물2": 5, ...extra });
  const VALS = VALUES;
  // 0) bad case: the derived number is not lifted yet, so the engine refuses and no draft is made
  const before = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "flow-0", contentKind: "boss", participants: guild.ids, saleMinor: TOTAL, groupId: "g1", values: VALS, splitMethod: "sheet_formula" });
  assert.equal(before.runId, undefined, "no draft before the lift");
  assert.deepEqual(before.calcUnresolved, ["rate_not_lifted"]);

  // 1) the sheet's cut (20%) is proposed unchanged and approved: the approval lifts the two formula numbers
  await store.proposeDistributionVersion({ guildId: guild.slug, actorId: OP, note: "flow: lift and sheet cut", ratios: [{ key: "r1", pct: 20 }] });
  const first = await approveRatioDraft(guild, AP);
  assert.equal(first.applied.ok, true, JSON.stringify(first.applied));
  assert.deepEqual(first.applied.lifted, ["c1", "c2"], "the two formula numbers of the derived groups are lifted, c3 (fixed) is not");

  // 2) record A at 20%: draft = engine = 240 / 400, guild cut 160
  const e20 = await engine(guild.slug, recordOf());
  assert.equal(e20.body.ok, true, JSON.stringify(e20.body));
  const A = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "flow-A", contentKind: "boss", participants: guild.ids, saleMinor: TOTAL, groupId: "g1", values: VALS, splitMethod: "sheet_formula" });
  assert.ok(A.runId, JSON.stringify(A.calcUnresolved));
  assert.deepEqual(await creditsOfDraft(A.runId), [["합성인물1", 240], ["합성인물2", 400]]);
  assert.deepEqual(await creditsOfDraft(A.runId), creditsOf(e20.body.lines));
  assert.equal(await remainderOf(A.runId), 160);
  assert.equal(e20.body.derived.total - e20.body.derived.pool, 160, "the engine's pool is 640; the cut 160 is the guild's");

  // 3) A approved by the other approver and posted: ledger = draft, bank and CSV follow
  await settle(guild, A.runId, "flow-A");
  assert.deepEqual((await draftLines(A.runId)).map((l) => [l.name, l.amount]).sort(), (await sql`select coalesce(c.name, '길드 잔여') as name, le.amount_minor::bigint as amount from guildops_v07.ledger_entries le left join guildops_v07.characters c on c.id = le.character_id where le.run_id = ${A.runId}::uuid`).map((r) => [r.name, Number(r.amount)]).sort());
  assert.equal(await bankOf(guild, "합성인물1"), 240);
  assert.equal(await bankOf(guild, "합성인물2"), 400);
  const csvA = await as(MEM, (tx) => tx`select guildops_v07.export_rows(${guild.slug}, ${MEM}::uuid, 'splits', '7d') as x`);
  assert.ok(csvA[0].x.length >= 1, "member CSV has the posted split");

  // 4) cut 25%: proposed, approved, applied; record B = 225 / 375, cut 200
  await store.proposeDistributionVersion({ guildId: guild.slug, actorId: OP, note: "flow: cut 25", ratios: [{ key: "r1", pct: 25 }] });
  const cut25 = await approveRatioDraft(guild, AP);
  assert.equal(cut25.applied.ok, true, JSON.stringify(cut25.applied));
  assert.deepEqual(cut25.applied.lifted, [], "no second lift: the numbers are already lifted");
  const e25 = await engine(guild.slug, recordOf());
  const B = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "flow-B", contentKind: "boss", participants: guild.ids, saleMinor: TOTAL, groupId: "g1", values: VALS, splitMethod: "sheet_formula" });
  assert.deepEqual(await creditsOfDraft(B.runId), [["합성인물1", 225], ["합성인물2", 375]]);
  assert.deepEqual(await creditsOfDraft(B.runId), creditsOf(e25.body.lines));
  assert.equal(await remainderOf(B.runId), 200);
  await settle(guild, B.runId, "flow-B");
  assert.equal(await bankOf(guild, "합성인물1"), 465, "240 + 225");
  assert.equal(await bankOf(guild, "합성인물2"), 775, "400 + 375");

  // 5) an unapproved cut (10%) changes nothing: the record still comes to 225 / 375
  await store.proposeDistributionVersion({ guildId: guild.slug, actorId: OP, note: "flow: cut 10, not approved", ratios: [{ key: "r1", pct: 10 }] });
  const C = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "flow-C", contentKind: "boss", participants: guild.ids, saleMinor: TOTAL, groupId: "g1", values: VALS, splitMethod: "sheet_formula" });
  assert.deepEqual(await creditsOfDraft(C.runId), [["합성인물1", 225], ["합성인물2", 375]]);

  // 6) bad case: the proposer cannot approve their own draft; nothing is approved or applied
  const self = await approveRatioDraft(guild, OP);
  assert.deepEqual([self.applied.ok, self.applied.stage], [false, "check"]);
  assert.ok((await store.distributionPolicyRead({ guildId: guild.slug, userId: AP })).draft, "the 10% draft is still waiting");

  // 7) reject C: restore puts the record back, the ledger does not change, the engine answers 225 / 375 again
  const ledgerBefore = await ledgerCount(guild);
  await store.rejectDraft({ guildId: guild.slug, actorId: AP, runId: C.runId, reason: "flow reject" });
  assert.equal(await ledgerCount(guild), ledgerBefore, "reject leaves the ledger as it was");
  const back = await engine(guild.slug, recordOf());
  assert.deepEqual(creditsOf(back.body.lines), [["합성인물1", 225], ["합성인물2", 375]]);

  // 8) bad cases on the record: no sale total, scores that sum to 0, a fixed group with a total
  const noTotal = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "flow-bad1", contentKind: "boss", participants: guild.ids, saleMinor: "", groupId: "g1", values: VALS, splitMethod: "sheet_formula" });
  assert.deepEqual([noTotal.runId, noTotal.calcUnresolved?.[0]], [undefined, "total_missing"]);
  const zero = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "flow-bad2", contentKind: "boss", participants: guild.ids, saleMinor: TOTAL, groupId: "g1", values: { "value:합성인물1": "0", "value:합성인물2": "0" }, splitMethod: "sheet_formula" });
  assert.deepEqual([zero.runId, zero.calcUnresolved?.[0]], [undefined, "value_sum_zero"]);
  const fixed = await engine(guild.slug, { group: "g3", total: 800, "value:합성인물1": 3 });
  assert.equal(fixed.body.ok, false);
  assert.ok((fixed.body.unresolved || []).some((c) => c === "rate_unexplained" || c === "total_not_accepted"), JSON.stringify(fixed.body));
});

test("nominated derived total: check, request, approve (adopt, lift, apply), records and bank, re-upload carries it, drift blocks it", { skip: SKIP, timeout: 600000 }, async () => {
  const guild = NOM;
  const dir = process.env.GUILDOPS_NOMINATION_DIR || "";
  assert.ok(dir, "GUILDOPS_NOMINATION_DIR must name the folder the nomination case was built in");
  const python = process.env.GUILDOPS_PIPELINE_PYTHON || "python3";
  const reupload = (variant) => JSON.parse(execFileSync(python, [CASE_SCRIPT, "build", "--out", dir, "--variant", variant], { encoding: "utf8" }));
  const initialBook = path.join(dir, "initial.xlsx");
  const group = await groupIdOf(guild, "합성분배 3주");
  assert.equal(group.accepts_total, false, "week 3 is not explained yet");
  assert.equal(group.rate_reason, "rate_no_evidence");
  const nomination = { group: group.id, tab_index: 3, total_cell: "F2", distribute_cell: "F3" };
  const recordOf = (extra = {}) => ({ group: group.id, total: 1000, "value:합성인물1": 2, "value:합성인물2": 3, ...extra });

  // 0) bad case: a fixed group does not take a total; the engine answers with its reason
  const notYet = await engine(guild.slug, recordOf());
  assert.equal(notYet.body.ok, false, JSON.stringify(notYet.body));
  assert.ok((notYet.body.unresolved || []).some((c) => c === "rate_unexplained" || c === "total_not_accepted"));
  // 0b) bad case: the fixed number (9.5) gives 19 and 28.5: a fraction is not a whole amount, so no draft is made
  const fixedShares = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "nom-fixed", contentKind: "boss", participants: guild.ids, saleMinor: "", groupId: group.id, values: { "value:합성인물1": "2", "value:합성인물2": "3" }, splitMethod: "sheet_formula" });
  assert.deepEqual([fixedShares.runId, fixedShares.calcUnresolved?.[0]], [undefined, "amount_not_whole"]);

  // 1) check (dry run): the cells prove 20%; swapped cells are refused with the sentence's code and nothing is written
  const checked = await checkNomination({ guild: guild.slug, workbookRef: initialBook, nomination, actor: OP });
  assert.equal(checked.ok, true, JSON.stringify(checked));
  assert.deepEqual([checked.result.cut, checked.result.cut_key], [0.2, "r1"]);
  const swapped = await checkNomination({ guild: guild.slug, workbookRef: initialBook, nomination: { ...nomination, total_cell: "F3", distribute_cell: "F2" }, actor: OP });
  assert.deepEqual([swapped.ok, swapped.code], [false, "rate_named_proof_diff"]);

  // 2) request: the draft keeps the nomination; the cut is r1, already a row of the guild's policy, so no row is added
  await store.proposeEvidenceDraft({ guildId: guild.slug, actorId: OP, note: "근거 칸 지정", ratio: cutRowFor(checked.result, nomination), evidence: { ...nomination, cut: checked.result.cut, cut_key: checked.result.cut_key, workbook_ref: initialBook } });
  const draft = (await store.distributionPolicyRead({ guildId: guild.slug, userId: AP })).draft;
  assert.equal(draft.evidence.total_cell, "F2");
  assert.equal(draft.ratios.filter((r) => r.key === "r1").length, 1);
  // 3) bad cases: a second request while one is waiting; the same person approving; nothing changes
  await assert.rejects(store.proposeEvidenceDraft({ guildId: guild.slug, actorId: OP, note: "again", ratio: cutRowFor(checked.result, nomination), evidence: draft.evidence }), (err) => err.code === "draft_exists");
  const self = await approveRatioDraft(guild, OP);
  assert.deepEqual([self.applied.ok, self.applied.stage], [false, "check"]);
  assert.ok((await store.distributionPolicyRead({ guildId: guild.slug, userId: AP })).draft, "the request is still waiting");

  // 4) the other approver approves: adopt (the server proves the cells again), lift the number, apply, then the store
  const approved = await approveRatioDraft(guild, AP);
  assert.equal(approved.applied.ok, true, JSON.stringify(approved.applied));
  assert.deepEqual(approved.applied.lifted, ["c1", "c2"], "both derived numbers are lifted: week 1 (proved by the sheet) and week 3 (nominated)");
  const adopted = await groupIdOf(guild, "합성분배 3주");
  assert.equal(adopted.accepts_total, true, "the nominated group now takes a sale total");
  assert.equal(adopted.rate, "derived");

  // 5) record: the engine's answer and the hand number: 1000 x 0.8 / 5 = 160 per score point, 320 / 480, guild cut 200
  const e = await engine(guild.slug, recordOf());
  assert.equal(e.body.ok, true, JSON.stringify(e.body));
  assert.deepEqual(creditsOf(e.body.lines), [["합성인물1", 320], ["합성인물2", 480]]);
  const R = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "nom-R", contentKind: "boss", participants: guild.ids, saleMinor: "1000", groupId: group.id, values: { "value:합성인물1": "2", "value:합성인물2": "3" }, splitMethod: "sheet_formula" });
  assert.ok(R.runId, JSON.stringify(R.calcUnresolved));
  assert.deepEqual(await creditsOfDraft(R.runId), [["합성인물1", 320], ["합성인물2", 480]]);
  assert.equal(await remainderOf(R.runId), 200);
  await settle(guild, R.runId, "nom-R");
  assert.equal(await bankOf(guild, "합성인물1"), 320);
  assert.equal(await bankOf(guild, "합성인물2"), 480);
  const csv = await as(MEM, (tx) => tx`select guildops_v07.export_rows(${guild.slug}, ${MEM}::uuid, 'splits', '7d') as x`);
  assert.ok(csv[0].x.length >= 1, "member CSV has the posted split");

  // 6) re-upload of the same relation (plus a memo sheet, through the pipeline): the adopted group is proved again and kept
  reupload("reupload");
  const again = await groupIdOf(guild, "합성분배 3주");
  assert.equal(again.accepts_total, true, "carried through the re-upload");
  const R2 = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "nom-R2", contentKind: "boss", participants: guild.ids, saleMinor: "1000", groupId: again.id, values: { "value:합성인물1": "2", "value:합성인물2": "3" }, splitMethod: "sheet_formula" });
  assert.ok(R2.runId, JSON.stringify(R2.calcUnresolved));
  assert.deepEqual(await creditsOfDraft(R2.runId), [["합성인물1", 320], ["합성인물2", 480]]);

  // 7) re-upload with the distribute cell moved: the relation breaks; it is a drift, shown, and the record is blocked
  const drifted = reupload("drift");
  const broke = await groupIdOf(guild, "합성분배 3주");
  assert.equal(broke.accepts_total, false, "a drift is not replaced quietly");
  assert.equal(broke.rate_reason, "rate_drift");
  assert.ok(drifted.workbook.endsWith("drift.xlsx"));
  const blocked = await store.recordAttendance({ guildId: guild.slug, actorId: OP, boss: "nom-drift", contentKind: "boss", participants: guild.ids, saleMinor: "1000", groupId: broke.id, values: { "value:합성인물1": "2", "value:합성인물2": "3" }, splitMethod: "sheet_formula" });
  assert.deepEqual([blocked.runId, blocked.calcUnresolved?.[0]], [undefined, "rate_drift"], "a drifted group takes no record");
});
