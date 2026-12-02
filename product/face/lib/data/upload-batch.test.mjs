// The 052 upload steps as one statement batch each (speed, 2026-12-01), through a recording runBatch. No database.
// Bad cases that must fail: a step taking more than one batch, a value reaching the SQL unchecked, a missing session or
// role answered as the step's own refusal, a refused zip that still finishes.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";

import { ingestPostgresMethods } from "./ingest-postgres.js";

const TOKEN = createHash("sha256").update("synthetic-token").digest();
const UPLOAD = "dddddddd-0001-4000-8000-000000000001";
const WHO = { tokenHash: TOKEN, guildId: "g-synth" };

function recorder(answers) {
  const texts = [];
  const runBatch = async (text) => {
    texts.push(text);
    const next = answers.shift();
    if (next instanceof Error) throw next;
    return next;
  };
  return { texts, methods: ingestPostgresMethods(async () => assert.fail("no transaction expected"), runBatch) };
}

const sqlError = (code) => Object.assign(new Error("v07_query_failed"), { cause: new Error(code) });
const ok = (r) => [[], [{ uid: "cccccccc-0001-4000-8000-000000000001" }], [{ r }]];

test("a piece is one batch: role, the session's user, then the step with the staff check as the actor", async () => {
  const { texts, methods } = recorder([ok({ seq: 0, received: 3, size: 3 })]);
  const out = await methods.putUploadChunkAs({ ...WHO, uploadId: UPLOAD, seq: 0, bytes: Buffer.from("PK\x03") });
  assert.deepEqual(out, { seq: 0, received: 3, size: 3 });
  assert.equal(texts.length, 1);
  const [role, session, stepSql] = texts[0].split(";\n");
  assert.equal(role, "set local role guildops_app");
  assert.match(session, new RegExp(`find_session\\(decode\\('${TOKEN.toString("hex")}', 'hex'\\)\\)`));
  assert.match(stepSql, /ingest_upload_chunk\('dddddddd-0001-4000-8000-000000000001'::uuid, \(select m\.user_id/);
  assert.match(stepSql, /guild_uuid\('g-synth'\)/);
  // D100: only the operator uploads; the approver is not the actor
  assert.match(stepSql, /m\.role = 'operator' and not coalesce\(g\.is_demo, false\)/);
  assert.doesNotMatch(texts[0], /approver/);
  assert.match(stepSql, /, 0, 'UEsD'\) as r$/);
});

test("a guild name or upload id outside the literal sets never reaches SQL", async () => {
  const { texts, methods } = recorder([]);
  await assert.rejects(methods.putUploadChunkAs({ ...WHO, guildId: "g'; drop table x; --", uploadId: UPLOAD, seq: 0, bytes: Buffer.from("x") }), (e) => e.code === "bad_literal");
  await assert.rejects(methods.putUploadChunkAs({ ...WHO, uploadId: `${UPLOAD}'`, seq: 0, bytes: Buffer.from("x") }), (e) => e.code === "upload_unknown");
  await assert.rejects(methods.beginUploadAs({ ...WHO, size: 10, sha256: "x'" }), (e) => e.code === "bad_sha256");
  assert.equal(texts.length, 0);
});

test("the function's actor refusal becomes no_session or not_member from one more read; other refusals stay", async () => {
  const noSession = recorder([sqlError("actor_mismatch"), [[], [{ uid: "" }], []]]);
  await assert.rejects(noSession.methods.beginUploadAs({ ...WHO, size: 10, sha256: "0".repeat(64) }), (e) => e.code === "no_session");
  assert.match(noSession.texts[1], /from guildops_v07\.memberships m/);
  const member = recorder([sqlError("actor_mismatch"), [[], [{ uid: "u" }], [{ role: "member", is_demo: false }]]]);
  await assert.rejects(member.methods.beginUploadAs({ ...WHO, size: 10, sha256: "0".repeat(64) }), (e) => e.code === "not_member");
  // D100: an approver is refused like a member (403), not given the step's own refusal
  const approver = recorder([sqlError("not_staff"), [[], [{ uid: "u" }], [{ role: "approver", is_demo: false }]]]);
  await assert.rejects(approver.methods.beginUploadAs({ ...WHO, size: 10, sha256: "0".repeat(64) }), (e) => e.code === "not_member");
  const demo = recorder([sqlError("demo_guild"), [[], [{ uid: "u" }], [{ role: "operator", is_demo: true }]]]);
  await assert.rejects(demo.methods.queueUploadAs({ ...WHO, bytes: Buffer.from("PK\x03\x04"), runner: "local" }), (e) => e.code === "not_member");
  const busy = recorder([sqlError("job_active")]);
  await assert.rejects(busy.methods.queueUploadAs({ ...WHO, bytes: Buffer.from("PK\x03\x04"), runner: "local" }), (e) => e.code === "job_active");
  assert.equal(busy.texts.length, 1, "a step's own refusal needs no second read");
});

test("finish reads the tail, then queues; a refused zip drops the upload and never finishes", async () => {
  const good = recorder([ok(null).slice(0, 2).concat([[{ tail: Buffer.from("x"), tail_offset: 0 }]]), ok({ job_id: "j", file_id: "f", runner: "local" })]);
  const out = await good.methods.finishUploadAs({ ...WHO, uploadId: UPLOAD, inspectTail: () => {}, runner: "local" });
  assert.deepEqual(out, { jobId: "j", fileId: "f", runner: "local" });
  assert.match(good.texts[0], /ingest_upload_tail/);
  assert.match(good.texts[1], /ingest_upload_finish\(.*'local'\) as r$/s);

  const bomb = recorder([ok(null).slice(0, 2).concat([[{ tail: Buffer.from("x"), tail_offset: 0 }]]), ok(null)]);
  await assert.rejects(
    bomb.methods.finishUploadAs({ ...WHO, uploadId: UPLOAD, inspectTail: () => { throw new Error("zip bomb"); }, runner: "local" }),
    (e) => e.code === "zip_rejected",
  );
  assert.equal(bomb.texts.length, 2);
  assert.match(bomb.texts[1], /ingest_upload_abort/);
  assert.ok(!bomb.texts.some((t) => t.includes("ingest_upload_finish")));
});

test("a one-piece file is one batch through the 044 queue function, base64 decoded in SQL", async () => {
  const { texts, methods } = recorder([ok({ job_id: "j", file_id: "f", runner: "local" })]);
  await methods.queueUploadAs({ ...WHO, bytes: Buffer.from("PK\x03\x04"), runner: "local" });
  assert.equal(texts.length, 1);
  assert.match(texts[0], /ingest_enqueue_upload\('g-synth', \(select m\.user_id[\s\S]*decode\('UEsDBA==', 'base64'\), 'local'\) as r$/);
});
