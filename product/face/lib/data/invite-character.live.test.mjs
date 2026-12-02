// 2026-12-02 (SQL 059, min "초대로 구성원↔캐릭터 연결") on a real database: an invite made through the shipped route
// with a roster character links the joining member to it; a character of another guild or one already owned is
// refused when the invite is made; redemption refuses when the character got an owner meanwhile; the operator links
// and unlinks a member on 명단 (audited); an approver or member cannot; a member without a character still has no
// "me" in the bank read (the screen's "내 캐릭터가 아직 연결되지 않았어요").
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-059 applied and the role guildops_app allowed to log in (local only).
// Synthetic names only; the throwaway guilds and their rows are removed.
import assert from "node:assert/strict";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { after, before, test } from "node:test";

import postgres from "postgres";

import { cacheHooks } from "../cache.js";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
const ZEUS_GAME = "aaaaaaaa-0001-4000-8000-000000000001";
const ORIGIN = "http://127.0.0.1:3456";

let admin = null;
let store = null;
let routes = null;
let invitePost = null;
let closeShared = null;
const made = [];
const revalidate = cacheHooks.revalidateTag;

before(async () => {
  if (SKIP) return;
  cacheHooks.revalidateTag = async () => {};
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  const pg = await import("./postgres.js");
  closeShared = () => pg.getSql().end?.({ timeout: 1 });
  store = pg.createPostgresStore();
  routes = await import("../member-link-routes.js");
  ({ invitePost } = await import("../invite-flow.js"));
  admin = postgres(LOCAL, { max: 1, onnotice: () => {} });
});

after(async () => {
  cacheHooks.revalidateTag = revalidate;
  if (admin) {
    for (const guild of made) await cleanup(guild);
  }
  if (closeShared) await closeShared();
  if (admin) await admin.end({ timeout: 1 });
});

const sha = (text) => createHash("sha256").update(text, "utf8").digest();

async function freshGuild() {
  const slug = `g-link-${randomBytes(4).toString("hex")}`;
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
  for (const name of ["합성-가", "합성-나", "합성-다", "합성-라"]) {
    const [row] = await admin`
      insert into guildops_v07.characters (game_id, guild_id, name) values (${ZEUS_GAME}::uuid, ${guild.id}::uuid, ${name}) returning id
    `;
    characters[name] = row.id;
  }
  const out = { slug, guildId: guild.id, users, cookies, characters };
  made.push(out);
  return out;
}

async function cleanup({ guildId }) {
  const owners = await admin`select owner_user_id as id from guildops_v07.characters where guild_id = ${guildId}::uuid and owner_user_id is not null`;
  const members = await admin`select user_id as id from guildops_v07.memberships where guild_id = ${guildId}::uuid`;
  const ids = [...new Set([...owners, ...members].map((row) => row.id))];
  await admin`delete from guildops_v07.audit_events where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.invites where guild_id = ${guildId}::uuid`;
  await admin`update guildops_v07.characters set owner_user_id = null where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.characters where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.memberships where guild_id = ${guildId}::uuid`;
  await admin`delete from guildops_v07.sessions where user_id = any(${ids}::uuid[])`;
  await admin`delete from guildops_v07.users where id = any(${ids}::uuid[])`;
  await admin`delete from guildops_v07.guilds where id = ${guildId}::uuid`;
}

function form(fields, cookie) {
  const body = new FormData();
  for (const [key, value] of Object.entries(fields)) body.set(key, value);
  return new Request(`${ORIGIN}/g/x/route`, {
    method: "POST",
    body,
    headers: { origin: ORIGIN, host: "127.0.0.1:3456", cookie: `go_session=${cookie}` },
  });
}

const ctx = (guild) => ({ params: Promise.resolve({ guild }) });

async function makeInvite(g, fields, who = "operator") {
  return routes.invitesPost(form({ role: who, invite_role: "member", ...fields }, g.cookies[who]), ctx(g.slug));
}

function tokenOf(html) {
  return html.match(/\/invite\/([A-Za-z0-9_-]+)/)?.[1] || "";
}

async function redeem(token) {
  return invitePost(new Request(`${ORIGIN}/invite`, {
    method: "POST",
    headers: { origin: ORIGIN, host: "127.0.0.1:3456", cookie: `go_invite=${token}` },
  }));
}

async function ownerOf(characterId) {
  const [row] = await admin`select owner_user_id from guildops_v07.characters where id = ${characterId}::uuid`;
  return row?.owner_user_id || null;
}

