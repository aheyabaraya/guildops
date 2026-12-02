// 059 초대로 구성원↔캐릭터 연결 (min 2026-12-02): the invite form's character select, the shipped invite and 명단 routes
// on the fixture store, and the 명단 › 구성원 연결 panel. The Postgres side is lib/data/invite-character.live.test.mjs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { after, before, beforeEach, test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { MemberLinks } from "../features/guild/MemberLinks.js";
import { PICKER_SEARCH_FROM } from "../features/shell/CharacterPicker.js";
import { InviteForm } from "../features/shell/InviteForm.js";
import { cacheHooks } from "./cache.js";
import { ACTOR } from "./fixture.js";
import { resetFixtureStore } from "./data/fixture.js";
import { extrasFromStaff } from "./data/staff.js";
import { getStore } from "./data/store.js";
import { invitePost } from "./invite-flow.js";
import { invitesPost, membersPost } from "./member-link-routes.js";

const FACE = join(dirname(fileURLToPath(import.meta.url)), "..");
const ORIGIN = "http://127.0.0.1:3456";
const revalidate = cacheHooks.revalidateTag;
const savedDb = process.env.GUILDOPS_DATABASE_URL;

before(() => {
  cacheHooks.revalidateTag = async () => {};
  delete process.env.GUILDOPS_DATABASE_URL; // the fixture store, with the dev role hint
});
after(() => {
  cacheHooks.revalidateTag = revalidate;
  if (savedDb !== undefined) process.env.GUILDOPS_DATABASE_URL = savedDb;
});
beforeEach(() => resetFixtureStore());

function addCharacter(id, name, guildId = "g-zeus") {
  getStore().state.characters.push({ id, guildId, name });
}

function post(path, fields) {
  const body = new FormData();
  for (const [key, value] of Object.entries(fields)) body.set(key, value);
  return new Request(`${ORIGIN}${path}`, { method: "POST", body, headers: { origin: ORIGIN, host: "127.0.0.1:3456" } });
}

const ctx = (guild) => ({ params: Promise.resolve({ guild }) });
const render = (props) => renderToStaticMarkup(createElement(InviteForm, { guild: "g-zeus", role: "operator", isAdmin: false, ...props }));
const optionValues = (html) => [...html.matchAll(/<option value="([^"]*)"/g)].map((m) => m[1]);

test("the invite form lists only characters with no owner, plus 나중에 연결", async () => {
  addCharacter("c-new", "synthetic-new");
  const lists = await getStore().memberLinkRead({ guildId: "g-zeus", userId: ACTOR.operator });
  // c-alpha, c-bravo, c-charlie are owned (their members carry them); only the new one is free.
  assert.deepEqual(lists.unowned.map((row) => row.characterId), ["c-new"]);
  const html = render({ characters: lists.unowned });
  const select = html.slice(html.indexOf('name="character_id"'));
  assert.deepEqual(optionValues(select), ["", "c-new"]);
  assert.match(html, /나중에 연결/);
  assert.equal(/c-alpha|synthetic-alpha/.test(html), false);
  assert.match(html, /class="invite-character" data-for-role="member"/);
});

