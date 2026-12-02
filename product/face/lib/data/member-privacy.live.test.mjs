// 2026-12-02 real-sheet run on the preview (D96, SQL 061): a member saw every roster character on 길드관리 › 기여 and
// the other attendees' names on 은행관리 › 입출금. A member gets only their own character's rows from the database
// read; 명단 (the roster) stays whole by min's decision. Operator and approver reads are unchanged.
//
// One sweep over every main area and tab the page knows (lib/query.js), so a new tab cannot leak silently: the payload
// the page gets from face_read, the confirmed-sheet blocks and the CSV export rows a member can reach must not carry
// another character's name (only the roster payload, kind guild_roster, may).
//
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-061 applied (before 061 the member tests fail) and the role guildops_app allowed to log in (local only).
// Synthetic names only; the throwaway guild and its rows are removed.
import assert from "node:assert/strict";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { after, before, test } from "node:test";

import postgres from "postgres";

import { BANK_TABS_ALL, GUILD_TABS, MAIN_AREAS } from "../query.js";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
const ZEUS_GAME = "aaaaaaaa-0001-4000-8000-000000000001";
const MINE = "합성-내캐릭";
const OTHERS = ["합성-둘째", "합성-셋째", "합성-넷째", "합성-다섯째"];
const EXPORT_KINDS = ["participation", "splits", "ledger", "balances"];

let admin = null;
let store = null;
let faceRead = null;
let closeShared = null;
let g = null;

const sha = (text) => createHash("sha256").update(text, "utf8").digest();

before(async () => {
  if (SKIP) return;
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  const pg = await import("./postgres.js");
  closeShared = () => pg.getSql().end?.({ timeout: 1 });
  store = pg.createPostgresStore();
  ({ faceRead } = await import("./read.js"));
  admin = postgres(LOCAL, { max: 1, onnotice: () => {} });
  g = await syntheticGuild();
});

after(async () => {
  try {
    if (admin && g) await cleanup(g);
  } finally {
    if (closeShared) await closeShared();
    if (admin) await admin.end({ timeout: 1 });
  }
});

