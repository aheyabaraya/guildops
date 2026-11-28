import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, test } from "node:test";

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
