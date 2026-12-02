// 067 (D107) on a real database: the showcase flag, the visitor session and its caps, the model-call counter, the
// invite refusal and the reset, through the shipped Postgres store as guildops_app (and the owner for the seed helpers).
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-067 applied and the role guildops_app allowed to log in (local only).
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { after, test } from "node:test";

import postgres from "postgres";

import { hash } from "./session.js";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
const SHOW = "bbbbbbbb-0001-4000-8000-0000000000a1";
const SHOW_OP = "cccccccc-0001-4000-8000-0000000000a1";
const SHOW_MEM = "cccccccc-0001-4000-8000-0000000000a3";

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
  await admin`select guildops_v07.showcase_reset()`;
  await admin`delete from guildops_v07.auth_attempts where kind = 'showcase'`;
  return createPostgresStore();
}

const ip = () => hash(randomBytes(8).toString("hex"));
const session = (store, role, ipHash, limits = {}) =>
  store.createShowcaseSession({
    role,
    sessionHash: hash(randomBytes(16).toString("hex")),
    expiresAt: new Date(Date.now() + 864e5),
    ipHash,
    ipDayLimit: limits.ip ?? 20,
    dayLimit: limits.day ?? 500,
  });

test("the app role cannot set the showcase flag, and the owner cannot set it on any guild but g-showcase", { skip: SKIP }, async () => {
  await setup();
  const app = postgres(APP_DSN, { max: 1, onnotice: () => {} });
  try {
    await assert.rejects(app`update guildops_v07.guilds set is_showcase = true where slug = 'g-zeus'`, /permission denied/);
  } finally {
    await app.end({ timeout: 1 });
  }
  await assert.rejects(admin`update guildops_v07.guilds set is_showcase = true where slug = 'g-zeus'`, /guilds_showcase_synthetic_check/);
  await assert.rejects(admin`update guildops_v07.guilds set is_demo = true where slug = 'g-showcase'`, /guilds_showcase_synthetic_check/);
  const [row] = await admin`select count(*)::int as n from guildops_v07.guilds where is_showcase`;
  assert.equal(row.n, 1);
});

test("a showcase session reaches g-showcase only; per-IP and per-day caps refuse the next one", { skip: SKIP }, async () => {
  const store = await setup();
  const one = await session(store, "operator", ip());
  assert.equal(one.ok, true);
  assert.equal(one.guildId, "g-showcase");
  assert.equal(one.userId, SHOW_OP);
  assert.ok(new Date(one.expiresAt).getTime() <= Date.now() + 2 * 3600 * 1000 + 5000, "clamped to two hours");
  assert.equal((await store.membership(one.userId, "g-showcase")).role, "operator");
  assert.equal(await store.membership(one.userId, "g-zeus"), null);
  assert.equal(await store.getGuild("g-zeus", one.userId), null);
  assert.equal((await store.getGuild("g-showcase", one.userId)).isShowcase, true);

  const same = ip();
  assert.equal((await session(store, "member", same, { ip: 2 })).ok, true);
  assert.equal((await session(store, "member", same, { ip: 2 })).ok, true);
  assert.deepEqual(await session(store, "member", same, { ip: 2 }), { ok: false, reason: "rate_limited" });
  assert.deepEqual(await session(store, "member", ip(), { day: 3 }), { ok: false, reason: "showcase_full" });
});

test("the model-call counter counts the showcase only and refuses the N+1th call of the day", { skip: SKIP }, async () => {
  const store = await setup();
  assert.equal((await store.showcaseQuotaTake({ guildId: "g-showcase", userId: SHOW_OP, kind: "chat", limit: 2 })).ok, true);
  assert.equal((await store.showcaseQuotaTake({ guildId: "g-showcase", userId: SHOW_OP, kind: "chat", limit: 2 })).ok, true);
  assert.equal((await store.showcaseQuotaTake({ guildId: "g-showcase", userId: SHOW_OP, kind: "chat", limit: 2 })).ok, false);
  assert.equal((await store.showcaseQuotaTake({ guildId: "g-showcase", userId: SHOW_OP, kind: "screenshot", limit: 1 })).ok, true);
  const zeus = await store.showcaseQuotaTake({ guildId: "g-zeus", userId: "cccccccc-0001-4000-8000-000000000001", kind: "chat", limit: 0 });
  assert.deepEqual([zeus.ok, zeus.showcase], [true, false]);
  await admin`select guildops_v07.showcase_usage_clear()`;
  assert.equal((await store.showcaseQuotaTake({ guildId: "g-showcase", userId: SHOW_OP, kind: "chat", limit: 2 })).ok, true);
});

test("no invite into the showcase; reset empties g-showcase only and keeps its three users", { skip: SKIP }, async () => {
  await setup();
  await assert.rejects(
    admin`insert into guildops_v07.invites (guild_id, created_by, code_hash, role, expires_at)
          values (${SHOW}, ${SHOW_OP}, ${hash("x")}, 'member', now() + interval '1 day')`,
    /showcase_no_invites/,
  );
  const [game] = await admin`select game_id from guildops_v07.guilds where id = ${SHOW}`;
  await admin`insert into guildops_v07.characters (game_id, guild_id, name) values (${game.game_id}, ${SHOW}, 'synthetic-show-a'), (${game.game_id}, ${SHOW}, 'synthetic-show-b')`;
  await admin`insert into guildops_v07.events (guild_id, game_id, boss, happened_at) values (${SHOW}, ${game.game_id}, 'synthetic-boss', now())`.catch(() => {});
  const linked = await admin`select guildops_v07.showcase_link_characters() as r`;
  assert.deepEqual([linked[0].r.linked, linked[0].r.missing], [2, 1], "two characters: member and operator linked, approver waits");
  const [owner] = await admin`select count(*)::int as n from guildops_v07.characters where guild_id = ${SHOW} and owner_user_id = ${SHOW_MEM}`;
  assert.equal(owner.n, 1);
  const [zeusBefore] = await admin`select count(*)::int as n from guildops_v07.characters where guild_id = guildops_v07.guild_uuid('g-zeus')`;
  const out = await admin`select guildops_v07.showcase_reset() as r`;
  assert.equal(out[0].r.ok, true);
  const [left] = await admin`select count(*)::int as n from guildops_v07.characters where guild_id = ${SHOW}`;
  assert.equal(left.n, 0);
  const [zeusAfter] = await admin`select count(*)::int as n from guildops_v07.characters where guild_id = guildops_v07.guild_uuid('g-zeus')`;
  assert.equal(zeusAfter.n, zeusBefore.n);
  const [members] = await admin`select count(*)::int as n from guildops_v07.memberships where guild_id = ${SHOW}`;
  assert.equal(members.n, 3);
  const again = await admin`select guildops_v07.showcase_reset() as r`;
  assert.equal(again[0].r.ok, true, "reset is idempotent");
});