// A guild with an operator, an approver and a member who owns one of five characters; one posted reward run that all
// five attended (a credit each, a guild remainder) and one support adjustment for another character.
async function syntheticGuild() {
  const slug = `g-priv-${randomBytes(4).toString("hex")}`;
  const [guild] = await admin`
    insert into guildops_v07.guilds (game_id, name, is_demo, slug) values (${ZEUS_GAME}::uuid, ${slug}, false, ${slug}) returning id
  `;
  const users = {};
  const cookies = {};
  for (const role of ["operator", "approver", "member"]) {
    const id = randomUUID();
    await admin`insert into guildops_v07.users (id, display_name) values (${id}::uuid, ${`synthetic-${role}`})`;
    await admin`insert into guildops_v07.memberships (user_id, guild_id, role) values (${id}::uuid, ${guild.id}::uuid, ${role})`;
    const token = randomBytes(24).toString("base64url");
    await admin`
      insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at, last_seen_at)
      values (${id}::uuid, ${sha(token)}, 'invite', now() + interval '1 day', now())
    `;
    users[role] = id;
    cookies[role] = token;
  }
  const characters = {};
  for (const name of [MINE, ...OTHERS]) {
    const owner = name === MINE ? users.member : null;
    const [row] = await admin`
      insert into guildops_v07.characters (game_id, guild_id, name, owner_user_id)
      values (${ZEUS_GAME}::uuid, ${guild.id}::uuid, ${name}, ${owner}) returning id
    `;
    characters[name] = row.id;
  }
  const [event] = await admin`
    insert into guildops_v07.events (guild_id, boss, happened_at)
    values (${guild.id}::uuid, '합성 보스', now() - interval '1 hour')
    returning id
  `;
  for (const id of Object.values(characters)) {
    await admin`
      insert into guildops_v07.participations (guild_id, event_id, character_id, status)
      values (${guild.id}::uuid, ${event.id}::uuid, ${id}::uuid, 'present')
    `;
  }
  await admin`
    update guildops_v07.events set roster_status = 'confirmed', roster_confirmed_by = ${users.operator}::uuid,
      roster_confirmed_at = now()
    where id = ${event.id}::uuid
  `;
  const [run] = await admin`
    insert into guildops_v07.settlement_runs (guild_id, event_id, status, method, budget_minor, remainder_minor, created_by, approved_by)
    values (${guild.id}::uuid, ${event.id}::uuid, 'posted', 'equal_split', 503, 3, ${users.operator}::uuid, ${users.approver}::uuid)
    returning id
  `;
  for (const id of Object.values(characters)) {
    await admin`
      insert into guildops_v07.settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
      values (${guild.id}::uuid, ${run.id}::uuid, ${id}::uuid, 100, 'credit')
    `;
    await admin`
      insert into guildops_v07.ledger_entries (guild_id, run_id, character_id, amount_minor, kind, created_by)
      values (${guild.id}::uuid, ${run.id}::uuid, ${id}::uuid, 100, 'credit', ${users.approver}::uuid)
    `;
  }
  await admin`
    insert into guildops_v07.settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
    values (${guild.id}::uuid, ${run.id}::uuid, null, 3, 'remainder')
  `;
  await admin`
    insert into guildops_v07.ledger_entries (guild_id, run_id, character_id, amount_minor, kind, created_by)
    values (${guild.id}::uuid, ${run.id}::uuid, null, 3, 'remainder', ${users.approver}::uuid)
  `;
  await admin`
    insert into guildops_v07.ledger_entries (guild_id, run_id, character_id, amount_minor, kind, created_by)
    values (${guild.id}::uuid, ${run.id}::uuid, ${characters[OTHERS[0]]}::uuid, 7, 'adjustment', ${users.approver}::uuid)
  `;
  await admin`
    insert into guildops_v07.ledger_entries (guild_id, run_id, character_id, amount_minor, kind, created_by)
    values (${guild.id}::uuid, ${run.id}::uuid, ${characters[MINE]}::uuid, 5, 'adjustment', ${users.approver}::uuid)
  `;
  // A guild-level line with no character: no name to hide, so everyone sees it (label = kind).
  await admin`
    insert into guildops_v07.ledger_entries (guild_id, run_id, character_id, amount_minor, kind, created_by)
    values (${guild.id}::uuid, ${run.id}::uuid, null, 2, 'adjustment', ${users.approver}::uuid)
  `;
  return { slug, guildId: guild.id, users, cookies, characters };
}

async function cleanup({ guildId, users }) {
  const ids = Object.values(users);
  await admin`delete from guildops_v07.ledger_entries where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.settlement_lines where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.settlement_runs where guild_id = ${guildId}::uuid`;
  await admin`update guildops_v07.events set roster_status = 'draft' where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.participations where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.events where guild_id = ${guildId}::uuid`;
  for (const table of ["rm_character_day", "rm_character_bank", "rm_character_power", "rm_guild_day", "rm_guild_version"]) {
    await admin`delete from ${admin("guildops_v07." + table)} where guild_id = ${guildId}::uuid`;
  }
  await admin`delete from guildops_v07.characters where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.memberships where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.sessions where user_id = any(${ids}::uuid[])`;
  await admin`delete from guildops_v07.users where id = any(${ids}::uuid[])`;
  await admin`delete from guildops_v07.guilds where id = ${guildId}::uuid`;
}

async function readAs(role, area, tab) {
  const { payload } = await faceRead({
    store,
    backend: "postgres",
    skipCache: true,
    cookieValue: g.cookies[role],
    guild: g.slug,
    area,
    tab,
    period: "7d",
  });
  assert.equal(payload.ok, true, `${role} ${area}/${tab}`);
  return payload;
}

function screens() {
  const out = [];
  for (const area of MAIN_AREAS) {
    if (area === "guild") for (const [tab] of GUILD_TABS) out.push([area, tab]);
    else if (area === "bank") for (const [tab] of BANK_TABS_ALL) out.push([area, tab]);
    else out.push([area, null]);
  }
  return out;
}

function leaked(value) {
  const text = JSON.stringify(value ?? null);
  return OTHERS.filter((name) => text.includes(name));
}

