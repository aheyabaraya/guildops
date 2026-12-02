// Chunked workbook upload for 시트 넣기 (052): begin, one 1 MiB piece per request, finish; the same 202 answer as the
// one-request upload. The operator only (D100, 2026-12-02: the approver does not upload sheets), and only the person
// who began an upload fills and finishes it.
//   POST ?step=begin   JSON {name, size, sha256}        -> {upload: {id, chunkBytes, chunkCount}}
//   POST ?step=chunk&upload=<id>&seq=<n>  raw bytes      -> {received, size}   (one 1 MiB piece, its own statement)
//   POST ?step=finish  JSON {upload}                     -> 202 {queued, job, wake}, the same answer as the one-request upload
//   POST ?step=whole&name=<file>&sha256=<hex>  raw bytes -> 202, the same answer (a file of at most one piece, 2026-12-01)
// Every step: same origin, a session cookie, operator of the guild. Speed (2026-12-01): each step is one
// statement batch, one round trip, with the session and the role checked inside it (lib/data/ingest-postgres.js),
// where it used to be five transactions; the SQL functions check the actor again and that the upload is this
// person's. The answer waits at most WAKE_ANSWER_MS for the job server's wake. Without a job server or a Postgres
// store the answer is 409 intake_chunks_off (after the same session checks) and the panel posts the file whole.
import { createHash } from "node:crypto";

import { NextResponse, after } from "next/server";

import { invalidateGuild } from "../../../../../lib/cache";
import { resolveWriteAccess } from "../../../../../lib/data/access";
import { sameOrigin } from "../../../../../lib/data/csrf";
import { allowDevRoleOverride, hash, readSession } from "../../../../../lib/data/session";
import { isGuildRef } from "../../../../../lib/data/sql-literal";
import { getStore } from "../../../../../lib/data/store";
import { cookieValue, csrfRejected, deniedResponse, unauthorizedResponse } from "../../../../../lib/http";
import { inspectQueuedWorkbook, inspectQueuedZipTail, rejectUpload } from "../../../../../lib/intake/parse";
import { queueRefusal } from "../../../../../lib/intake/queue-refusals";
import { jobServerConfigured, wakeJobServerSoon } from "../../../../../lib/jobs/wake";
import { SHOWCASE_REFUSALS, showcaseModelGate } from "../../../../../lib/showcase";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const CHUNK_MAX = 1024 * 1024; // 052 piece size; a Vercel request body stops near 4.5 MB
const JSON_MAX = 4096;
const STAFF = ["operator"]; // D100: an approver gets 403
const SHA256_RE = /^[0-9a-f]{64}$/;

function json(body, status = 200) {
  return NextResponse.json(body, { status });
}

function fail(code, status = 400) {
  return json({ ok: false, code }, status);
}

function refusal(err) {
  const [code, status] = queueRefusal(err);
  return fail(code, status);
}

async function readJson(request) {
  if (Number(request.headers.get("content-length") || 0) > JSON_MAX) return null;
  const text = await request.text().catch(() => "");
  if (text.length > JSON_MAX) return null;
  try {
    const body = JSON.parse(text);
    return body && typeof body === "object" ? body : null;
  } catch {
    return null;
  }
}

async function readPiece(request) {
  if (Number(request.headers.get("content-length") || 0) > CHUNK_MAX) return null;
  const buffer = Buffer.from(await request.arrayBuffer().catch(() => new ArrayBuffer(0)));
  return buffer.length > 0 && buffer.length <= CHUNK_MAX ? buffer : null;
}

function sessionPath(store) {
  return jobServerConfigured() && store?.sessionUploads === true;
}

async function queuedAnswer(guild, queued) {
  const wake = await wakeJobServerSoon({ defer: after });
  await invalidateGuild(guild);
  return json({ ok: true, queued: true, job: { id: queued.jobId, status: "queued" }, wake }, 202);
}

// One step, one transaction with the session check inside (Postgres store with a job server).
// D107: the showcase guild caps sheet analyses per day and the file size (no-op for every other guild).
async function showcaseRefused(store, guild, cookie, size) {
  const reason = await showcaseModelGate(store, { guildId: guild, cookie, readSessionFn: readSession, kind: "sheet", size });
  if (!reason) return null;
  const entry = SHOWCASE_REFUSALS[reason];
  return json({ ok: false, code: `showcase_${reason}`, message: entry.message }, entry.status);
}

