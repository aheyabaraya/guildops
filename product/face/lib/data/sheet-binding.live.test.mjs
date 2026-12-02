// 2026-12-01 (SQL 048) on a real database: a fresh guild whose upload was confirmed gets its screens and its roster.
//   the work server's store (ingest_job_store_power, ingest_job_store_binding) -> bindingScreens (the gate is ready,
//   so the fresh-guild banner goes) -> sheetCandidates on 명단 (staff only) -> 모두 추가 (operator only) ->
//   characters with the sheet's combat power.
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-048 applied and the role guildops_app allowed to log in (local only).
// Synthetic names only; the throwaway guild and its rows are removed.
import assert from "node:assert/strict";
import { randomBytes, randomUUID } from "node:crypto";
import { after, test } from "node:test";

import postgres from "postgres";

import { guildGate } from "../fresh-guild.js";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
const ZEUS_GAME = "aaaaaaaa-0001-4000-8000-000000000001";
const HASH = "a".repeat(64);
const DEF = "b".repeat(64);

let admin = null;
let closeShared = null;
after(async () => {
  if (closeShared) await closeShared();
  if (admin) await admin.end({ timeout: 1 });
});

async function setup() {
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  const { createPostgresStore, getSql } = await import("./postgres.js");
  closeShared = () => getSql().end?.({ timeout: 1 });
  admin = admin || postgres(LOCAL, { max: 1, onnotice: () => {} });
  return createPostgresStore();
}

async function freshGuild() {
  const slug = `g-fresh-${randomBytes(4).toString("hex")}`;
  const [guild] = await admin`
    insert into guildops_v07.guilds (game_id, name, is_demo, slug) values (${ZEUS_GAME}::uuid, ${slug}, false, ${slug}) returning id
  `;
  const users = {};
  for (const role of ["operator", "approver", "member"]) {
    const id = randomUUID();
    await admin`insert into guildops_v07.users (id, display_name) values (${id}::uuid, ${`synthetic-${role}`})`;
    await admin`insert into guildops_v07.memberships (user_id, guild_id, role) values (${id}::uuid, ${guild.id}::uuid, ${role})`;
    users[role] = id;
  }
  return { slug, guildId: guild.id, users };
}

async function confirmedUpload({ guildId, users }) {
  const [job] = await admin`
    insert into guildops_v07.ingest_jobs (guild_id, game, workbook_ref, actor, status, confirmed_hash)
    values (${guildId}::uuid, 'zeus', 'ingest_files:none', ${users.operator}, 'confirmed', ${HASH}) returning id
  `;
  const power = {
    tab: "길드원",
    column: "B",
    header: "장비 점수",
    rows: [
      { name: "합성-가", cell: "B2", value: 1500, reason: null },
      { name: "합성-나", cell: "B3", value: 2500, reason: null },
    ],
  };
  await admin`select guildops_v07.ingest_job_store_power(${job.id}::uuid, ${admin.json(power)}::jsonb)`;
  const payload = {
    binding_hash: HASH,
    definition_hash: DEF,
    item_count: 1,
    unplaced: 0,
    results: [],
    inputs: [
      ["길드원", 1, 1, "text", null, "닉네임"],
      ["길드원", 1, 2, "text", null, "장비 점수"],
      ["길드원", 2, 1, "text", null, "합성-가"],
      ["길드원", 2, 2, "number", 1500, null],
      ["길드원", 3, 1, "text", null, "합성-나"],
      ["길드원", 3, 2, "number", 2500, null],
    ],
    items: [
      { id: "in:길드원!A1:B3", type: "input_range", tab: "길드원", cells: "A1:B3", r1: 1, c1: 1, r2: 3, c2: 2, decision: "keep", slot: "guild.roster", feature: null, part: "input", screen: "guild/roster" },
    ],
    roster: { source: "roster_slot", names: [{ name: "합성-가", tab: "길드원", cell: "A2" }, { name: "합성-나", tab: "길드원", cell: "A3" }] },
  };
  const [out] = await admin`select guildops_v07.ingest_job_store_binding(${job.id}::uuid, ${admin.json(payload)}::jsonb) as r`;
  return { jobId: job.id, stored: out.r };
}

