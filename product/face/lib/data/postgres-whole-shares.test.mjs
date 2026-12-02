import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import { createFixtureStore } from "./fixture.js";
import { createPostgresStore, setSqlForTest } from "./postgres.js";

// D105 (min 2026-12-02): shares are in-game currency in whole units. When the sheet calc gives a member a fraction,
// the draft is still made: each line is floored to a whole unit and the rest goes to the guild remainder line (D15),
// so lines + remainder equal the budget exactly. Only a budget that is itself not whole is refused (amount_not_whole).
// This drives the store's recordAttendance (the entry point the 보상 등록 route calls) with a fake SQL client that
// does what create_calc_draft (031) does: amounts cast to bigint (a fraction fails there), remainder = budget − lines.
// All names and amounts are synthetic.
const GUILD = "g-zeus";
const OPERATOR = "cccccccc-0001-4000-8000-000000000001";
const EVENT = "eeeeeeee-0101-4000-8000-000000000001";
const RUN = "ffffffff-0101-4000-8000-000000000001";
const ROSTER = [
  { id: "aaaaaaaa-0101-4000-8000-000000000001", name: "합성가" },
  { id: "aaaaaaaa-0101-4000-8000-000000000002", name: "합성나" },
  { id: "aaaaaaaa-0101-4000-8000-000000000003", name: "합성다" },
];
const ENV_KEYS = ["GUILDOPS_JOB_URL", "GUILDOPS_JOB_TOKEN"];
const saved = Object.fromEntries(ENV_KEYS.map((key) => [key, process.env[key]]));
const realFetch = globalThis.fetch;

let drafts; // what create_calc_draft stored: {budget, lines, remainder}
let engineLines; // (names) -> [{name, amount}]

function bigint(value) {
  // Postgres '33.5'::bigint fails; a whole number passes.
  const n = Number(value);
  if (!Number.isInteger(n)) throw new Error(`invalid input syntax for type bigint: "${value}"`);
  return n;
}

function fakeSql() {
  const tx = async (strings, ...values) => {
    const text = strings.join("?");
    if (text.includes("insert into guildops_v07.events")) return [{ id: EVENT }];
    if (text.includes("from guildops_v07.characters")) return ROSTER.map((row) => ({ ...row }));
    if (text.includes("create_calc_draft")) {
      const [, budgetRaw, , linesRaw] = values;
      const budget = bigint(budgetRaw);
      const lines = linesRaw.map((line) => ({ character_id: line.character_id, amount: bigint(line.amount) }));
      const sum = lines.reduce((acc, line) => acc + line.amount, 0);
      if (sum > budget) throw new Error("amount_over_budget");
      drafts.push({ budget, lines, remainder: budget - sum });
      return [{ id: RUN }];
    }
    return [];
  };
  tx.json = (value) => value;
  return { begin: async (fn) => fn(tx) };
}

function layoutGroups() {
  const fields = ["budget", ...ROSTER.map((row) => `mark:${row.name}`)];
  return {
    default_group: "g1",
    groups: [{ id: "g1", shape: "budget_marks", content: "boss", tab_index: 1, tab: "분배 계산", rows: ROSTER.length, fields, has_total: false, accepts_total: false, rate: "fixed", rate_reason: "", people_rows: true }],
  };
}

beforeEach(() => {
  drafts = [];
  // a ratio that does not divide: 100 over three present members is 33.333… each
  engineLines = (present, budget) => present.map((name) => ({ name, amount: budget / present.length }));
  process.env.GUILDOPS_JOB_URL = "http://engine.test";
  process.env.GUILDOPS_JOB_TOKEN = "t";
  globalThis.fetch = async (url, init = {}) => {
    const path = String(url).replace(/^http:\/\/[^/]+/, "");
    if (path.startsWith("/records/layout/")) return new Response(JSON.stringify(layoutGroups()), { status: 200 });
    if (path === "/records/calc") {
      const body = JSON.parse(init.body);
      const present = body.roster.filter((name) => body.record[`mark:${name}`] === 1);
      return new Response(JSON.stringify({ ok: true, lines: engineLines(present, Number(body.record.budget)), restore: [], unresolved: [] }), { status: 200 });
    }
    return new Response("{}", { status: 404 });
  };
  setSqlForTest(fakeSql());
});

afterEach(() => {
  setSqlForTest(null);
  globalThis.fetch = realFetch;
  for (const key of ENV_KEYS) {
    if (saved[key] === undefined) delete process.env[key];
    else process.env[key] = saved[key];
  }
});