async function sessionStep(request, guild, url, store, tokenHash, cookie) {
  const step = url.searchParams.get("step") || "";
  if (!isGuildRef(guild)) return deniedResponse(); // not a slug or uuid: no guild this person can be staff of
  const who = { tokenHash, guildId: guild };
  try {
    if (step === "begin") {
      const body = await readJson(request);
      if (!body) return fail("intake_file_rejected");
      const size = Number(body.size);
      const rejected = rejectUpload({ name: body.name, size });
      if (rejected || !Number.isInteger(size) || size <= 0) return fail("intake_file_rejected");
      const showcase = await showcaseRefused(store, guild, cookie, size);
      if (showcase) return showcase;
      const upload = await store.beginUploadAs({ ...who, size, sha256: String(body.sha256 || "").toLowerCase() });
      return json({ ok: true, upload: { id: upload.uploadId, chunkBytes: upload.chunkBytes, chunkCount: upload.chunkCount, size: upload.size } });
    }
    if (step === "chunk") {
      const seq = Number(url.searchParams.get("seq"));
      const piece = await readPiece(request);
      if (!piece || !Number.isInteger(seq)) return fail("intake_upload_bad_chunk");
      try {
        const out = await store.putUploadChunkAs({ ...who, uploadId: url.searchParams.get("upload") || "", seq, bytes: piece });
        return json({ ok: true, seq: out.seq, received: out.received, size: out.size });
      } catch (err) {
        if (err?.code === "no_session" || err?.code === "not_member") throw err;
        // a piece is idempotent (sent twice, stored once): an unknown failure is worth a retry, a refusal is not
        const [code, status] = queueRefusal(err);
        return code === "intake_failed" ? fail("intake_upload_retry", 503) : fail(code, status);
      }
    }
    if (step === "finish") {
      const body = await readJson(request);
      if (!body) return fail("intake_upload_unknown", 404);
      const queued = await store.finishUploadAs({ ...who, uploadId: String(body.upload || ""), inspectTail: inspectQueuedZipTail });
      return queuedAnswer(guild, queued);
    }
    if (step === "whole") {
      const piece = await readPiece(request);
      const sha256 = String(url.searchParams.get("sha256") || "").toLowerCase();
      if (!piece || rejectUpload({ name: url.searchParams.get("name"), size: piece.length }) || !SHA256_RE.test(sha256)) {
        return fail("intake_file_rejected");
      }
      if (createHash("sha256").update(piece).digest("hex") !== sha256) return fail("intake_upload_corrupt", 409);
      try {
        inspectQueuedWorkbook(piece); // zip bomb and entry limits before anything is stored (the job server reads it)
      } catch {
        return fail("intake_file_rejected");
      }
      const showcase = await showcaseRefused(store, guild, cookie, piece.length);
      if (showcase) return showcase;
      const queued = await store.queueUploadAs({ ...who, bytes: piece });
      return queuedAnswer(guild, queued);
    }
    return fail("intake_bad_step");
  } catch (err) {
    if (err?.code === "no_session") return unauthorizedResponse();
    if (err?.code === "not_member") return deniedResponse();
    return refusal(err);
  }
}

export async function POST(request, context) {
  const { guild } = await context.params;
  if (!sameOrigin(request)) return csrfRejected();
  const store = getStore();
  const url = new URL(request.url);
  if (sessionPath(store)) {
    const cookie = cookieValue(request);
    if (!cookie) return unauthorizedResponse();
    return sessionStep(request, guild, url, store, hash(cookie), cookie);
  }
  // No chunked path here (fixture backend, previews, no job server): the same session and role answers as before,
  // then 409 intake_chunks_off and the panel posts the file whole.
  const session = await readSession(store, cookieValue(request));
  if (!session && !allowDevRoleOverride()) return unauthorizedResponse();
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint: url.searchParams.get("role") || "",
    cookieValue: cookieValue(request),
    roles: STAFF,
    store,
  });
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  return fail("intake_chunks_off", 409);
}
