import assert from "node:assert/strict";
import { test } from "node:test";

import { createSession } from "./session.js";
import { createFixtureStore } from "./fixture.js";
import { faceRead } from "./read.js";
import { validateFaceRead } from "./validate.js";
import { formatServerTiming } from "./timing.js";

const AREAS = [
  { area: "home", tab: null },
  { area: "guild", tab: "roster" },
  { area: "guild", tab: "raids" },
  { area: "guild", tab: "contribution" },
  { area: "guild", tab: "source" },
  { area: "bank", tab: "split" },
  { area: "bank", tab: "sales" },
  { area: "bank", tab: "ledger" },
  { area: "bank", tab: "support" },
  { area: "bank", tab: "checks" },
  { area: "bank", tab: "warehouse" },
  { area: "memo", tab: null },
];

function moneyRows(data) {
  const rows = [];
  if (!data) return rows;
  for (const row of data.raids || []) rows.push({ state: row.state, amount: row.share_minor });
  for (const row of data.rows || []) {
    if (row.state) rows.push({ state: row.state, amount: row.amount_minor });
  }
  return rows;
}

test("fixture faceRead payloads for every area/tab match the contract", async () => {
  const store = createFixtureStore();
  for (const item of AREAS) {
    const { payload } = await faceRead({
      store,
      guild: "g-zeus",
      area: item.area,
      tab: item.tab,
      period: "7d",
      roleHint: "member",
    });
    await validateFaceRead(payload);
    assert.equal(payload.ok, true);
    assert.equal(payload.v, 2);
    assert.equal(payload.staff, null);
    assert.equal(payload.area, item.area);
    assert.equal(payload.tab, item.tab);
    if (item.area === "home") assert.equal(payload.data.kind, "home");
    if (item.area === "guild" && item.tab === "roster") assert.equal(payload.data.kind, "guild_roster");
    if (item.area === "guild" && item.tab === "raids") assert.equal(payload.data.kind, "guild_raids");
    if (item.area === "guild" && item.tab === "contribution") assert.equal(payload.data.kind, "guild_contribution");
    if (item.area === "guild" && item.tab === "source") assert.equal(payload.data.kind, "guild_source");
    if (item.area === "bank") assert.equal(payload.data.kind, "bank");
    if (item.area === "memo") assert.equal(payload.data.kind, "memo");
  }
});

test("member payload has no settlement_lines, draft fields, or non-posted amounts", async () => {
  const store = createFixtureStore();
  const { payload } = await faceRead({
    store,
    guild: "g-zeus",
    area: "home",
    period: "7d",
    roleHint: "member",
  });
  const json = JSON.stringify(payload);
  assert.equal(json.includes("settlement_lines"), false);
  assert.equal(/"draft"/.test(json), false);
  for (const row of moneyRows(payload.data)) {
    if (row.state !== "posted") assert.equal(row.amount, null);
  }
  const bank = await faceRead({
    store,
    guild: "g-zeus",
    area: "bank",
    tab: "split",
    period: "7d",
    roleHint: "member",
  });
  assert.equal(JSON.stringify(bank.payload).includes("settlement_lines"), false);
  for (const row of moneyRows(bank.payload.data)) {
    if (row.state !== "posted") assert.equal(row.amount, null);
  }
});

test("fail payloads 401/404 still match the contract", async () => {
  const store = createFixtureStore();
  const missing = await faceRead({ store, guild: "g-missing", area: "home", period: "7d" });
  assert.equal(missing.payload.status, 404);
  assert.equal(missing.payload.v, 2);
  assert.equal(missing.payload.staff, null);
  await validateFaceRead(missing.payload);

  const anon = await faceRead({ store, guild: "g-zeus", area: "home", period: "7d" });
  assert.equal(anon.payload.status, 401);
  await validateFaceRead(anon.payload);

  const token = await createSession(store, "u-lords-mem");
  const other = await faceRead({
    store,
    cookieValue: token,
    guild: "g-zeus",
    area: "home",
    period: "7d",
  });
  assert.equal(other.payload.status, 404);
  await validateFaceRead(other.payload);
});

test("postgres faceRead issues exactly one statement and does not begin a transaction", async () => {
  const store = createFixtureStore();
  const { payload } = await faceRead({
    store,
    guild: "g-zeus",
    area: "home",
    period: "7d",
    roleHint: "member",
  });
  let calls = 0;
  let began = false;
  const sql = Object.assign(
    (..._args) => {
      calls += 1;
      return [{ r: payload }];
    },
    {
      begin: async () => {
        began = true;
      },
    },
  );
  const result = await faceRead({
    backend: "postgres",
    sql,
    guild: "g-zeus",
    area: "home",
    tab: null,
    period: "7d",
    cookieValue: "",
    skipCache: true,
  });
  assert.equal(calls, 1);
  assert.equal(result.statements, 1);
  assert.equal(began, false);
  assert.equal(result.payload.ok, true);
});

test("operator faceRead is still one postgres statement and carries staff pending runs", async () => {
  const store = createFixtureStore();
  const member = await faceRead({
    store,
    guild: "g-zeus",
    area: "home",
    period: "7d",
    roleHint: "operator",
  });
  assert.equal(member.payload.v, 2);
  assert.ok(member.payload.staff);
  assert.ok(member.payload.staff.pending_runs.length >= 1);
  let calls = 0;
  const sql = Object.assign(
    (..._args) => {
      calls += 1;
      return [{ r: member.payload }];
    },
    { begin: async () => {} },
  );
  const result = await faceRead({
    backend: "postgres",
    sql,
    guild: "g-zeus",
    area: "home",
    tab: null,
    period: "7d",
    cookieValue: "operator-token",
    skipCache: true,
  });
  assert.equal(calls, 1);
  assert.equal(result.statements, 1);
  assert.equal(result.payload.staff.pending_runs[0].run_id, member.payload.staff.pending_runs[0].run_id);
});

test("Server-Timing formatter prints db duration and statement count", () => {
  assert.equal(
    formatServerTiming({ dbMs: 12.4, statements: 1 }),
    'db;dur=12;desc="face_read", rt;desc="1"',
  );
});

test("D84: raids rows, split rows, and pending runs carry content_kind", async () => {
  const store = createFixtureStore();
  const raids = await faceRead({ store, guild: "g-zeus", area: "guild", tab: "raids", period: "7d", roleHint: "operator" });
  const kinds = new Set(raids.payload.data.rows.map((row) => row.content_kind));
  assert.ok(kinds.has("boss") && kinds.has("siege"));
  const split = await faceRead({ store, guild: "g-zeus", area: "bank", tab: "split", period: "7d", roleHint: "operator" });
  assert.ok(split.payload.data.rows.every((row) => row.content_kind === "boss" || row.content_kind === "siege"));
  assert.ok(raids.payload.staff.pending_runs.every((run) => run.content_kind === "boss" || run.content_kind === "siege"));
});

test("D84: a raids row without content_kind fails the contract", async () => {
  const store = createFixtureStore();
  const { payload } = await faceRead({ store, guild: "g-zeus", area: "guild", tab: "raids", period: "7d", roleHint: "operator" });
  const broken = structuredClone(payload);
  delete broken.data.rows[0].content_kind;
  await assert.rejects(validateFaceRead(broken), /face_read_contract_mismatch/);
  const wrong = structuredClone(payload);
  wrong.data.rows[0].content_kind = "invasion";
  await assert.rejects(validateFaceRead(wrong), /face_read_contract_mismatch/);
});