test("member: no other character's name on any main area or tab (명단 aside)", { skip: SKIP }, async () => {
  const swept = [];
  for (const [area, tab] of screens()) {
    const payload = await readAs("member", area, tab);
    assert.equal(payload.role, "member");
    // 명단 stays fully visible (min, 2026-12-02); the page maps unknown guild tabs (분배 비율) to that read too.
    if (payload.data?.kind === "guild_roster") continue;
    assert.deepEqual(leaked(payload), [], `face_read ${area}/${tab ?? "-"} (${payload.data?.kind})`);
    swept.push(`${area}/${tab ?? "-"}`);
  }
  assert.ok(swept.includes("guild/contribution") && swept.includes("bank/ledger") && swept.includes("bank/support"));
  const bound = await store.bindingScreens({ guildId: g.slug, userId: g.users.member });
  assert.deepEqual(leaked(bound), [], "binding_screen_read");
  for (const kind of EXPORT_KINDS) {
    const rows = await store.exportRows(g.slug, g.users.member, kind, "all");
    assert.deepEqual(leaked(rows), [], `export_rows ${kind}`);
  }
});

test("member: 기여 is the member's own character only", { skip: SKIP }, async () => {
  const payload = await readAs("member", "guild", "contribution");
  assert.equal(payload.data.kind, "guild_contribution");
  assert.deepEqual(payload.data.rows.map((row) => row.name), [MINE]);
  assert.equal(payload.data.rows[0].attend_n, 1);
  assert.equal(payload.data.rows[0].share_minor, 100);
});

test("member: 입출금 and 지원 carry only the member's own ledger lines", { skip: SKIP }, async () => {
  const ledger = await readAs("member", "bank", "ledger");
  assert.deepEqual(ledger.data.rows.map((row) => [row.label, row.amount_minor]), [[MINE, 100]]);
  const support = await readAs("member", "bank", "support");
  assert.deepEqual(support.data.rows.map((row) => [row.label, row.amount_minor]), [["adjustment", 2], [MINE, 5]]);
  // The guild remainder line (no name) is still there for everyone, and the guild totals are unchanged.
  const warehouse = await readAs("member", "bank", "warehouse");
  assert.deepEqual(warehouse.data.rows.map((row) => [row.label, row.amount_minor]), [["remainder", 3]]);
  assert.equal(ledger.data.totals.posted_in_range_minor, 500);
});

test("member: 명단 still lists the whole roster", { skip: SKIP }, async () => {
  const roster = await readAs("member", "guild", "roster");
  assert.deepEqual(roster.data.rows.map((row) => row.name).sort(), [MINE, ...OTHERS].sort());
});

test("operator and approver still see every character on 기여, 입출금 and 지원", { skip: SKIP }, async () => {
  for (const role of ["operator", "approver"]) {
    const contribution = await readAs(role, "guild", "contribution");
    assert.deepEqual(contribution.data.rows.map((row) => row.name).sort(), [MINE, ...OTHERS].sort(), role);
    const ledger = await readAs(role, "bank", "ledger");
    assert.deepEqual(ledger.data.rows.map((row) => row.label).sort(), [MINE, ...OTHERS].sort(), role);
    const support = await readAs(role, "bank", "support");
    assert.deepEqual(support.data.rows.map((row) => row.label).sort(), [MINE, OTHERS[0], "adjustment"].sort(), role);
  }
});

test("a member without a character gets no 기여 rows and no ledger lines", { skip: SKIP }, async () => {
  await admin`update guildops_v07.characters set owner_user_id = null where guild_id = ${g.guildId}::uuid`;
  try {
    const contribution = await readAs("member", "guild", "contribution");
    assert.deepEqual(contribution.data.rows, []);
    const ledger = await readAs("member", "bank", "ledger");
    assert.deepEqual(ledger.data.rows, []);
    const support = await readAs("member", "bank", "support");
    assert.deepEqual(support.data.rows.map((row) => row.label), ["adjustment"]);
  } finally {
    await admin`
      update guildops_v07.characters set owner_user_id = ${g.users.member}::uuid
      where guild_id = ${g.guildId}::uuid and name = ${MINE}
    `;
  }
});
