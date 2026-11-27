import assert from "node:assert/strict";
import { test } from "node:test";

import { ADMIN_USER, DEMO, USAGE_FIXTURE, createFixtureStore } from "./fixture.js";
import { createSession, requireAdmin, requireGuildRole } from "./session.js";
import { summarize } from "./usage-query.js";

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

test("usage totals match the fixture rows for the period", async () => {
  const store = createFixtureStore();
  const picked = USAGE_FIXTURE.filter((row) => {
    const day = String(row.createdAt).slice(0, 10);
    return day >= "2026-11-17" && day <= "2026-11-23";
  });
  const expected = summarize(picked);
  const { totals } = await store.usageTotals({ period: "7d", groupBy: "day" });
  assert.equal(totals.calls, expected.calls);
  assert.equal(totals.inputTokens, expected.inputTokens);
  assert.equal(totals.outputTokens, expected.outputTokens);
  assert.equal(Number(totals.costUsd.toFixed(4)), Number(expected.costUsd.toFixed(4)));
});

test("only the synthetic admin isAdmin and guild roles are not", async () => {
  const store = createFixtureStore();
  assert.equal(await store.isAdmin(ADMIN_USER), true);
  assert.equal(await store.isAdmin("u-zeus-mem"), false);
  assert.equal(await store.isAdmin("u-zeus-op"), false);
  assert.equal(await store.isAdmin("u-zeus-ap"), false);
  const member = await store.sessionForRole("g-zeus", "member");
  const admin = await requireAdmin(store, member);
  assert.equal(admin.ok, false);
  assert.equal(admin.status, 404);
  const session = await store.sessionForAdmin();
  const allowed = await requireAdmin(store, session);
  assert.equal(allowed.ok, true);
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
