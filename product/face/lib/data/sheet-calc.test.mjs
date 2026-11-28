import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { rmSync } from "node:fs";
import { mkdtempSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, test } from "node:test";

import { ACTOR } from "../fixture.js";
import { createFixtureStore } from "./fixture.js";

// B1b on the fixture store: a new record goes into a synthetic sheet calc and the draft takes its amounts.
// The calc folder is built by the service's own make-demo (synthetic workbook, written under a temp dir).
const ROOT = path.resolve(process.cwd(), "../..");
const GUILD = "g-zeus";
const OPERATOR = "u-zeus-op";
const saved = { calc: process.env.GUILDOPS_FACE_SHEET_CALC, dir: process.env.GUILDOPS_PIPELINE_DIR };

afterEach(() => {
  for (const [key, value] of [
    ["GUILDOPS_FACE_SHEET_CALC", saved.calc],
    ["GUILDOPS_PIPELINE_DIR", saved.dir],
  ]) {
    if (value === undefined) delete process.env[key];
    else process.env[key] = value;
  }
});

function pipelineWithDemo(names) {
  const dir = mkdtempSync(path.join(os.tmpdir(), "guildops-b1b-"));
  const made = spawnSync(
    "python3",
    ["-m", "product.service.record_calc", "make-demo", "--pipeline", dir, "--folder", GUILD, "--names", JSON.stringify(names)],
    { cwd: ROOT, encoding: "utf8" },
  );
  assert.equal(made.status, 0, made.stderr);
  return dir;
}

function budgetCell(pipeline) {
  // The demo's budget cell (Synth!C1) in the calc store of the guild folder.
  const code = "import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);r=c.execute(\"select num from calc_inputs where tab='Synth' and row=1 and col=3 order by definition_id desc limit 1\").fetchone();print(r[0] if r else '')";
  const out = spawnSync("python3", ["-c", code, path.join(pipeline, GUILD, "calc.sqlite")], { encoding: "utf8" });
  return Number(String(out.stdout || "").trim());
}

function participantLines(run) {
  return run.lines.filter((line) => line.characterId);
}

test("with the sheet calc on, the draft takes the sheet's amounts and the remainder is what the calc does not give", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  process.env.GUILDOPS_FACE_SHEET_CALC = "1";
  process.env.GUILDOPS_PIPELINE_DIR = pipelineWithDemo(roster.map((row) => row.name));
  const ids = roster.slice(0, 2).map((row) => row.id);

  const out = await store.recordAttendance({
    guildId: GUILD,
    actorId: OPERATOR,
    boss: "시험 보스",
    contentKind: "boss",
    participants: ids,
    saleMinor: "240",
  });
  assert.equal(out.ok, true);
  assert.equal(out.calcUnresolved, undefined);
  assert.ok(out.runId, "a draft is made");

  const face = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.equal(face.splitPreview.method, "sheet_formula");
  // The synthetic sheet splits 240 between the two marked members: 120 each, nothing left over.
  assert.deepEqual(
    participantLines(face.splitPreview).map((line) => [line.characterId, line.amount]),
    ids.map((id) => [id, 120]),
  );
  assert.equal(face.splitPreview.remainder, 0);
});

test("an unresolved record keeps the attendance, makes no draft, and says why", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  process.env.GUILDOPS_FACE_SHEET_CALC = "1";
  process.env.GUILDOPS_PIPELINE_DIR = mkdtempSync(path.join(os.tmpdir(), "guildops-b1b-empty-"));

  const out = await store.recordAttendance({
    guildId: GUILD,
    actorId: OPERATOR,
    boss: "시험 보스",
    contentKind: "boss",
    participants: roster.slice(0, 2).map((row) => row.id),
    saleMinor: "240",
  });
  assert.equal(out.ok, true);
  assert.deepEqual(out.calcUnresolved, ["no_calc_store"]);
  assert.equal(out.runId, undefined, "no draft");

  // The fixture's seeded draft is still the latest one: no new draft, and no equal split in its place.
  const face = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.equal(face.splitPreview.runId, "run-seed-draft");
  assert.notEqual(face.splitPreview.method, "sheet_formula");
});

test("with the sheet calc off, a draft keeps the existing split rules", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  delete process.env.GUILDOPS_FACE_SHEET_CALC;
  const out = await store.recordAttendance({
    guildId: GUILD,
    actorId: OPERATOR,
    boss: "시험 보스",
    contentKind: "boss",
    participants: roster.slice(0, 2).map((row) => row.id),
    saleMinor: "240",
  });
  assert.equal(out.ok, true);
  const face = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.notEqual(face.splitPreview.method, "sheet_formula");
});

