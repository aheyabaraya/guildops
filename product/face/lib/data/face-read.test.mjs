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
  assert.equal(member.payload.staff.pending_runs[0].author_name, "synthetic-bravo");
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

test("fixture money figures are read from the ledger and move when a run is posted", async () => {
  const store = createFixtureStore();
  const read = async (area, tab, period, roleHint) =>
    (await faceRead({ store, guild: "g-zeus", area, tab, period, roleHint })).payload.data;

  // seeded posted runs: alpha 300 + bravo 200 on 2026-11-20 (7d and 30d, not the one-day window),
  // and the display row 일 침공: alpha 33 on 2026-11-23 (every window)
  const home7 = await read("home", null, "7d", "member");
  assert.equal(home7.chips.bank_minor, 333);
  assert.equal(home7.chips.share_minor, 333);
  const home1 = await read("home", null, "1d", "member");
  assert.equal(home1.chips.bank_minor, 333, "the balance is a snapshot, not a period sum");
  assert.equal(home1.chips.share_minor, 33, "only the credit dated 2026-11-23 is inside the one-day window");
  const bank = await read("bank", "split", "7d", "member");
  assert.equal(bank.totals.guild_bank_minor, 533);
  assert.equal(bank.totals.remainder_minor, 0);
  assert.equal(bank.totals.posted_in_range_minor, 533);
  assert.equal((await read("bank", "split", "1d", "member")).totals.posted_in_range_minor, 33);

  // the other approver posts the seeded draft (bravo 50, charlie 50): the figures follow
  await store.approveAndPost({ guildId: "g-zeus", actorId: "u-zeus-ap", runId: "run-seed-draft" });
  const after = await read("bank", "split", "1d", "member");
  assert.equal(after.totals.guild_bank_minor, 633);
  assert.equal(after.totals.posted_in_range_minor, 133, "undated rows posted in this session sit on the last day (33 + 100)");
  const bravo = await read("home", null, "1d", "operator");
  assert.equal(bravo.chips.bank_minor, 250);
  assert.equal(bravo.chips.share_minor, 50);
  const bravo7 = await read("home", null, "7d", "operator");
  assert.equal(bravo7.chips.share_minor, 250);
  // alpha is untouched
  assert.equal((await read("home", null, "7d", "member")).chips.bank_minor, 333);
});

test("a withdrawal lowers the balance chip but not the posted share", async () => {
  const store = createFixtureStore();
  await store.requestWithdrawal({ guildId: "g-zeus", actorId: "u-zeus-mem", characterId: "c-alpha", amountMinor: 50 });
  await store.processWithdrawal({ guildId: "g-zeus", actorId: "u-zeus-op", id: store.state.withdrawals[0].id });
  const { payload } = await faceRead({ store, guild: "g-zeus", area: "home", period: "7d", roleHint: "member" });
  assert.equal(payload.data.chips.bank_minor, 283);
  assert.equal(payload.data.chips.share_minor, 333);
});

// D96 (SQL 061): a member's reads carry no other character's name; only 명단 (guild_roster) lists the whole roster.
// The live twin on a real database is member-privacy.live.test.mjs.
test("fixture member reads: no other character's name outside 명단, staff still see the guild", async () => {
  const { ROSTER } = await import("../fixture.js");
  const { BANK_TABS_ALL, GUILD_TABS, MAIN_AREAS } = await import("../query.js");
  const store = createFixtureStore();
  const read = async (role, area, tab) =>
    (await faceRead({ store, guild: "g-zeus", area, tab, period: "30d", roleHint: role })).payload;
  const mine = (await read("member", "home", null)).me.name;
  const others = ROSTER.map((row) => row.name).filter((name) => name !== mine);
  assert.ok(others.length >= 2);
  for (const area of MAIN_AREAS) {
    const tabs = area === "guild" ? GUILD_TABS.map(([id]) => id) : area === "bank" ? BANK_TABS_ALL.map(([id]) => id) : [null];
    for (const tab of tabs) {
      const payload = await read("member", area, tab);
      if (payload.data?.kind === "guild_roster") continue;
      const text = JSON.stringify(payload);
      assert.deepEqual(others.filter((name) => text.includes(name)), [], `${area}/${tab}`);
    }
  }
  assert.deepEqual((await read("member", "guild", "contribution")).data.rows.map((row) => row.name), [mine]);
  for (const role of ["operator", "approver"]) {
    const rows = (await read(role, "guild", "contribution")).data.rows.map((row) => row.name);
    assert.deepEqual(rows.sort(), ROSTER.map((row) => row.name).sort(), role);
  }
});