const record = (saleMinor) =>
  createPostgresStore().recordAttendance({
    guildId: GUILD,
    actorId: OPERATOR,
    boss: "합성 보스",
    contentKind: "boss",
    participants: ROSTER.map((row) => row.id),
    saleMinor,
    splitMethod: "sheet_formula",
  });

test("engine lines with fractions make a draft: each line floored to a whole unit, the rest to the guild remainder", async () => {
  const out = await record("100");
  assert.equal(out.calcUnresolved, undefined, "a fraction in a member's share is no longer a refusal");
  assert.equal(out.runId, RUN);
  assert.equal(drafts.length, 1);
  const [draft] = drafts;
  assert.equal(draft.budget, 100);
  assert.deepEqual(draft.lines.map((line) => line.amount), [33, 33, 33]);
  assert.equal(draft.remainder, 1, "the floored part is the guild's remainder, not one member's");
  assert.equal(draft.lines.reduce((acc, line) => acc + line.amount, 0) + draft.remainder, draft.budget, "lines + remainder = budget");
});

test("uneven fractions: every line is floored, never rounded up, and the sum stays exact", async () => {
  engineLines = (present) => present.map((name, i) => ({ name, amount: [50.9, 30.6, 18.5][i] }));
  const out = await record("100");
  assert.equal(out.runId, RUN);
  const [draft] = drafts;
  assert.deepEqual(draft.lines.map((line) => line.amount), [50, 30, 18]);
  assert.equal(draft.remainder, 2);
  assert.equal(draft.lines.reduce((acc, line) => acc + line.amount, 0) + draft.remainder, 100);
});

test("float noise from the engine is not a fraction: 33.99999999999999 is 34, not 33", async () => {
  engineLines = (present) => present.map((name, i) => ({ name, amount: [33.99999999999999, 33, 33.00000000000001][i] }));
  await record("100");
  assert.deepEqual(drafts[0].lines.map((line) => line.amount), [34, 33, 33]);
  assert.equal(drafts[0].remainder, 0);
});

test("a budget that is not a whole unit is still refused with amount_not_whole and no draft", async () => {
  const out = await record("100.5");
  assert.deepEqual(out.calcUnresolved, ["amount_not_whole"]);
  assert.equal(out.runId, undefined);
  assert.equal(drafts.length, 0);
});

test("the fixture store (local screen) follows the same rule", async () => {
  const store = createFixtureStore();
  const roster = await store.listRoster(GUILD);
  const ids = roster.slice(0, 3).map((row) => row.id);
  // The fixture layout names its own roster; the fake engine here gives a third of 100 to each present member.
  globalThis.fetch = async (url, init = {}) => {
    const path = String(url).replace(/^http:\/\/[^/]+/, "");
    if (path.startsWith("/records/layout/")) {
      const fields = ["budget", ...roster.map((row) => `mark:${row.name}`)];
      return new Response(JSON.stringify({ default_group: "g1", groups: [{ id: "g1", shape: "budget_marks", content: "boss", tab_index: 1, tab: "분배 계산", rows: roster.length, fields, has_total: false, accepts_total: false, rate: "fixed", rate_reason: "", people_rows: true }] }), { status: 200 });
    }
    if (path === "/records/calc") {
      const body = JSON.parse(init.body);
      const present = body.roster.filter((name) => body.record[`mark:${name}`] === 1);
      const lines = body.roster.map((name) => ({ name, amount: present.includes(name) ? Number(body.record.budget) / present.length : 0 }));
      return new Response(JSON.stringify({ ok: true, lines, restore: [], unresolved: [] }), { status: 200 });
    }
    return new Response("{}", { status: 404 });
  };
  const out = await store.recordAttendance({ guildId: GUILD, actorId: "u-zeus-op", boss: "합성 보스", contentKind: "boss", participants: ids, saleMinor: "100", splitMethod: "sheet_formula" });
  assert.equal(out.calcUnresolved, undefined);
  assert.ok(out.runId);
  const face = await store.getFaceState({ guildId: GUILD, userId: "u-zeus-op", role: "operator" });
  const credit = face.splitPreview.lines.filter((line) => line.characterId).map((line) => line.amount);
  assert.deepEqual(credit, [33, 33, 33]);
  assert.equal(face.splitPreview.remainder, 1);
});
