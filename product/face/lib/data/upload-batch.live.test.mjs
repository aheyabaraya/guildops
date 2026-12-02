// The one-batch upload steps (speed, 2026-12-01) through the face's Postgres store on a real database: the session
// cookie's hash, not a user id, and the role check inside the same batch.
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-052 applied and the role guildops_app allowed to log in (local only).
// Synthetic bytes and names only; the throwaway guilds and their rows are removed.
// Bad cases that must fail: no session, a revoked session, a member, a demo guild, staff of another guild posting to
// this one, someone else's upload, a zip bomb in the tail.
import assert from "node:assert/strict";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { after, test } from "node:test";

import postgres from "postgres";

import { inspectQueuedZipTail } from "../intake/parse.js";
import { craftZipWithDeclaredSize } from "../zip.js";
import { hash } from "./session.js";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
const ZEUS_GAME = "aaaaaaaa-0001-4000-8000-000000000001";
const MiB = 1024 * 1024;

let admin = null;
let closeShared = null;
const guilds = [];
const people = [];
after(async () => {
  if (admin) {
    for (const id of guilds) {
      await admin`delete from guildops_v07.ingest_uploads where guild_id = ${id}::uuid`;
      await admin`delete from guildops_v07.ingest_jobs where guild_id = ${id}::uuid`;
      await admin`delete from guildops_v07.ingest_files where guild_id = ${id}::uuid`;
      await admin`delete from guildops_v07.memberships where guild_id = ${id}::uuid`;
      await admin`delete from guildops_v07.guilds where id = ${id}::uuid`;
    }
    for (const id of people) await admin`delete from guildops_v07.sessions where user_id = ${id}::uuid`;
    for (const id of people) await admin`delete from guildops_v07.users where id = ${id}::uuid`;
  }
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
  const slug = `g-upload-${randomBytes(4).toString("hex")}`;
  const [guild] = await admin`
    insert into guildops_v07.guilds (game_id, name, is_demo, slug) values (${ZEUS_GAME}::uuid, ${slug}, false, ${slug}) returning id
  `;
  guilds.push(guild.id);
  const users = {};
  for (const role of ["operator", "approver", "member"]) {
    const id = randomUUID();
    await admin`insert into guildops_v07.users (id, display_name) values (${id}::uuid, ${`synthetic-${role}`})`;
    await admin`insert into guildops_v07.memberships (user_id, guild_id, role) values (${id}::uuid, ${guild.id}::uuid, ${role})`;
    users[role] = id;
    people.push(id);
  }
  return { slug, guildId: guild.id, users };
}

// A synthetic xlsx-shaped zip of about `size` bytes: stored (not deflated) random entries, so the ratio guard passes.
async function syntheticBook(size) {
  const { zipSync } = await import("fflate");
  const parts = { "[Content_Types].xml": new TextEncoder().encode("<Types/>"), "xl/workbook.xml": new TextEncoder().encode("<workbook/>") };
  for (let i = 0, left = size; left > 0; i += 1, left -= 2 * MiB) {
    parts[`xl/media/synthetic${i}.bin`] = [new Uint8Array(randomBytes(Math.min(2 * MiB, left))), { level: 0 }];
  }
  return Buffer.from(zipSync(parts));
}

const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");

async function sendAll(store, { slug, actorId, bytes, skip = -1, tamper = -1 }) {
  const up = await store.beginUpload({ guildId: slug, actorId, size: bytes.length, sha256: sha(bytes) });
  for (let seq = 0; seq < up.chunkCount; seq += 1) {
    if (seq === skip) continue;
    const piece = Buffer.from(bytes.subarray(seq * up.chunkBytes, (seq + 1) * up.chunkBytes));
    if (seq === tamper) piece[0] ^= 0xff;
    await store.putUploadChunk({ actorId, uploadId: up.uploadId, seq, bytes: piece });
  }
  return up;
}

async function session(userId, { revoked = false } = {}) {
  const token = randomBytes(24).toString("hex");
  await admin`insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at, revoked_at)
    values (${userId}::uuid, ${hash(token)}, 'invite', now() + interval '1 hour', ${revoked ? new Date() : null})`;
  return hash(token);
}

async function counts(guildId) {
  const [row] = await admin`
    select (select count(*)::int from guildops_v07.ingest_files where guild_id = ${guildId}::uuid) as files,
           (select count(*)::int from guildops_v07.ingest_jobs where guild_id = ${guildId}::uuid) as jobs,
           (select count(*)::int from guildops_v07.ingest_uploads where guild_id = ${guildId}::uuid) as uploads
  `;
  return { ...row };
}

test("a one-piece file is queued in one batch for the session's operator, stored byte for byte", { skip: SKIP }, async () => {
  const store = await setup();
  assert.equal(store.sessionUploads, true);
  const g = await freshGuild();
  const bytes = await syntheticBook(200 * 1024);
  const queued = await store.queueUploadAs({ tokenHash: await session(g.users.operator), guildId: g.slug, bytes, runner: "local" });
  const [file] = await admin`select sha256, bytes from guildops_v07.ingest_files where id = ${queued.fileId}::uuid`;
  assert.equal(file.sha256, sha(bytes));
  assert.ok(Buffer.from(file.bytes).equals(bytes));
  const [job] = await admin`select status, runner, actor from guildops_v07.ingest_jobs where id = ${queued.jobId}::uuid`;
  assert.deepEqual({ ...job }, { status: "queued", runner: "local", actor: g.users.operator });
});

test("pieces go in with the session's hash and are stored byte for byte; the approver cannot touch it (D100, 063)", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const bytes = await syntheticBook(3 * MiB);
  const op = await session(g.users.operator);
  const up = await store.beginUploadAs({ tokenHash: op, guildId: g.slug, size: bytes.length, sha256: sha(bytes) });
  for (let seq = 0; seq < up.chunkCount; seq += 1) {
    await store.putUploadChunkAs({ tokenHash: op, guildId: g.slug, uploadId: up.uploadId, seq, bytes: bytes.subarray(seq * MiB, (seq + 1) * MiB) });
  }
  const other = await session(g.users.approver);
  await assert.rejects(store.finishUploadAs({ tokenHash: other, guildId: g.slug, uploadId: up.uploadId, inspectTail: inspectQueuedZipTail, runner: "local" }), { code: "not_member" });
  await assert.rejects(store.beginUploadAs({ tokenHash: other, guildId: g.slug, size: bytes.length, sha256: sha(bytes) }), { code: "not_member" });
  const queued = await store.finishUploadAs({ tokenHash: op, guildId: g.slug, uploadId: up.uploadId, inspectTail: inspectQueuedZipTail, runner: "local" });
  const [file] = await admin`select bytes from guildops_v07.ingest_files where id = ${queued.fileId}::uuid`;
  assert.ok(Buffer.from(file.bytes).equals(bytes));
});

