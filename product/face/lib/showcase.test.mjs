// D107 (min 2026-12-02): the public showcase. /try/enter gives a short session for one fixed showcase user of
// g-showcase only; that session is 401/403 everywhere else; per-IP and per-day caps refuse the N+1th session; the
// model calls in the showcase have daily counts; the home page links to /try, not to the fixture-only /g/g-demo.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";

import { resolveGuildAccess, resolveWriteAccess } from "./data/access.js";
import { SHOWCASE_USERS, resetFixtureStore } from "./data/fixture.js";
import { createPostgresStore, setSqlForTest } from "./data/postgres.js";
import { hash, readSession } from "./data/session.js";
import { getStore } from "./data/store.js";
import { invitesPost, membersPost } from "./member-link-routes.js";
import { showcasePost, SHOWCASE_LANDING } from "./showcase-flow.js";
import { SHOWCASE, showcaseModelGate, takeShowcaseQuota } from "./showcase.js";

const ENV_KEYS = [
  "GUILDOPS_SHOWCASE_SESSIONS_PER_IP",
  "GUILDOPS_SHOWCASE_SESSIONS_PER_DAY",
  "GUILDOPS_SHOWCASE_CHAT_PER_DAY",
  "GUILDOPS_SHOWCASE_SHEETS_PER_DAY",
  "GUILDOPS_SHOWCASE_SCREENSHOTS_PER_DAY",
  "GUILDOPS_SHOWCASE_SHEET_BYTES",
  "GUILDOPS_FACE_DEV_ROLE",
];
const saved = {};

beforeEach(() => {
  for (const key of ENV_KEYS) saved[key] = process.env[key];
  process.env.GUILDOPS_FACE_DEV_ROLE = "0"; // no role-hint shortcut: only the session decides
  resetFixtureStore();
});

afterEach(() => {
  for (const key of ENV_KEYS) {
    if (saved[key] === undefined) delete process.env[key];
    else process.env[key] = saved[key];
  }
  setSqlForTest(null);
});

function enter(role, { ip = "203.0.113.7", origin = "http://127.0.0.1:3456" } = {}) {
  const body = new FormData();
  body.set("role", role);
  return new Request("http://127.0.0.1:3456/try/enter", {
    method: "POST",
    headers: { origin, host: "127.0.0.1:3456", "x-forwarded-for": ip },
    body,
  });
}