test("the character select is for member invites only: no list, no select; admin's staff roles hide it", () => {
  assert.equal(/name="character_id"/.test(render({ characters: null })), false);
  const admin = render({ isAdmin: true, characters: [{ characterId: "c-x", name: "synthetic-x", power: 1200 }] });
  assert.match(admin, /<option value="approver"/);
  assert.match(admin, /synthetic-x · 전투력 1,200/);
  const css = readFileSync(join(FACE, "app/globals.css"), "utf8");
  assert.match(css, /\.invite-form:has\(select\[name="invite_role"\] option\[value="member"\]:not\(:checked\)\) \.invite-character \{\s*display: none;/);
});

test("a long list gets a search box; a short one does not", () => {
  const many = Array.from({ length: PICKER_SEARCH_FROM + 1 }, (_, i) => ({ characterId: `c-${i}`, name: `synthetic-${i}`, power: null }));
  assert.match(render({ characters: many }), /data-picker-search/);
  assert.equal(/data-picker-search/.test(render({ characters: many.slice(0, 2) })), false);
});

test("the page gives the lists to the operator only", async () => {
  const store = getStore();
  const op = await extrasFromStaff({ role: "operator" }, { store, guild: "g-zeus", userId: ACTOR.operator });
  assert.ok(Array.isArray(op.memberLinks?.unowned));
  const ap = await extrasFromStaff({ role: "approver" }, { store, guild: "g-zeus", userId: ACTOR.approver });
  assert.equal(ap.memberLinks, undefined);
  const view = readFileSync(join(FACE, "features/shell/view.js"), "utf8");
  assert.match(view, /characters=\{extras\?\.memberLinks\?\.unowned \?\? null\}/);
});

test("route: an invite with a free character links the joining member; owned or other-guild characters are refused", async () => {
  addCharacter("c-new", "synthetic-new");
  addCharacter("c-lords-new", "synthetic-lords-new", "g-lords");
  const store = getStore();
  const owned = await invitesPost(post("/g/g-zeus/invites", { role: "operator", invite_role: "member", character_id: "c-alpha" }), ctx("g-zeus"));
  assert.equal(owned.status, 409);
  assert.match(await owned.text(), /이미 다른 사람과 연결됐어요/);
  const foreign = await invitesPost(post("/g/g-zeus/invites", { role: "operator", invite_role: "member", character_id: "c-lords-new" }), ctx("g-zeus"));
  assert.equal(foreign.status, 404);
  assert.equal(store.state.invites.length, 0);

  const ok = await invitesPost(post("/g/g-zeus/invites", { role: "operator", invite_role: "member", character_id: "c-new" }), ctx("g-zeus"));
  assert.equal(ok.status, 200);
  const token = (await ok.text()).match(/\/invite\/([A-Za-z0-9_-]+)/)[1];
  assert.equal(store.state.invites[0].characterId, "c-new");
  const joined = await invitePost(new Request(`${ORIGIN}/invite`, { method: "POST", headers: { origin: ORIGIN, host: "127.0.0.1:3456", cookie: `go_invite=${token}` } }));
  assert.equal(joined.status, 303);
  const member = store.state.memberships.find((row) => row.userId === store.state.invites[0].usedBy);
  assert.equal(member.characterId, "c-new");
});

test("redeem refuses when the invite's character got an owner meanwhile", async () => {
  addCharacter("c-new", "synthetic-new");
  const store = getStore();
  const created = await store.createInvite({ guildId: "g-zeus", createdBy: ACTOR.operator, role: "member", characterId: "c-new" });
  const memberRow = store.state.memberships.find((row) => row.userId === ACTOR.member);
  memberRow.characterId = null;
  const linked = await membersPost(post("/g/g-zeus/members", { role: "operator", action: "link", member_id: ACTOR.member, character_id: "c-new" }), ctx("g-zeus"));
  assert.match(linked.headers.get("location"), /notice=member-linked/);
  const res = await invitePost(new Request(`${ORIGIN}/invite`, { method: "POST", headers: { origin: ORIGIN, host: "127.0.0.1:3456", cookie: `go_invite=${created.token}` } }));
  assert.equal(res.status, 409);
  assert.match(await res.text(), /이 캐릭터는 이미 다른 사람과 연결됐어요\. 총무에게 새 초대를 받아요/);
  assert.equal(store.state.invites[0].usedAt, null);
});

test("route: an operator-made staff invite ignores a character; approver and member cannot link", async () => {
  addCharacter("c-new", "synthetic-new");
  const store = getStore();
  for (const who of ["approver", "member"]) {
    const res = await membersPost(post("/g/g-zeus/members", { role: who, action: "link", member_id: ACTOR.member, character_id: "c-new" }), ctx("g-zeus"));
    assert.equal(res.status, 403);
  }
  assert.equal((store.state.auditEvents || []).length, 0);
  const unconfirmed = await membersPost(post("/g/g-zeus/members", { role: "operator", action: "unlink", character_id: "c-alpha" }), ctx("g-zeus"));
  assert.match(unconfirmed.headers.get("location"), /notice=member-unlink-confirm/);
  assert.equal(store.state.memberships.find((row) => row.userId === ACTOR.member).characterId, "c-alpha");
  const unlinked = await membersPost(post("/g/g-zeus/members", { role: "operator", action: "unlink", character_id: "c-alpha", confirm_unlink: "yes" }), ctx("g-zeus"));
  assert.match(unlinked.headers.get("location"), /notice=member-unlinked/);
  assert.equal(store.state.memberships.find((row) => row.userId === ACTOR.member).characterId, null);
  assert.deepEqual(store.state.auditEvents.map((row) => row.action), ["character_unlinked"]);
});

test("명단 › 구성원 연결: operator only; lists members without a character and the free characters", () => {
  const links = {
    unowned: [{ characterId: "c-new", name: "synthetic-new", power: null }],
    unlinked: [{ userId: "u-1", role: "member", joinedAt: "2026-12-02T05:05:00Z" }],
    linked: [{ characterId: "c-alpha", name: "synthetic-alpha", userId: "u-2", role: "member" }],
  };
  const draw = (role) => renderToStaticMarkup(createElement(MemberLinks, { guild: "g-zeus", role, state: { period: "7d" }, links }));
  for (const role of ["approver", "member"]) assert.equal(draw(role), "");
  const html = draw("operator");
  assert.match(html, /구성원 · 12월 2일 14:05 들어옴/);
  assert.match(html, /action="\/g\/g-zeus\/members"/);
  assert.deepEqual(optionValues(html), ["", "c-new"]);
  assert.match(html, /<input type="checkbox" required="" name="confirm_unlink" value="yes"\/>/);
  assert.match(html, /이름으로 자동 연결하지 않아요/);
});

test("the shipped route files are these handlers", () => {
  assert.match(readFileSync(join(FACE, "app/g/[guild]/invites/route.js"), "utf8"), /return invitesPost\(request, context, \{ roles: \["operator"\] \}\)/);
  assert.match(readFileSync(join(FACE, "app/g/[guild]/members/route.js"), "utf8"), /OPERATOR_ACTIONS = new Set\(\["link", "unlink"\]\)[\s\S]*return membersPost\(request, context, \{ roles: \["operator"\], actions: OPERATOR_ACTIONS \}\)/);
});
