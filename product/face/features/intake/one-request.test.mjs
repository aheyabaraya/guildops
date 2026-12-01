// A file of at most one piece goes in one request (step=whole, speed 2026-12-01), never retried; bigger files and
// faces without the step keep the pieces. Against a fake face.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";

import { ONE_REQUEST_MAX, uploadInChunks } from "./chunked-upload.js";

const MiB = 1024 * 1024;

function blob(size) {
  const bytes = Buffer.alloc(size, 7);
  return Object.assign(new Blob([bytes]), { name: "synthetic.xlsx" });
}

function face({ whole = "queued" } = {}) {
  const calls = [];
  const reply = (status, body) => new Response(JSON.stringify(body), { status });
  const fetchImpl = async (url, init) => {
    const u = new URL(url, "http://face.test");
    const step = u.searchParams.get("step");
    calls.push({ step, name: u.searchParams.get("name"), sha256: u.searchParams.get("sha256"), bytes: init.body?.byteLength ?? null });
    if (step === "whole") {
      if (whole === "old") return reply(400, { ok: false, code: "intake_bad_step" });
      if (whole === "off") return reply(409, { ok: false, code: "intake_chunks_off" });
      if (whole === "busy") return reply(503, { ok: false, code: "intake_failed" });
      return reply(202, { ok: true, queued: true, job: { id: "j1", status: "queued" }, wake: "pending" });
    }
    if (step === "begin") {
      const size = JSON.parse(init.body).size;
      return reply(200, { ok: true, upload: { id: "u1", chunkBytes: MiB, chunkCount: Math.ceil(size / MiB), size } });
    }
    if (step === "chunk") return reply(200, { ok: true });
    return reply(202, { ok: true, queued: true, job: { id: "j2", status: "queued" }, wake: "pending" });
  };
  return { calls, fetchImpl };
}

test("a 12 KB file is one request with its name and sha256, and progress reaches the total", async () => {
  const f = face();
  const progress = [];
  const file = blob(12 * 1024);
  const out = await uploadInChunks({ file, guild: "g", fetchImpl: f.fetchImpl, oneRequestMax: ONE_REQUEST_MAX, onProgress: (p) => progress.push(p) });
  assert.equal(out.status, 202);
  assert.deepEqual(f.calls.map((c) => c.step), ["whole"]);
  assert.equal(f.calls[0].name, "synthetic.xlsx");
  assert.equal(f.calls[0].sha256, createHash("sha256").update(Buffer.alloc(12 * 1024, 7)).digest("hex"));
  assert.equal(f.calls[0].bytes, 12 * 1024);
  assert.deepEqual(progress.at(-1), { sent: 12 * 1024, total: 12 * 1024 });
});

test("a file over one piece, or no oneRequestMax, keeps the pieces", async () => {
  const big = face();
  await uploadInChunks({ file: blob(MiB + 1), guild: "g", fetchImpl: big.fetchImpl, oneRequestMax: ONE_REQUEST_MAX });
  assert.deepEqual(big.calls.map((c) => c.step), ["begin", "chunk", "chunk", "finish"]);
  const plain = face();
  await uploadInChunks({ file: blob(10), guild: "g", fetchImpl: plain.fetchImpl });
  assert.deepEqual(plain.calls.map((c) => c.step), ["begin", "chunk", "finish"]);
});

test("a face without step=whole falls back to pieces; no chunked path falls back to the form; a 5xx is not retried", async () => {
  const old = face({ whole: "old" });
  const out = await uploadInChunks({ file: blob(10), guild: "g", fetchImpl: old.fetchImpl, oneRequestMax: ONE_REQUEST_MAX });
  assert.equal(out.status, 202);
  assert.deepEqual(old.calls.map((c) => c.step), ["whole", "begin", "chunk", "finish"]);
  const off = face({ whole: "off" });
  assert.deepEqual(await uploadInChunks({ file: blob(10), guild: "g", fetchImpl: off.fetchImpl, oneRequestMax: ONE_REQUEST_MAX }), { fallback: true });
  const busy = face({ whole: "busy" });
  const failed = await uploadInChunks({ file: blob(10), guild: "g", fetchImpl: busy.fetchImpl, oneRequestMax: ONE_REQUEST_MAX });
  assert.equal(failed.status, 503);
  assert.equal(busy.calls.length, 1, "a whole upload is never sent twice (it could queue twice)");
});
