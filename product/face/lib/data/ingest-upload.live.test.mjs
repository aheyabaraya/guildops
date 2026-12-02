// 052 chunked upload through the face's Postgres store on a real database (real-sheet test 2026-12-01).
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-052 applied and the role guildops_app allowed to log in (local only).
// Synthetic bytes and names only; the throwaway guilds and their rows are removed.
// Bad cases that must fail: a member, another staff member's upload, a missing piece, a corrupt piece, a wrong-size
// piece, a zip bomb in the tail, a second upload while a job is active.
import assert from "node:assert/strict";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { after, test } from "node:test";

import postgres from "postgres";

import { inspectQueuedZipTail } from "../intake/parse.js";
import { craftZipWithDeclaredSize } from "../zip.js";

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

const finish = (store, actorId, uploadId) => store.finishUpload({ actorId, uploadId, inspectTail: inspectQueuedZipTail, runner: "local" });

test("an 8 MB synthetic workbook goes in as 1 MiB pieces and is stored byte for byte, queued for the runner", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const bytes = await syntheticBook(8 * MiB);
  const up = await sendAll(store, { slug: g.slug, actorId: g.users.operator, bytes });
  assert.equal(up.chunkBytes, MiB);
  assert.equal(up.chunkCount, Math.ceil(bytes.length / MiB));
  const queued = await finish(store, g.users.operator, up.uploadId);
  const [file] = await admin`select sha256, size_bytes, bytes from guildops_v07.ingest_files where id = ${queued.fileId}::uuid`;
  assert.equal(file.size_bytes, bytes.length);
  assert.equal(file.sha256, sha(bytes));
  assert.ok(Buffer.from(file.bytes).equals(bytes));
  const [job] = await admin`select status, runner, workbook_ref, actor from guildops_v07.ingest_jobs where id = ${queued.jobId}::uuid`;
  assert.deepEqual({ ...job }, { status: "queued", runner: "local", workbook_ref: `ingest_files:${queued.fileId}`, actor: g.users.operator });
  const [{ n }] = await admin`select count(*)::int as n from guildops_v07.ingest_uploads where id = ${up.uploadId}::uuid`;
  assert.equal(n, 0, "the staged pieces are gone once the file is stored");
  // the next upload for this guild is refused at begin, before any byte is sent (one active job per guild)
  await assert.rejects(store.beginUpload({ guildId: g.slug, actorId: g.users.operator, size: 10, sha256: sha(Buffer.from("x")) }), { code: "job_active" });
});

test("two guilds uploading at the same moment are both queued", { skip: SKIP }, async () => {
  const store = await setup();
  const [a, b] = [await freshGuild(), await freshGuild()];
  const [bytesA, bytesB] = [await syntheticBook(3 * MiB), await syntheticBook(3 * MiB)];
  const run = async (g, bytes) => finish(store, g.users.operator, (await sendAll(store, { slug: g.slug, actorId: g.users.operator, bytes })).uploadId);
  const [qa, qb] = await Promise.all([run(a, bytesA), run(b, bytesB)]);
  const rows = await admin`
    select f.guild_id, f.sha256, j.status from guildops_v07.ingest_jobs j
    join guildops_v07.ingest_files f on j.workbook_ref = 'ingest_files:' || f.id::text
    where j.id in (${qa.jobId}::uuid, ${qb.jobId}::uuid) order by j.created_at
  `;
  assert.equal(rows.length, 2);
  assert.deepEqual(new Set(rows.map((r) => `${r.guild_id}:${r.sha256}:${r.status}`)), new Set([`${a.guildId}:${sha(bytesA)}:queued`, `${b.guildId}:${sha(bytesB)}:queued`]));
});