async function inviteCount(guildId) {
  const [row] = await admin`select count(*)::int as n from guildops_v07.invites where guild_id = ${guildId}::uuid`;
  return row.n;
}

test("an invite made through the route with a character links the joining member to it", { skip: SKIP }, async () => {
  const g = await freshGuild();
  const chosen = g.characters["합성-가"];
  const res = await makeInvite(g, { character_id: chosen });
  assert.equal(res.status, 200);
  const token = tokenOf(await res.text());
  assert.ok(token);
  const [row] = await admin`select character_id from guildops_v07.invites where guild_id = ${g.guildId}::uuid`;
  assert.equal(row.character_id, chosen);

  const joined = await redeem(token);
  assert.equal(joined.status, 303);
  const owner = await ownerOf(chosen);
  assert.ok(owner);
  assert.ok(!Object.values(g.users).includes(owner), "a new user, not anyone already in the guild");
  const membership = await store.membership(owner, g.slug);
  assert.equal(membership.role, "member");
  assert.equal(membership.characterId, chosen);
  // Member screens key off owner_user_id: the bank read now has this member's character.
  const bank = await store.bankPersonal(g.slug, owner);
  assert.equal(String(bank?.me?.character_id || bank?.me?.id || ""), chosen);
  const audit = await admin`select action, target, detail from guildops_v07.audit_events where guild_id = ${g.guildId}::uuid`;
  assert.deepEqual(audit.map((r) => [r.action, r.target, r.detail]), [["character_linked", chosen, "invite"]]);
});

test("나중에 연결: an invite with no character makes a member with no character (the note stays)", { skip: SKIP }, async () => {
  const g = await freshGuild();
  const res = await makeInvite(g, { character_id: "" });
  assert.equal(res.status, 200);
  const joined = await redeem(tokenOf(await res.text()));
  assert.equal(joined.status, 303);
  const [used] = await admin`select used_by from guildops_v07.invites where guild_id = ${g.guildId}::uuid`;
  const bank = await store.bankPersonal(g.slug, used.used_by);
  assert.ok(bank, "the member can read the bank");
  assert.equal(bank.me ?? null, null, "no character: the screen says 내 캐릭터가 아직 연결되지 않았어요");
  const [{ n }] = await admin`select count(*)::int as n from guildops_v07.characters where owner_user_id = ${used.used_by}::uuid`;
  assert.equal(n, 0);
});

test("a character of another guild or one already owned is refused when the invite is made", { skip: SKIP }, async () => {
  const g = await freshGuild();
  const other = await freshGuild();
  const foreign = await makeInvite(g, { character_id: other.characters["합성-가"] });
  assert.equal(foreign.status, 404);
  assert.match(await foreign.text(), /이 길드 명단에 없는 캐릭터예요/);

  const owned = g.characters["합성-나"];
  await admin`update guildops_v07.characters set owner_user_id = ${g.users.member}::uuid where id = ${owned}::uuid`;
  const taken = await makeInvite(g, { character_id: owned });
  assert.equal(taken.status, 409);
  assert.match(await taken.text(), /이미 다른 사람과 연결됐어요/);
  assert.equal(await inviteCount(g.guildId), 0, "no invite row for either refusal");

  // The database refuses the same two on its own (the route's read is not the only check).
  for (const [characterId, code] of [[other.characters["합성-가"], /invite_character_missing/], [owned, /invite_character_taken/]]) {
    await assert.rejects(
      store.createInvite({ guildId: g.slug, createdBy: g.users.operator, role: "member", characterId }),
      (err) => code.test(String(err?.cause?.message || err?.message)) || code.test(String(err?.code)),
    );
  }
  assert.equal(await inviteCount(g.guildId), 0);
});

test("redemption refuses when the character got an owner meanwhile, and nothing is taken over", { skip: SKIP }, async () => {
  const g = await freshGuild();
  const chosen = g.characters["합성-다"];
  const res = await makeInvite(g, { character_id: chosen });
  const token = tokenOf(await res.text());
  // The operator links the existing member to that character before the invite is used.
  const linked = await routes.membersPost(
    form({ role: "operator", action: "link", member_id: g.users.member, character_id: chosen }, g.cookies.operator),
    ctx(g.slug),
  );
  assert.equal(linked.status, 303);
  assert.equal(await ownerOf(chosen), g.users.member);

  const refused = await redeem(token);
  assert.equal(refused.status, 409);
  assert.match(await refused.text(), /이 캐릭터는 이미 다른 사람과 연결됐어요\. 총무에게 새 초대를 받아요/);
  assert.equal(await ownerOf(chosen), g.users.member, "still the member's");
  const [inv] = await admin`select used_at from guildops_v07.invites where guild_id = ${g.guildId}::uuid`;
  assert.equal(inv.used_at, null, "the invite is not spent");
  const [{ n }] = await admin`select count(*)::int as n from guildops_v07.memberships where guild_id = ${g.guildId}::uuid`;
  assert.equal(n, 3, "no new membership");
});

