import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { ACTOR } from "./fixture.js";
import { resetFixtureStore } from "./data/fixture.js";
import { createPostgresStore, setSqlForTest } from "./data/postgres.js";
import { getStore } from "./data/store.js";
import { invitePost } from "./invite-flow.js";
import { refusalMessage } from "./refusal.js";

afterEach(() => setSqlForTest(null));

function post(token) {
  return new Request("http://127.0.0.1:3456/invite", {
    method: "POST",
    headers: { origin: "http://127.0.0.1:3456", host: "127.0.0.1:3456", cookie: `__Host-go_invite=${token}; go_invite=${token}` },
  });
}

// The postgres client stand-in whose transaction raises what redeem_invite_create_session raises.
function sqlRaising(message) {
  const sql = () => Promise.resolve([]);
  sql.begin = async () => {
    throw new Error(message);
  };
  return sql;
}

for (const [raised, reason] of [
  ["invite_used", "used"],
  ["invite_expired", "expired"],
  ["invite_invalid", "invalid"],
]) {
  test(`the postgres store answers ${raised} as a refusal, not a thrown v07_query_failed`, async () => {
    setSqlForTest(sqlRaising(raised));
    const out = await createPostgresStore().redeemInviteCreateSession({
      inviteHash: Buffer.from("a"), sessionHash: Buffer.from("b"), expiresAt: new Date(), ipHash: null,
    });
    assert.deepEqual(out, { ok: false, reason });
  });
}

test("an unrelated database failure still throws (only the invite refusals become answers)", async () => {
  setSqlForTest(sqlRaising("connection reset"));
  await assert.rejects(
    createPostgresStore().redeemInviteCreateSession({ inviteHash: Buffer.from("a"), sessionHash: Buffer.from("b"), expiresAt: new Date(), ipHash: null }),
    /v07_query_failed/,
  );
});

test("pressing join on a used invite shows 이미 쓴 초대예요 with a way back, status 409, never 500", async () => {
  setSqlForTest(sqlRaising("invite_used"));
  // The real store (a stand-in client) is what getStore() returns when a database url is set.
  const original = process.env.GUILDOPS_DATABASE_URL;
  process.env.GUILDOPS_DATABASE_URL = "postgres://stand-in/none";
  try {
    const res = await invitePost(post("used-token"));
    assert.equal(res.status, 409);
    const html = await res.text();
    assert.match(refusalMessage(html), /이미 쓴 초대예요/);
    assert.match(html, /href="\/"/);
  } finally {
    if (original === undefined) delete process.env.GUILDOPS_DATABASE_URL;
    else process.env.GUILDOPS_DATABASE_URL = original;
  }
});

test("fixture store: a second redeem of the same invite is the same page (409), and the first one still works", async () => {
  resetFixtureStore();
  const created = await getStore().createInvite({ guildId: "g-zeus", createdBy: ACTOR.operator, role: "member" });
  const first = await invitePost(post(created.token));
  assert.equal(first.status, 303);
  const second = await invitePost(post(created.token));
  assert.equal(second.status, 409);
  assert.match(refusalMessage(await second.text()), /이미 쓴 초대예요/);
});

test("pressing twice: the second press has no invite cookie any more and still gets a page with a way back", async () => {
  const res = await invitePost(new Request("http://127.0.0.1:3456/invite", {
    method: "POST",
    headers: { origin: "http://127.0.0.1:3456", host: "127.0.0.1:3456" },
  }));
  assert.equal(res.status, 403);
  assert.match(await res.text(), /href="\/"/);
});
