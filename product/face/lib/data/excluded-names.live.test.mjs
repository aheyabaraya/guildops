// 2026-12-01 (SQL 053, D97) on a real database: the operator excludes a sheet name on 명단, the next confirmed upload
// leaves it out (skipped_excluded), the operator sees it in 제외한 이름 and puts it back (다시 후보로 -> pending); an
// approver or member can do neither. Through the face's own store (lib/data/postgres.js).
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-053 applied and the role guildops_app allowed to log in (local only).
// Synthetic names only; the throwaway guild and its rows are removed.
import assert from "node:assert/strict";
import { randomBytes, randomUUID } from "node:crypto";
import { after, test } from "node:test";

import postgres from "postgres";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
const ZEUS_GAME = "aaaaaaaa-0001-4000-8000-000000000001";
const HASH = "c".repeat(64);
const DEF = "d".repeat(64);
const NAMES = ["합성-제외가", "합성-제외나"];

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

// One confirmed upload of the same two-name sheet, stored the way the work server stores it.
async function confirmedUpload({ guildId, users }) {
  const [job] = await admin`
    insert into guildops_v07.ingest_jobs (guild_id, game, workbook_ref, actor, status, confirmed_hash)
    values (${guildId}::uuid, 'zeus', 'ingest_files:none', ${users.operator}, 'confirmed', ${HASH}) returning id
  `;
  const payload = {
    binding_hash: HASH,
    definition_hash: DEF,
    item_count: 1,
    unplaced: 0,
    results: [],
    inputs: [["길드원", 1, 1, "text", null, "닉네임"], ["길드원", 2, 1, "text", null, NAMES[0]], ["길드원", 3, 1, "text", null, NAMES[1]]],
    items: [
      { id: "in:길드원!A1:A3", type: "input_range", tab: "길드원", cells: "A1:A3", r1: 1, c1: 1, r2: 3, c2: 1, decision: "keep", slot: "guild.roster", feature: null, part: "input", screen: "guild/roster" },
    ],
    roster: { source: "roster_slot", names: NAMES.map((name, i) => ({ name: ` ${name} `, tab: "길드원", cell: `A${i + 2}` })) },
  };
  const [out] = await admin`select guildops_v07.ingest_job_store_binding(${job.id}::uuid, ${admin.json(payload)}::jsonb) as r`;
  return out.r;
}

async function cleanup({ guildId, users }) {
  for (const table of ["roster_candidates", "characters", "service_bindings", "calc_results", "calc_inputs", "calc_definitions", "audit_events", "ingest_jobs", "memberships", "rm_guild_version", "rm_guild_day"]) {
    await admin`delete from ${admin(`guildops_v07.${table}`)} where guild_id = ${guildId}::uuid`;
  }
  await admin`delete from guildops_v07.users where id = any(${Object.values(users)}::uuid[])`;
  await admin`delete from guildops_v07.guilds where id = ${guildId}::uuid`;
}

test("an excluded sheet name stays out of the next upload until the operator puts it back", { skip: SKIP }, async () => {
  const store = await setup();
  const guild = await freshGuild();
  try {
    const { slug, users } = guild;
    assert.equal((await confirmedUpload(guild)).candidates, 2);
    const first = await store.sheetCandidates({ guildId: slug, userId: users.operator });
    const excludedId = first.find((row) => row.name === NAMES[0]).candidate_id;
    await store.decideCandidate({ guildId: slug, actorId: users.operator, candidateId: excludedId, approve: false });

    // The same sheet again: the excluded name is not proposed (exact name after trimming), the pending one as before.
    const second = await confirmedUpload(guild);
    assert.deepEqual([second.candidates, second.skipped_pending, second.skipped_excluded, second.skipped_member], [0, 1, 1, 0]);
    assert.deepEqual((await store.sheetCandidates({ guildId: slug, userId: users.operator })).map((row) => row.name), [NAMES[1]]);

    // Only the operator sees 제외한 이름 and may restore.
    const listed = await store.excludedSheetNames({ guildId: slug, userId: users.operator });
    assert.deepEqual(listed.map((row) => [row.candidate_id, row.name, row.sheet_cell]), [[excludedId, NAMES[0], "A2"]]);
    for (const role of ["approver", "member"]) {
      await assert.rejects(store.excludedSheetNames({ guildId: slug, userId: users[role] }), (err) => err.code === "not_operator");
      await assert.rejects(store.restoreCandidate({ guildId: slug, actorId: users[role], candidateId: excludedId }), (err) => err.code === "not_operator");
    }

    await store.restoreCandidate({ guildId: slug, actorId: users.operator, candidateId: excludedId });
    await assert.rejects(store.restoreCandidate({ guildId: slug, actorId: users.operator, candidateId: excludedId }), (err) => err.code === "candidate_not_excluded");
    assert.deepEqual((await store.sheetCandidates({ guildId: slug, userId: users.operator })).map((row) => row.name), NAMES);
    assert.deepEqual(await store.excludedSheetNames({ guildId: slug, userId: users.operator }), []);
    const chars = await admin`select count(*)::int as n from guildops_v07.characters where guild_id = ${guild.guildId}::uuid`;
    assert.equal(chars[0].n, 0); // a restore never creates a character (D93)
    const audit = await admin`select action from guildops_v07.audit_events where guild_id = ${guild.guildId}::uuid and action like 'candidate_%' order by id`;
    assert.deepEqual(audit.map((row) => row.action), ["candidate_reject", "candidate_restore"]);
  } finally {
    await cleanup(guild);
  }
});
