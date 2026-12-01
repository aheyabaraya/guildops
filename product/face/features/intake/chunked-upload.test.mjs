// The panel's chunked uploader (052) against a fake face: pieces in order, progress, retry, fallback, stop on refusal.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";

import { progressLabel, sha256Hex, uploadInChunks } from "./chunked-upload.js";

const MiB = 1024 * 1024;

function fakeFace({ chunkBytes = MiB, failFirst = {}, refuse = null, off = false } = {}) {
  const pieces = new Map();
  const calls = [];
  let declared = null;
  const reply = (status, body) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  const fetchImpl = async (url, init) => {
    const u = new URL(url, "http://face.test");
    const step = u.searchParams.get("step");
    calls.push({ step, seq: u.searchParams.get("seq"), role: u.searchParams.get("role") });
    if (off) return reply(409, { ok: false, code: "intake_chunks_off" });
    if (step === "begin") {
      declared = JSON.parse(init.body);
      if (refuse === "begin") return reply(403, { ok: false, code: "intake_forbidden" });
      return reply(200, { ok: true, upload: { id: "u1", chunkBytes, chunkCount: Math.ceil(declared.size / chunkBytes), size: declared.size } });
    }
    if (step === "chunk") {
      const seq = Number(u.searchParams.get("seq"));
      if (failFirst[seq]) {
        failFirst[seq] -= 1;
        return reply(503, { ok: false, code: "intake_upload_retry" });
      }
      if (refuse === "chunk") return reply(404, { ok: false, code: "intake_upload_unknown" });
      pieces.set(seq, Buffer.from(init.body));
      return reply(200, { ok: true, seq, received: [...pieces.values()].reduce((n, b) => n + b.length, 0), size: declared.size });
    }
    const joined = Buffer.concat([...pieces.keys()].sort((a, b) => a - b).map((k) => pieces.get(k)));
    const ok = createHash("sha256").update(joined).digest("hex") === declared.sha256 && joined.length === declared.size;
    return ok ? reply(202, { ok: true, queued: true, job: { id: "j1", status: "queued" }, wake: "sent" }) : reply(409, { ok: false, code: "intake_upload_corrupt" });
  };
  return { fetchImpl, calls, pieces, declared: () => declared };
}

function blob(size) {
  const bytes = Buffer.alloc(size);
  for (let i = 0; i < size; i += 1) bytes[i] = (i * 31 + 7) & 0xff;
  return Object.assign(new Blob([bytes]), { name: "synthetic.xlsx" });
}

test("a 3.5 MiB file goes as four pieces in order, with progress up to the total, then finish", async () => {
  const face = fakeFace();
  const file = blob(3.5 * MiB);
  const seen = [];
  const out = await uploadInChunks({ file, guild: "g-zeus", role: "operator", fetchImpl: face.fetchImpl, onProgress: (p) => seen.push(p.sent) });
  assert.equal(out.status, 202);
  assert.equal(out.body.job.id, "j1");
  assert.deepEqual(face.calls.map((c) => c.step), ["begin", "chunk", "chunk", "chunk", "chunk", "finish"]);
  assert.deepEqual(face.calls.filter((c) => c.step === "chunk").map((c) => c.seq), ["0", "1", "2", "3"]);
  assert.ok(face.calls.every((c) => c.role === "operator"));
  assert.deepEqual(seen, [0, MiB, 2 * MiB, 3 * MiB, 3.5 * MiB]);
  assert.equal(face.declared().sha256, createHash("sha256").update(Buffer.from(await file.arrayBuffer())).digest("hex"));
});

test("a piece answered 503 is sent again; three failures in a row stop the upload without finishing", async () => {
  const face = fakeFace({ failFirst: { 1: 2 } });
  const out = await uploadInChunks({ file: blob(2 * MiB + 10), guild: "g", fetchImpl: face.fetchImpl, retries: 3 });
  assert.equal(out.status, 202);
  assert.equal(face.calls.filter((c) => c.step === "chunk" && c.seq === "1").length, 3);

  const broken = fakeFace({ failFirst: { 0: 9 } });
  const stopped = await uploadInChunks({ file: blob(MiB + 1), guild: "g", fetchImpl: broken.fetchImpl, retries: 2 });
  assert.equal(stopped.body.code, "intake_upload_retry");
  assert.ok(!broken.calls.some((c) => c.step === "finish"), "never finishes with a missing piece");
});

test("a refusal (member at begin, expired upload at a piece) stops at once and is returned", async () => {
  const atBegin = fakeFace({ refuse: "begin" });
  const out = await uploadInChunks({ file: blob(10), guild: "g", fetchImpl: atBegin.fetchImpl });
  assert.equal(out.body.code, "intake_forbidden");
  assert.deepEqual(atBegin.calls.map((c) => c.step), ["begin"]);
  const atChunk = fakeFace({ refuse: "chunk" });
  const out2 = await uploadInChunks({ file: blob(10), guild: "g", fetchImpl: atChunk.fetchImpl });
  assert.equal(out2.body.code, "intake_upload_unknown");
  assert.equal(atChunk.calls.filter((c) => c.step === "chunk").length, 1, "a 4xx is not retried");
});

test("no chunked path on the face (409 intake_chunks_off) or no Web Crypto -> fallback to the one-request upload", async () => {
  const off = fakeFace({ off: true });
  assert.deepEqual(await uploadInChunks({ file: blob(10), guild: "g", fetchImpl: off.fetchImpl }), { fallback: true });
  const noCrypto = fakeFace();
  const out = await uploadInChunks({ file: blob(10), guild: "g", fetchImpl: noCrypto.fetchImpl, digest: (b) => sha256Hex(b, null) });
  assert.deepEqual(out, { fallback: true });
  assert.equal(noCrypto.calls.length, 0);
});

test("the progress label is MB with one decimal", () => {
  assert.equal(progressLabel({ sent: 3 * MiB, total: 7.8 * MiB }), "3.0 / 7.8 MB");
});