test("the operator links and unlinks a member on 명단 (audited); unlink needs the confirm box", { skip: SKIP }, async () => {
  const g = await freshGuild();
  const chosen = g.characters["합성-라"];
  const lists = await store.memberLinkRead({ guildId: g.slug, userId: g.users.operator });
  assert.equal(lists.unowned.length, 4);
  assert.deepEqual(new Set(lists.unlinked.map((row) => row.userId)), new Set(Object.values(g.users)));

  const link = (fields, who = "operator") => routes.membersPost(form({ role: who, ...fields }, g.cookies[who]), ctx(g.slug));
  const ok = await link({ action: "link", member_id: g.users.member, character_id: chosen });
  assert.equal(ok.status, 303);
  assert.match(ok.headers.get("location"), /notice=member-linked/);
  assert.equal(await ownerOf(chosen), g.users.member);
  assert.equal((await store.bankPersonal(g.slug, g.users.member))?.me?.character_id, chosen);

  // One character per member, never two owners.
  const second = await link({ action: "link", member_id: g.users.member, character_id: g.characters["합성-가"] });
  assert.match(second.headers.get("location"), /notice=member-link-has/);
  assert.equal(await ownerOf(g.characters["합성-가"]), null);
  const stolen = await link({ action: "link", member_id: g.users.approver, character_id: chosen });
  assert.match(stolen.headers.get("location"), /notice=member-link-taken/);
  assert.equal(await ownerOf(chosen), g.users.member);

  const unconfirmed = await link({ action: "unlink", character_id: chosen });
  assert.match(unconfirmed.headers.get("location"), /notice=member-unlink-confirm/);
  assert.equal(await ownerOf(chosen), g.users.member);
  const unlinked = await link({ action: "unlink", character_id: chosen, confirm_unlink: "yes" });
  assert.match(unlinked.headers.get("location"), /notice=member-unlinked/);
  assert.equal(await ownerOf(chosen), null);
  assert.equal((await store.bankPersonal(g.slug, g.users.member))?.me ?? null, null);

  const audit = await admin`
    select action, actor_id, target, detail from guildops_v07.audit_events where guild_id = ${g.guildId}::uuid order by id
  `;
  assert.deepEqual(
    audit.map((r) => [r.action, r.actor_id, r.target, r.detail]),
    [
      ["character_linked", g.users.operator, chosen, `member ${g.users.member}`],
      ["character_unlinked", g.users.operator, chosen, `member ${g.users.member}`],
    ],
  );
});

test("an approver or member cannot link or unlink, through the route or the database", { skip: SKIP }, async () => {
  const g = await freshGuild();
  const chosen = g.characters["합성-가"];
  for (const who of ["approver", "member"]) {
    const res = await routes.membersPost(
      form({ role: who, action: "link", member_id: g.users[who], character_id: chosen }, g.cookies[who]),
      ctx(g.slug),
    );
    assert.equal(res.status, 403);
    await assert.rejects(
      store.linkMemberCharacter({ guildId: g.slug, actorId: g.users[who], memberId: g.users[who], characterId: chosen }),
      (err) => err?.code === "not_operator" || /not_operator/.test(String(err?.cause?.message)),
    );
    // Nor can they make an invite with a character.
    const invite = await makeInvite(g, { character_id: chosen }, who);
    assert.equal(invite.status, 403);
  }
  assert.equal(await ownerOf(chosen), null);
  await admin`update guildops_v07.characters set owner_user_id = ${g.users.member}::uuid where id = ${chosen}::uuid`;
  await assert.rejects(
    store.unlinkMemberCharacter({ guildId: g.slug, actorId: g.users.approver, characterId: chosen }),
    (err) => err?.code === "not_operator" || /not_operator/.test(String(err?.cause?.message)),
  );
  assert.equal(await ownerOf(chosen), g.users.member);
  assert.equal(await store.memberLinkRead({ guildId: g.slug, userId: g.users.approver }), null, "the lists are the operator's");
  const [{ n }] = await admin`select count(*)::int as n from guildops_v07.audit_events where guild_id = ${g.guildId}::uuid`;
  assert.equal(n, 0);
});