test("a rejected calc draft puts its record back: the next record of the same members gets the same amounts", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  process.env.GUILDOPS_FACE_SHEET_CALC = "1";
  process.env.GUILDOPS_PIPELINE_DIR = pipelineWithDemo(roster.map((row) => row.name));
  const ids = roster.slice(0, 2).map((row) => row.id);
  const first = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험", contentKind: "boss", participants: ids, saleMinor: "240" });
  assert.equal(first.ok, true);
  assert.equal(budgetCell(process.env.GUILDOPS_PIPELINE_DIR), 240, "the record wrote the budget into the calc");
  const rejected = await store.rejectDraft({ guildId: GUILD, actorId: ACTOR.approver, runId: first.runId, reason: "시험 반려" });
  assert.deepEqual(rejected, { ok: true, restored: true });
  assert.equal(budgetCell(process.env.GUILDOPS_PIPELINE_DIR), 120, "the reject put the budget back to the sheet's value");

  // The rejected draft is no longer the latest one.
  const after = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.notEqual(after.splitPreview.runId, first.runId);

  // Same members, same budget: the sheet's count is back to its value, so the shares are the same again.
  const again = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험", contentKind: "boss", participants: ids, saleMinor: "240" });
  const face = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.equal(face.splitPreview.runId, again.runId);
  assert.deepEqual(participantLines(face.splitPreview).map((line) => line.amount), [120, 120]);
});

test("the approver cannot reject a draft they made, and a rejected draft cannot be rejected twice", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  delete process.env.GUILDOPS_FACE_SHEET_CALC;
  const out = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240" });
  await assert.rejects(() => store.rejectDraft({ guildId: GUILD, actorId: OPERATOR, runId: out.runId, reason: "x" }), { code: "same_person" });
  await store.rejectDraft({ guildId: GUILD, actorId: ACTOR.approver, runId: out.runId, reason: "x" });
  await assert.rejects(() => store.rejectDraft({ guildId: GUILD, actorId: ACTOR.approver, runId: out.runId, reason: "x" }), { code: "run_missing" });
});

test("a roster change on a calc draft recalculates it with the engine (same budget, new members)", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  process.env.GUILDOPS_FACE_SHEET_CALC = "1";
  process.env.GUILDOPS_PIPELINE_DIR = pipelineWithDemo(roster.map((row) => row.name));
  const first = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240", });
  assert.equal(first.ok, true);
  const three = roster.slice(0, 3).map((row) => row.id);
  const out = await store.setRoster({ guildId: GUILD, actorId: OPERATOR, eventId: first.eventId, characterIds: three });
  assert.equal(out.recalcCalc, true);
  const face = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.equal(face.splitPreview.method, "sheet_formula", "still a calc draft, not an equal split");
  assert.deepEqual(participantLines(face.splitPreview).map((line) => line.amount), [80, 80, 80]);
});

test("a roster change the engine cannot take is refused and the draft and roster stay as they were", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  process.env.GUILDOPS_FACE_SHEET_CALC = "1";
  const dir = pipelineWithDemo(roster.map((row) => row.name));
  process.env.GUILDOPS_PIPELINE_DIR = dir;
  const first = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240" });
  const before = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  // The sheet store goes away: the engine cannot take the change.
  rmSync(path.join(dir, GUILD, "calc.sqlite"));
  await assert.rejects(() => store.setRoster({ guildId: GUILD, actorId: OPERATOR, eventId: first.eventId, characterIds: roster.slice(0, 3).map((row) => row.id) }), { code: "calc_unresolved" });
  const after = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.equal(after.splitPreview.runId, before.splitPreview.runId, "the draft is the same one");
  assert.deepEqual(participantLines(after.splitPreview), participantLines(before.splitPreview), "the amounts are the same");
  assert.equal(after.splitPreview.method, "sheet_formula");
});

test("with the sheet calc turned off, a calc draft is not turned into an equal split either", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  process.env.GUILDOPS_FACE_SHEET_CALC = "1";
  process.env.GUILDOPS_PIPELINE_DIR = pipelineWithDemo(roster.map((row) => row.name));
  const first = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240" });
  delete process.env.GUILDOPS_FACE_SHEET_CALC;
  await assert.rejects(() => store.setRoster({ guildId: GUILD, actorId: OPERATOR, eventId: first.eventId, characterIds: roster.slice(0, 3).map((row) => row.id) }), { code: "calc_unresolved" });
  const after = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.equal(after.splitPreview.method, "sheet_formula");
});