test("a missing piece or a corrupt piece is refused at finish and nothing is queued", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const bytes = await syntheticBook(3 * MiB);
  const missing = await sendAll(store, { slug: g.slug, actorId: g.users.operator, bytes, skip: 1 });
  await assert.rejects(finish(store, g.users.operator, missing.uploadId), { code: "upload_incomplete" });
  const corrupt = await sendAll(store, { slug: g.slug, actorId: g.users.operator, bytes, tamper: 2 });
  await assert.rejects(finish(store, g.users.operator, corrupt.uploadId), { code: "upload_hash_mismatch" });
  // a piece of the wrong size and a piece number past the end are refused when sent
  await assert.rejects(store.putUploadChunk({ actorId: g.users.operator, uploadId: corrupt.uploadId, seq: 0, bytes: Buffer.alloc(10) }), { code: "bad_chunk" });
  await assert.rejects(store.putUploadChunk({ actorId: g.users.operator, uploadId: corrupt.uploadId, seq: 99, bytes: Buffer.alloc(MiB) }), { code: "bad_chunk" });
  const [{ files, jobs }] = await admin`
    select (select count(*)::int from guildops_v07.ingest_files where guild_id = ${g.guildId}::uuid) as files,
           (select count(*)::int from guildops_v07.ingest_jobs where guild_id = ${g.guildId}::uuid) as jobs
  `;
  assert.deepEqual({ files, jobs }, { files: 0, jobs: 0 });
  // the same piece sent again (a retried request) replaces itself; then finish succeeds
  await store.putUploadChunk({ actorId: g.users.operator, uploadId: corrupt.uploadId, seq: 2, bytes: Buffer.from(bytes.subarray(2 * MiB, 3 * MiB)) });
  const queued = await finish(store, g.users.operator, corrupt.uploadId);
  assert.ok(queued.jobId);
});

test("a member and the approver (D100, 063) are refused at begin; nobody else can fill or finish someone's upload", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const other = await freshGuild();
  const bytes = await syntheticBook(MiB + 100);
  await assert.rejects(store.beginUpload({ guildId: g.slug, actorId: g.users.member, size: bytes.length, sha256: sha(bytes) }), { code: "not_staff" });
  await assert.rejects(store.beginUpload({ guildId: g.slug, actorId: g.users.approver, size: bytes.length, sha256: sha(bytes) }), { code: "not_staff" });
  await assert.rejects(store.beginUpload({ guildId: g.slug, actorId: other.users.operator, size: bytes.length, sha256: sha(bytes) }), { code: "not_staff" });
  const up = await sendAll(store, { slug: g.slug, actorId: g.users.operator, bytes });
  await assert.rejects(store.putUploadChunk({ actorId: g.users.approver, uploadId: up.uploadId, seq: 0, bytes: Buffer.from(bytes.subarray(0, MiB)) }), { code: "not_staff" });
  await assert.rejects(finish(store, g.users.approver, up.uploadId), { code: "not_staff" });
  await assert.rejects(finish(store, g.users.member, up.uploadId), { code: "not_staff" });
  await assert.rejects(finish(store, other.users.operator, up.uploadId), { code: "not_staff" });
  // the app role cannot read the staged pieces directly
  const app = postgres(APP_DSN, { max: 1, onnotice: () => {} });
  try {
    await assert.rejects(app`select count(*) from guildops_v07.ingest_upload_chunks`, /permission denied/);
    await assert.rejects(app`select count(*) from guildops_v07.ingest_uploads`, /permission denied/);
  } finally {
    await app.end({ timeout: 1 });
  }
  assert.ok((await finish(store, g.users.operator, up.uploadId)).jobId);
});

test("a zip bomb in the last pieces is refused at finish and the staged upload is dropped", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const bomb = craftZipWithDeclaredSize({ uncompressedSize: 1024 * 1024 * 1024 });
  const up = await sendAll(store, { slug: g.slug, actorId: g.users.operator, bytes: bomb });
  await assert.rejects(finish(store, g.users.operator, up.uploadId), { code: "zip_rejected" });
  const [{ n }] = await admin`select count(*)::int as n from guildops_v07.ingest_uploads where id = ${up.uploadId}::uuid`;
  assert.equal(n, 0);
  const [{ jobs }] = await admin`select count(*)::int as jobs from guildops_v07.ingest_jobs where guild_id = ${g.guildId}::uuid`;
  assert.equal(jobs, 0);
});

test("an expired staged upload is refused and cleared by the job server's housekeeping", { skip: SKIP }, async () => {
  const store = await setup();
  const g = await freshGuild();
  const bytes = await syntheticBook(MiB + 1);
  const up = await sendAll(store, { slug: g.slug, actorId: g.users.operator, bytes });
  await admin`update guildops_v07.ingest_uploads set expires_at = now() - interval '1 minute' where id = ${up.uploadId}::uuid`;
  await assert.rejects(finish(store, g.users.operator, up.uploadId), { code: "upload_unknown" });
  await admin`select guildops_v07.ingest_files_expire()`;
  const [{ n }] = await admin`select count(*)::int as n from guildops_v07.ingest_upload_chunks where upload_id = ${up.uploadId}::uuid`;
  assert.equal(n, 0);
});
