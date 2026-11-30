import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { resolveAdminAccess, resolveGuildAccess, resolveWriteAccess } from "./access.js";
import { sameOrigin } from "./csrf.js";
import { DEMO, createFixtureStore } from "./fixture.js";
import {
  allowDevRoleOverride,
  createSession,
  hash,
  readSession,
  requireGuildRole,
  revokeSession,
  sessionCookieName,
  sessionCookieOptions,
} from "./session.js";

function restoreEnv(key, value) {
  if (value === undefined) delete process.env[key];
  else process.env[key] = value;
}

function collectStrings(value, out = []) {
  if (value == null) return out;
  if (typeof value === "string") {
    out.push(value);
    return out;
  }
  if (Buffer.isBuffer(value)) {
    out.push(value.toString("utf8"), value.toString("hex"), value.toString("base64url"));
    return out;
  }
  if (Array.isArray(value) || (typeof value === "object" && value.constructor === Object)) {
    for (const item of Object.values(value)) collectStrings(item, out);
    return out;
  }
  if (typeof value === "object") {
    for (const item of Object.values(value)) collectStrings(item, out);
  }
  return out;
}

const ORIG_ENV = {
  NODE_ENV: process.env.NODE_ENV,
  GUILDOPS_FACE_DEV_ROLE: process.env.GUILDOPS_FACE_DEV_ROLE,
  GUILDOPS_FACE_BACKEND: process.env.GUILDOPS_FACE_BACKEND,
};

afterEach(() => {
  restoreEnv("NODE_ENV", ORIG_ENV.NODE_ENV);
  restoreEnv("GUILDOPS_FACE_DEV_ROLE", ORIG_ENV.GUILDOPS_FACE_DEV_ROLE);
  restoreEnv("GUILDOPS_FACE_BACKEND", ORIG_ENV.GUILDOPS_FACE_BACKEND);
});

test("raw invite and session tokens are stored only as hashes", async () => {
  const store = createFixtureStore();
  const created = await store.createInvite({
    guildId: "g-zeus",
    createdBy: "u-zeus-op",
    role: "member",
  });
  const token = await createSession(store, "u-zeus-mem");
  const dump = store.dump();
  const strings = collectStrings(dump);
  assert.ok(!strings.includes(created.token));
  assert.ok(!strings.includes(token));
  assert.equal(
    dump.invites.some((row) => Buffer.compare(row.codeHash, hash(created.token)) === 0),
    true,
  );
  assert.equal(
    dump.sessions.some((row) => Buffer.compare(row.tokenHash, hash(token)) === 0),
    true,
  );
});

test("expired or revoked session is the same as no session", async () => {
  const store = createFixtureStore();
  const token = await createSession(store, "u-zeus-mem");
  const live = await readSession(store, token);
  assert.ok(live);
  await revokeSession(store, live);
  assert.equal(await readSession(store, token), null);

  await store.insertSession({
    userId: "u-zeus-mem",
    tokenHash: hash("expired-token"),
    provider: "invite",
    expiresAt: new Date(Date.now() - 1000),
  });
  assert.equal(await readSession(store, "expired-token"), null);
  const access = await resolveGuildAccess({
    guildId: "g-zeus",
    cookieValue: "expired-token",
    store,
  });
  assert.equal(access.status, 401);
});

test("member of guild A cannot read guild B", async () => {
  const store = createFixtureStore();
  const token = await createSession(store, "u-zeus-mem");
  const session = await readSession(store, token);
  const other = await requireGuildRole(store, session, "g-lords", ["member", "operator", "approver"]);
  assert.equal(other.ok, false);
  assert.equal(other.status, 403);
  const home = await store.getHome("g-lords", null, "7d");
  assert.equal(home, null);
});

test("invite redeemed twice is refused and expired invite is refused", async () => {
  const store = createFixtureStore();
  const created = await store.createInvite({
    guildId: "g-zeus",
    createdBy: "u-zeus-op",
    role: "member",
  });
  const first = await store.redeemInvite(created.token);
  assert.equal(first.ok, true);
  const second = await store.redeemInvite(created.token);
  assert.equal(second.ok, false);

  const expired = await store.createInvite({
    guildId: "g-zeus",
    createdBy: "u-zeus-op",
    role: "member",
    expiresAt: new Date(Date.now() - 1000),
  });
  const refused = await store.redeemInvite(expired.token);
  assert.equal(refused.ok, false);
  assert.equal(refused.reason, "expired");
});

