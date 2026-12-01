// Chunked workbook upload for 시트 넣기 (052): begin, one 1 MiB piece per request, finish; the same 202 answer as the
// one-request upload. Operators and approvers only, and only the person who began an upload fills and finishes it.
//   POST ?step=begin   JSON {name, size, sha256}        -> {upload: {id, chunkBytes, chunkCount}}
//   POST ?step=chunk&upload=<id>&seq=<n>  raw bytes      -> {received, size}   (one 1 MiB piece, its own statement)
//   POST ?step=finish  JSON {upload}                     -> 202 {queued, job, wake}, the same answer as the one-request upload
// Every step: same origin, a session (or the local dev role switch, ?role=), operator or approver of the guild; the SQL
// functions check the same again and that the upload is this person's. Without a job server or a Postgres store the
// answer is 409 intake_chunks_off and the panel falls back to the one-request upload (fixture backend, previews).
import { NextResponse } from "next/server";

import { invalidateGuild } from "../../../../../lib/cache";
import { resolveWriteAccess } from "../../../../../lib/data/access";
import { sameOrigin } from "../../../../../lib/data/csrf";
import { allowDevRoleOverride, readSession } from "../../../../../lib/data/session";
import { getStore } from "../../../../../lib/data/store";
import { cookieValue, csrfRejected, deniedResponse, unauthorizedResponse } from "../../../../../lib/http";
import { inspectQueuedZipTail, rejectUpload } from "../../../../../lib/intake/parse";
import { queueRefusal } from "../../../../../lib/intake/queue-refusals";
import { jobServerConfigured, wakeJobServer } from "../../../../../lib/jobs/wake";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const CHUNK_MAX = 1024 * 1024; // 052 piece size; a Vercel request body stops near 4.5 MB
const JSON_MAX = 4096;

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

function chunked(store) {
  return jobServerConfigured() && typeof store?.beginUpload === "function";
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

export async function POST(request, context) {
  const { guild } = await context.params;
  if (!sameOrigin(request)) return csrfRejected();
  const store = getStore();
  const session = await readSession(store, cookieValue(request));
  if (!session && !allowDevRoleOverride()) return unauthorizedResponse();
  const url = new URL(request.url);
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint: url.searchParams.get("role") || "",
    cookieValue: cookieValue(request),
    roles: ["operator", "approver"],
    store,
  });
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  if (!chunked(access.store)) return fail("intake_chunks_off", 409);
  const actorId = access.session?.userId;
  const step = url.searchParams.get("step") || "";
  try {
    if (step === "begin") {
      const body = await readJson(request);
      if (!body) return fail("intake_file_rejected");
      const size = Number(body.size);
      const rejected = rejectUpload({ name: body.name, size });
      if (rejected || !Number.isInteger(size) || size <= 0) return fail("intake_file_rejected");
      const upload = await access.store.beginUpload({ guildId: guild, actorId, size, sha256: String(body.sha256 || "").toLowerCase() });
      return json({ ok: true, upload: { id: upload.uploadId, chunkBytes: upload.chunkBytes, chunkCount: upload.chunkCount, size: upload.size } });
    }
    if (step === "chunk") {
      const seq = Number(url.searchParams.get("seq"));
      const piece = await readPiece(request);
      if (!piece || !Number.isInteger(seq)) return fail("intake_upload_bad_chunk");
      try {
        const out = await access.store.putUploadChunk({ actorId, uploadId: url.searchParams.get("upload") || "", seq, bytes: piece });
        return json({ ok: true, seq: out.seq, received: out.received, size: out.size });
      } catch (err) {
        // a piece is idempotent (sent twice, stored once): an unknown failure is worth a retry, a refusal is not
        const [code, status] = queueRefusal(err);
        return code === "intake_failed" ? fail("intake_upload_retry", 503) : fail(code, status);
      }
    }
    if (step === "finish") {
      const body = await readJson(request);
      if (!body) return fail("intake_upload_unknown", 404);
      const queued = await access.store.finishUpload({ actorId, uploadId: String(body.upload || ""), inspectTail: inspectQueuedZipTail });
      const wake = await wakeJobServer();
      await invalidateGuild(guild);
      return json({ ok: true, queued: true, job: { id: queued.jobId, status: "queued" }, wake }, 202);
    }
    return fail("intake_bad_step");
  } catch (err) {
    return refusal(err);
  }
}
