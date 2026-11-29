import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import { ACTOR } from "../fixture.js";
import { createFixtureStore } from "./fixture.js";

// The fixture store takes the sheet-formula amounts from the work server's record engine (POST /records/calc,
// /records/restore, GET /records/layout). These tests put a small fake engine in place of the server: it keeps
// the last record and the restore tokens. What the real sheet gives is checked by the scratch end-to-end runs
// (see goals/streams/B-platform-final.md), not here.
const GUILD = "g-zeus";
const OPERATOR = "u-zeus-op";
const ENV_KEYS = ["GUILDOPS_JOB_URL", "GUILDOPS_JOB_TOKEN"];
const saved = Object.fromEntries(ENV_KEYS.map((key) => [key, process.env[key]]));
const realFetch = globalThis.fetch;

let fake;
function installEngine({ unresolved = null, down = false } = {}) {
  fake = { calls: [], record: null, history: [], unresolved, down };
  globalThis.fetch = async (url, init = {}) => {
    if (fake.down) throw new Error("connection refused");
    const path = String(url).replace(/^http:\/\/[^/]+/, "");
    const body = init.body ? JSON.parse(init.body) : null;
    fake.calls.push({ path, body });
    if (path.startsWith("/records/layout/")) {
      const roster = await createFixtureStore().listRoster(GUILD);
      const fields = ["budget", ...roster.map((row) => `mark:${row.name}`)];
      const valueFields = roster.map((row) => `value:${row.name}`);
      const groups = [
        { id: "g1", shape: "budget_marks", content: "boss", tab_index: 1, tab: "분배 계산", rows: roster.length, fields, has_total: false, accepts_total: false, rate: "fixed", rate_reason: "", people_rows: true },
        { id: "d1", shape: "rate_rows", content: "boss", tab_index: 2, tab: "합성분배 1주", rows: roster.length, fields: valueFields, has_total: false, accepts_total: true, rate: "derived", rate_reason: "", people_rows: true },
      ];
      return new Response(JSON.stringify({ default_group: "g1", groups }), { status: 200 });
    }
    if (path === "/records/calc") {
      if (fake.unresolved) return new Response(JSON.stringify({ ok: false, unresolved: fake.unresolved, lines: [] }), { status: 200 });
      const present = body.roster.filter((name) => body.record[`mark:${name}`] === 1);
      const each = present.length ? Math.floor(Number(body.record.budget) / present.length) : 0;
      const lines = body.roster.map((name) => ({ name, amount: body.record[`mark:${name}`] === 1 ? each : 0 }));
      fake.history.push(JSON.stringify(body.record));
      return new Response(JSON.stringify({ ok: true, lines, restore: [{ tab: "분배 계산", cell: "F2", kind: "number", num: 0, txt: null }], unresolved: [] }), { status: 200 });
    }
    if (path === "/records/restore") return new Response(JSON.stringify({ ok: true, restored: 1 }), { status: 200 });
    return new Response("{}", { status: 404 });
  };
}

beforeEach(() => {
  process.env.GUILDOPS_JOB_URL = "http://engine.test";
  process.env.GUILDOPS_JOB_TOKEN = "t";
});

afterEach(() => {
  globalThis.fetch = realFetch;
  for (const key of ENV_KEYS) {
    if (saved[key] === undefined) delete process.env[key];
    else process.env[key] = saved[key];
  }
});

test("with the engine on, a sheet-formula draft takes the engine's amounts and the remainder is what it does not give", async () => {
  installEngine();
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  const ids = roster.slice(0, 2).map((row) => row.id);
  const out = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험 보스", contentKind: "boss", participants: ids, saleMinor: "240", splitMethod: "sheet_formula" });
  assert.equal(out.ok, true);
  assert.equal(out.calcUnresolved, undefined);
  assert.ok(out.runId, "a draft is made");
  const face = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.equal(face.splitPreview.method, "sheet_formula");
  assert.deepEqual(face.splitPreview.lines.filter((line) => line.characterId).map((line) => [line.characterId, line.amount]), ids.map((id) => [id, 120]));
  assert.equal(face.splitPreview.remainder, 0);
  assert.equal(fake.calls.filter((call) => call.path === "/records/calc").length, 1);
});

test("an engine refusal keeps the attendance, makes no draft, and says why", async () => {
  installEngine({ unresolved: ["name_not_on_roster"] });
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  const out = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험 보스", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240", splitMethod: "sheet_formula" });
  assert.equal(out.ok, true);
  assert.deepEqual(out.calcUnresolved, ["name_not_on_roster"]);
  assert.equal(out.runId, undefined, "no draft");
  const face = await store.getFaceState({ guildId: GUILD, userId: OPERATOR, role: "operator" });
  assert.equal(face.splitPreview.runId, "run-seed-draft");
});

test("without the engine, a sheet-formula record makes no draft and no equal split is used in its place", async () => {
  delete process.env.GUILDOPS_JOB_URL;
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  const out = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험 보스", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240", splitMethod: "sheet_formula" });
  assert.equal(out.ok, true);
  assert.deepEqual(out.calcUnresolved, ["engine_off"]);
  assert.equal(out.runId, undefined);
});

test("an engine that is down gives engine_unavailable and no draft", async () => {
  installEngine({ down: true });
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  const out = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험 보스", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240", splitMethod: "sheet_formula" });
  assert.deepEqual(out.calcUnresolved, ["engine_unavailable"]);
  assert.equal(out.runId, undefined);
});

test("an equal split never calls the engine", async () => {
  installEngine();
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  const out = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험 보스", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240", splitMethod: "equal_split" });
  assert.equal(out.ok, true);
  assert.equal(fake.calls.filter((call) => call.path === "/records/calc").length, 0);
});

test("a rejected engine draft puts its record back through the engine", async () => {
  installEngine();
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  const first = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240", splitMethod: "sheet_formula" });
  assert.equal(first.ok, true);
  const rejected = await store.rejectDraft({ guildId: GUILD, actorId: ACTOR.approver, runId: first.runId, reason: "시험 반려" });
  assert.deepEqual(rejected, { ok: true, restored: true });
  assert.equal(fake.calls.filter((call) => call.path === "/records/restore").length, 1);
});

test("a derived group with no sale total is refused with its reason, not taken as a roster-only record", async () => {
  installEngine();
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  const out = await store.recordAttendance({ guildId: GUILD, actorId: OPERATOR, boss: "시험 보스", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "", groupId: "d1", values: { [`value:${roster[0].name}`]: "3" }, splitMethod: "sheet_formula" });
  assert.equal(out.ok, true);
  assert.equal(out.rosterOnly, undefined);
  assert.deepEqual(out.calcUnresolved, ["total_missing"]);
  assert.equal(out.runId, undefined, "no draft");
  assert.equal(fake.calls.filter((call) => call.path === "/records/calc").length, 0, "the engine is not asked to write it");
});
