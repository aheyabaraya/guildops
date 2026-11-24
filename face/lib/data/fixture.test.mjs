import assert from "node:assert/strict";
import { test } from "node:test";

import { DEMO, createFixtureStore } from "./fixture.js";
import { createSession, requireGuildRole } from "./session.js";

test("fixture store keeps memberships and demo guild", async () => {
  const store = createFixtureStore();
  const zeus = await store.getGuild("g-zeus");
  const demo = await store.getGuild(DEMO);
  assert.equal(zeus.isDemo, false);
  assert.equal(demo.isDemo, true);
  const member = await store.membership("u-zeus-mem", "g-zeus");
  assert.equal(member.role, "member");
  const token = await createSession(store, "u-zeus-mem");
  assert.equal(typeof token, "string");
  const session = await store.sessionForRole("g-zeus", "operator");
  const access = await requireGuildRole(store, session, "g-zeus", ["operator"]);
  assert.equal(access.ok, true);
});

test("member cannot pass operator role check", async () => {
  const store = createFixtureStore();
  const session = await store.sessionForRole("g-zeus", "member");
  const tonight = await requireGuildRole(store, session, "g-zeus", ["operator"]);
  const connect = await requireGuildRole(store, session, "g-zeus", ["operator"]);
  const invites = await requireGuildRole(store, session, "g-zeus", ["operator"]);
  const approve = await requireGuildRole(store, session, "g-zeus", ["approver"]);
  assert.equal(tonight.status, 403);
  assert.equal(connect.status, 403);
  assert.equal(invites.status, 403);
  assert.equal(approve.status, 403);
});