test("production mode ignores ?role=operator", async () => {
  const prevEnv = process.env.NODE_ENV;
  const prevRole = process.env.GUILDOPS_FACE_DEV_ROLE;
  process.env.NODE_ENV = "production";
  delete process.env.GUILDOPS_FACE_DEV_ROLE;
  assert.equal(allowDevRoleOverride(), false);
  const store = createFixtureStore();
  const access = await resolveGuildAccess({
    guildId: "g-zeus",
    roleHint: "operator",
    cookieValue: "",
    store,
  });
  assert.equal(access.ok, false);
  assert.equal(access.status, 401);
  restoreEnv("NODE_ENV", prevEnv);
  restoreEnv("GUILDOPS_FACE_DEV_ROLE", prevRole);
});

test("demo guild is readable without a session and writes are refused", async () => {
  const store = createFixtureStore();
  const access = await resolveGuildAccess({
    guildId: DEMO,
    cookieValue: "",
    store,
  });
  assert.equal(access.ok, true);
  assert.equal(access.role, "member");
  const home = await store.getHome(DEMO, null, "7d");
  assert.ok(home);
  const write = await resolveWriteAccess({
    guildId: DEMO,
    roleHint: "operator",
    cookieValue: "",
    roles: ["operator"],
    store,
  });
  assert.equal(write.ok, false);
  assert.equal(write.status, 403);
});

test("guild roles and missing session cannot open admin usage", async () => {
  const store = createFixtureStore();
  const none = await resolveAdminAccess({ cookieValue: "", store });
  assert.equal(none.ok, false);
  assert.equal(none.status, 404);
  for (const role of ["member", "operator", "approver"]) {
    const access = await resolveAdminAccess({
      roleHint: role,
      cookieValue: "",
      store,
    });
    assert.equal(access.ok, false);
    assert.equal(access.status, 404);
  }
  const admin = await resolveAdminAccess({
    adminHint: true,
    cookieValue: "",
    store,
  });
  assert.equal(admin.ok, true);
});

test("production mode ignores ?admin=1", async () => {
  process.env.NODE_ENV = "production";
  delete process.env.GUILDOPS_FACE_DEV_ROLE;
  assert.equal(allowDevRoleOverride(), false);
  const store = createFixtureStore();
  const access = await resolveAdminAccess({
    adminHint: true,
    cookieValue: "",
    store,
  });
  assert.equal(access.ok, false);
  assert.equal(access.status, 404);
});

test("no session on a non-demo guild is 401", async () => {
  const store = createFixtureStore();
  const access = await resolveGuildAccess({
    guildId: "g-zeus",
    cookieValue: "",
    store,
  });
  assert.equal(access.status, 401);
});

test("production cookie options stay secure even with GUILDOPS_FACE_DEV_ROLE=1", () => {
  process.env.NODE_ENV = "production";
  process.env.GUILDOPS_FACE_DEV_ROLE = "1";
  const options = sessionCookieOptions();
  assert.equal(options.secure, true);
  assert.equal(options.httpOnly, true);
  assert.equal(options.path, "/");
  assert.equal("domain" in options, false);
  assert.equal(sessionCookieName().startsWith("__Host-"), true);
});

test("same-origin CSRF: Origin null from a no-referrer page passes only with Sec-Fetch-Site same-origin", () => {
  const url = "http://localhost:3466/invite";
  const call = (headers) => sameOrigin({ url, headers: new Headers({ host: "localhost:3466", ...headers }) });
  assert.equal(call({ origin: "null", "sec-fetch-site": "same-origin" }), true); // the invite join form (2026-11-30 QA)
  assert.equal(call({ origin: "null", "sec-fetch-site": "cross-site" }), false);
  assert.equal(call({ origin: "null", "sec-fetch-site": "same-site" }), false);
  assert.equal(call({ origin: "null" }), false); // no metadata: refuse rather than guess
  assert.equal(call({ "sec-fetch-site": "cross-site" }), false);
  assert.equal(call({ origin: "http://evil.example", "sec-fetch-site": "same-origin" }), false); // a real Origin wins
});

test("same-origin CSRF accepts matching Origin and rejects a different host", () => {
  const ok = sameOrigin({
    url: "http://127.0.0.1:3456/g/g-zeus/tonight",
    headers: new Headers({ origin: "http://127.0.0.1:3456" }),
  });
  const viaHost = sameOrigin({
    url: "http://localhost:3456/g/g-zeus/tonight",
    headers: new Headers({
      origin: "http://127.0.0.1:3456",
      host: "127.0.0.1:3456",
    }),
  });
  const bad = sameOrigin({
    url: "http://127.0.0.1:3456/g/g-zeus/tonight",
    headers: new Headers({ origin: "http://evil.example" }),
  });
  assert.equal(ok, true);
  assert.equal(viaHost, true);
  assert.equal(bad, false);
});