function tokenOf(response) {
  const cookie = response.headers.get("set-cookie") || "";
  const match = cookie.match(/go_session=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

for (const role of ["operator", "approver", "member"]) {
  test(`/try ${role}: a session for the ${role} of g-showcase only, 401/403 on every other guild`, async () => {
    const response = await showcasePost(enter(role));
    assert.equal(response.status, 303);
    assert.equal(response.headers.get("location"), SHOWCASE_LANDING[role]);
    assert.match(response.headers.get("set-cookie"), /Max-Age=7200/);
    const token = tokenOf(response);
    assert.ok(token);

    const store = getStore();
    const session = await readSession(store, token);
    assert.equal(session.provider, "showcase");
    assert.equal(session.userId, SHOWCASE_USERS[role]);
    assert.ok(new Date(session.expiresAt).getTime() <= Date.now() + 2 * 3600 * 1000 + 1000);

    const inside = await resolveGuildAccess({ guildId: SHOWCASE, cookieValue: token });
    assert.equal(inside.ok, true);
    assert.equal(inside.role, role);
    assert.equal(inside.readOnly, false);
    for (const other of ["g-zeus", "g-lords", "g-hit", "g-hit2", "bbbbbbbb-0001-4000-8000-000000000001"]) {
      const read = await resolveGuildAccess({ guildId: other, cookieValue: token });
      assert.equal(read.ok, false, `${other} must refuse`);
      assert.ok([401, 403].includes(read.status), `${other} answered ${read.status}`);
      const write = await resolveWriteAccess({ guildId: other, cookieValue: token, roles: ["operator", "approver", "member"] });
      assert.equal(write.ok, false);
      assert.ok([401, 403].includes(write.status));
    }
  });
}

test("/try refuses a cross-origin post and an unknown role, and makes no session", async () => {
  const cross = await showcasePost(enter("operator", { origin: "https://evil.example" }));
  assert.equal(cross.status, 403);
  assert.equal(cross.headers.get("set-cookie"), null);
  const bad = await showcasePost(enter("admin"));
  assert.equal(bad.status, 400);
  assert.equal(bad.headers.get("set-cookie"), null);
  assert.equal(getStore().state.sessions.length, 0);
});

test("per-IP cap: the N+1th showcase session from one address is refused (429), another address still enters", async () => {
  process.env.GUILDOPS_SHOWCASE_SESSIONS_PER_IP = "2";
  assert.equal((await showcasePost(enter("member"))).status, 303);
  assert.equal((await showcasePost(enter("operator"))).status, 303);
  const third = await showcasePost(enter("approver"));
  assert.equal(third.status, 429);
  assert.equal(third.headers.get("set-cookie"), null);
  assert.equal((await showcasePost(enter("approver", { ip: "198.51.100.9" }))).status, 303);
});

test("per-day cap: the N+1th showcase session of the day is refused for every address", async () => {
  process.env.GUILDOPS_SHOWCASE_SESSIONS_PER_DAY = "2";
  assert.equal((await showcasePost(enter("member", { ip: "192.0.2.1" }))).status, 303);
  assert.equal((await showcasePost(enter("member", { ip: "192.0.2.2" }))).status, 303);
  const full = await showcasePost(enter("member", { ip: "192.0.2.3" }));
  assert.equal(full.status, 429);
});

test("model caps: the N+1th chat turn, sheet and screenshot in the showcase are refused; other guilds never count", async () => {
  process.env.GUILDOPS_SHOWCASE_CHAT_PER_DAY = "2";
  process.env.GUILDOPS_SHOWCASE_SHEETS_PER_DAY = "1";
  process.env.GUILDOPS_SHOWCASE_SCREENSHOTS_PER_DAY = "1";
  const store = getStore();
  const session = { userId: SHOWCASE_USERS.operator, provider: "showcase" };
  assert.equal(await showcaseModelGate(store, { guildId: SHOWCASE, session, kind: "chat" }), null);
  assert.equal(await showcaseModelGate(store, { guildId: SHOWCASE, session, kind: "chat" }), null);
  assert.equal(await showcaseModelGate(store, { guildId: SHOWCASE, session, kind: "chat" }), "quota");
  assert.equal(await showcaseModelGate(store, { guildId: SHOWCASE, session, kind: "sheet", size: 2048 }), null);
  assert.equal(await showcaseModelGate(store, { guildId: SHOWCASE, session, kind: "sheet", size: 2048 }), "quota");
  assert.equal(await showcaseModelGate(store, { guildId: SHOWCASE, session, kind: "screenshot" }), null);
  assert.equal(await showcaseModelGate(store, { guildId: SHOWCASE, session, kind: "screenshot" }), "quota");
  // A real guild's operator: never counted, never refused.
  const zeus = { userId: "u-zeus-op", provider: "invite" };
  for (let i = 0; i < 5; i += 1) assert.equal(await showcaseModelGate(store, { guildId: "g-zeus", session: zeus, kind: "chat" }), null);
  assert.equal(store.state.showcaseUsage && Object.keys(store.state.showcaseUsage).some((key) => key.startsWith("g-zeus")), false);
});

test("the showcase sheet is small: a file over the byte cap is refused before any quota is used", async () => {
  process.env.GUILDOPS_SHOWCASE_SHEET_BYTES = "1000";
  const store = getStore();
  const session = { userId: SHOWCASE_USERS.operator, provider: "showcase" };
  assert.equal(await showcaseModelGate(store, { guildId: SHOWCASE, session, kind: "sheet", size: 5000 }), "sheet_too_big");
  assert.equal(Object.keys(store.state.showcaseUsage || {}).length, 0);
});

test("a store without 067 refuses showcase model calls (fail closed) and passes other guilds", async () => {
  const bare = { getGuild: async (id) => ({ id, isShowcase: id === SHOWCASE }) };
  assert.equal((await takeShowcaseQuota(bare, { guild: { id: SHOWCASE, isShowcase: true }, userId: "x", kind: "chat" })).ok, false);
  assert.equal((await takeShowcaseQuota(bare, { guild: { id: "g-zeus", isShowcase: false }, userId: "x", kind: "chat" })).ok, true);
});

test("the showcase refuses invites and member link changes, so the shared guild stays as seeded", async () => {
  const response = await showcasePost(enter("operator"));
  const token = tokenOf(response);
  const form = (fields) => {
    const body = new FormData();
    for (const [key, value] of Object.entries(fields)) body.set(key, value);
    return new Request(`http://127.0.0.1:3456/g/${SHOWCASE}/x`, {
      method: "POST",
      headers: { origin: "http://127.0.0.1:3456", host: "127.0.0.1:3456", cookie: `go_session=${token}` },
      body,
    });
  };
  const context = { params: Promise.resolve({ guild: SHOWCASE }) };
  const invite = await invitesPost(form({ invite_role: "member" }), context);
  assert.equal(invite.status, 403);
  assert.equal(getStore().state.invites.length, 0);
  const unlink = await membersPost(form({ action: "unlink", character_id: "c-show-alpha", confirm_unlink: "yes" }), context);
  assert.equal(unlink.status, 403);
  const member = getStore().state.memberships.find((row) => row.userId === SHOWCASE_USERS.member);
  assert.equal(member.characterId, "c-show-alpha");
});

test("the postgres store answers the 067 refusals as reasons, not as a thrown v07_query_failed", async () => {
  for (const [raised, reason] of [["rate_limited", "rate_limited"], ["showcase_full", "showcase_full"], ["showcase_off", "showcase_off"]]) {
    const sql = () => Promise.resolve([]);
    sql.begin = async () => {
      throw new Error(raised);
    };
    setSqlForTest(sql);
    const out = await createPostgresStore().createShowcaseSession({
      role: "member", sessionHash: hash("t"), expiresAt: new Date(), ipHash: hash("ip"), ipDayLimit: 1, dayLimit: 1,
    });
    assert.deepEqual(out, { ok: false, reason });
  }
});

test("the home page links to /try, not to the fixture-only /g/g-demo (production 401)", () => {
  const source = readFileSync(new URL("../app/page.js", import.meta.url), "utf8");
  assert.doesNotMatch(source, /g-demo|\/g\/\$\{DEMO\}/);
  assert.match(source, /href="\/try"/);
});

test("the face never writes the showcase flag (067: the app role only reads guilds)", () => {
  const files = ["lib/data/postgres.js", "lib/data/fixture.js", "lib/showcase.js", "lib/showcase-flow.js"];
  for (const file of files) {
    const text = readFileSync(new URL(`../${file}`, import.meta.url), "utf8");
    assert.doesNotMatch(text, /update\s+guildops_v07\.guilds/i, file);
    assert.doesNotMatch(text, /set\s+is_showcase/i, file);
  }
});