async function cleanup({ guildId, users }) {
  for (const table of [
    "combat_power_snapshots", "combat_power_sheet_gaps", "roster_candidates", "characters", "service_bindings", "calc_results",
    "calc_inputs", "calc_definitions", "audit_events", "ingest_jobs", "memberships", "rm_guild_version", "rm_guild_day",
  ]) {
    await admin`delete from ${admin(`guildops_v07.${table}`)} where guild_id = ${guildId}::uuid`;
  }
  await admin`delete from guildops_v07.users where id = any(${Object.values(users)}::uuid[])`;
  await admin`delete from guildops_v07.guilds where id = ${guildId}::uuid`;
}

test("a confirmed upload fills a fresh guild's screens, and only the operator turns its names into characters", { skip: SKIP }, async () => {
  const store = await setup();
  const guild = await freshGuild();
  try {
    const { slug, users } = guild;
    // Before: nothing behind the screens. Staff get the fresh-guild page, a member gets the empty notice.
    const empty = await store.bindingScreens({ guildId: slug, userId: users.operator });
    assert.equal(empty.blocks.length, 0);
    assert.equal(guildGate({ guild: slug, role: "operator", live: false, hasBound: Boolean(empty.blocks.length) }), "fresh");

    const { stored } = await confirmedUpload(guild);
    assert.equal(stored.candidates, 2);
    const staffBound = await store.bindingScreens({ guildId: slug, userId: users.operator });
    assert.ok(staffBound.blocks.length > 0, "the confirmed sheet reaches the staff screens");
    assert.equal(staffBound.member_scope, null, "staff keep every row");
    assert.equal(guildGate({ guild: slug, role: "operator", live: false, hasBound: Boolean(staffBound.blocks.length) }), "ready"); // the banner goes
    // D96 (SQL 051): this member has no character yet, so no sheet table reaches them; the kept tables are only counted
    // by screen, which still tells the page a sheet is confirmed (features/shell/view.js hasBound), not the empty notice.
    const bound = await store.bindingScreens({ guildId: slug, userId: users.member });
    assert.equal(bound.blocks.length, 0, "a member without a character gets no sheet table (D96)");
    assert.equal(JSON.stringify(bound).includes("합성-"), false, "no sheet name reaches the member");
    assert.equal(bound.member_scope.character, false);
    assert.ok(bound.member_scope.hidden_screens.includes("guild/roster"), "the kept table is counted by screen");
    assert.equal(guildGate({ guild: slug, role: "member", live: false, hasBound: Boolean(bound.member_scope.hidden_screens.length) }), "ready");

    // 명단: staff see the sheet names; nothing is a character yet (D93).
    const names = await store.sheetCandidates({ guildId: slug, userId: users.approver });
    assert.deepEqual(names.map((row) => [row.name, row.sheet_tab, row.sheet_cell]), [["합성-가", "길드원", "A2"], ["합성-나", "길드원", "A3"]]);
    assert.deepEqual(await store.sheetCandidates({ guildId: slug, userId: users.member }), []);
    const before = await admin`select count(*)::int as n from guildops_v07.characters where guild_id = ${guild.guildId}::uuid`;
    assert.equal(before[0].n, 0);

    for (const role of ["approver", "member"]) {
      await assert.rejects(store.approveSheetCandidates({ guildId: slug, actorId: users[role] }), (err) => err.code === "not_operator");
    }
    const out = await store.approveSheetCandidates({ guildId: slug, actorId: users.operator });
    assert.deepEqual(out, { ok: true, approved: 2, skippedMember: 0, powerAttached: 2 });
    const power = await store.rosterPower({ guildId: slug, userId: users.member });
    assert.deepEqual(power.characters.map((row) => [row.value, row.source, row.sheet_cell]).sort(), [[1500, "sheet", "B2"], [2500, "sheet", "B3"]]);
    assert.deepEqual(await store.sheetCandidates({ guildId: slug, userId: users.operator }), []);
  } finally {
    await cleanup(guild);
  }
});