test("no session, a revoked session, a member, a demo guild and another guild's staff are refused; nothing is kept", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const other = await freshGuild();
  const bytes = await syntheticBook(64 * 1024);
  const send = (tokenHash, guildId = g.slug) => store.queueUploadAs({ tokenHash, guildId, bytes, runner: "local" });
  await assert.rejects(send(hash("no-such-session")), { code: "no_session" });
  await assert.rejects(send(await session(g.users.operator, { revoked: true })), { code: "no_session" });
  await assert.rejects(send(await session(g.users.member)), { code: "not_member" });
  await assert.rejects(send(await session(other.users.operator)), { code: "not_member" }, "staff of another guild");
  await assert.rejects(send(await session(g.users.operator), "g-no-such-guild"), { code: "not_member" });
  await admin`update guildops_v07.guilds set is_demo = true where id = ${g.guildId}::uuid`;
  try {
    await assert.rejects(send(await session(g.users.operator)), { code: "not_member" }, "a demo guild");
  } finally {
    await admin`update guildops_v07.guilds set is_demo = false where id = ${g.guildId}::uuid`;
  }
  // staff of another guild cannot fill this guild's upload through their own guild's URL either (the 052 owner
  // check refuses: not staff of the upload's guild, the same answer as before the speed work)
  const up = await store.beginUploadAs({ tokenHash: await session(g.users.operator), guildId: g.slug, size: bytes.length, sha256: sha(bytes) });
  await assert.rejects(
    store.putUploadChunkAs({ tokenHash: await session(other.users.operator), guildId: other.slug, uploadId: up.uploadId, seq: 0, bytes }),
    { code: "not_staff" },
  );
  assert.deepEqual(await counts(g.guildId), { files: 0, jobs: 0, uploads: 1 });
  assert.deepEqual(await counts(other.guildId), { files: 0, jobs: 0, uploads: 0 });
});

test("a zip bomb in the tail is refused at finish, the staged upload is dropped, nothing is queued", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const bytes = craftZipWithDeclaredSize({ uncompressedSize: 1024 * 1024 * 1024 });
  const op = await session(g.users.operator);
  const up = await store.beginUploadAs({ tokenHash: op, guildId: g.slug, size: bytes.length, sha256: sha(bytes) });
  for (let seq = 0; seq < up.chunkCount; seq += 1) {
    await store.putUploadChunkAs({ tokenHash: op, guildId: g.slug, uploadId: up.uploadId, seq, bytes: bytes.subarray(seq * MiB, (seq + 1) * MiB) });
  }
  await assert.rejects(store.finishUploadAs({ tokenHash: op, guildId: g.slug, uploadId: up.uploadId, inspectTail: inspectQueuedZipTail, runner: "local" }), { code: "zip_rejected" });
  assert.deepEqual(await counts(g.guildId), { files: 0, jobs: 0, uploads: 0 });
});

test("store reads through asUser still see the session's rows after the setup is pipelined", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const membership = await store.membership(g.users.operator, g.slug);
  assert.equal(membership.role, "operator");
  assert.equal(await store.membership(g.users.operator, "g-no-such-guild"), null);
  const guild = await store.getGuild(g.slug, g.users.operator);
  assert.equal(guild.id, g.guildId);
});
