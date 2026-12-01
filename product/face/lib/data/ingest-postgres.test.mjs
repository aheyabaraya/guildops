import assert from "node:assert/strict";
import test from "node:test";

import { ingestPostgresMethods } from "./ingest-postgres.js";

// queueUpload through a recording transaction: what reaches ingest_enqueue_upload (044). No database.
function recorder() {
  const calls = [];
  const tx = async (strings, ...values) => {
    calls.push({ sql: strings.join("?"), values });
    return [{ r: { job_id: "j-1", file_id: "f-1", sha256: "0".repeat(64), runner: values[3] ?? null } }];
  };
  const asUser = async (_user, fn) => fn(tx);
  return { calls, methods: ingestPostgresMethods(asUser) };
}

const UPLOAD = { guildId: "g-synth", actorId: "cccccccc-0001-4000-8000-000000000001", bytes: Buffer.from("PK\x03\x04") };

test("an upload is queued for the configured runner, as the fourth argument", async () => {
  const { calls, methods } = recorder();
  const out = await methods.queueUpload({ ...UPLOAD, runner: "local" });
  assert.equal(calls.length, 1);
  assert.match(calls[0].sql, /ingest_enqueue_upload\(\?, \?::uuid, \?, \?::text\)/);
  assert.equal(calls[0].values[3], "local");
  assert.deepEqual(out, { jobId: "j-1", fileId: "f-1", runner: "local" });
});

test("without an explicit runner the environment decides (GUILDOPS_JOB_RUNNER, Vercel default modal)", async () => {
  const saved = { runner: process.env.GUILDOPS_JOB_RUNNER, vercel: process.env.VERCEL };
  try {
    process.env.GUILDOPS_JOB_RUNNER = "modal";
    const { calls, methods } = recorder();
    await methods.queueUpload(UPLOAD);
    assert.equal(calls[0].values[3], "modal");
    delete process.env.GUILDOPS_JOB_RUNNER;
    process.env.VERCEL = "1";
    const second = recorder();
    await second.methods.queueUpload(UPLOAD);
    assert.equal(second.calls[0].values[3], "modal");
    delete process.env.VERCEL;
    const third = recorder();
    await third.methods.queueUpload(UPLOAD);
    assert.equal(third.calls[0].values[3], "local");
  } finally {
    for (const [key, value] of [["GUILDOPS_JOB_RUNNER", saved.runner], ["VERCEL", saved.vercel]]) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  }
});

test("a configured runner that is not a runner name queues nothing (no job any server could take)", async () => {
  for (const runner of ["", null, "Modal", "local server"]) {
    const { calls, methods } = recorder();
    await assert.rejects(methods.queueUpload({ ...UPLOAD, runner }), (err) => err.code === "runner_unset");
    assert.equal(calls.length, 0);
  }
  const saved = process.env.GUILDOPS_JOB_RUNNER;
  try {
    process.env.GUILDOPS_JOB_RUNNER = "Modal";
    const { calls, methods } = recorder();
    await assert.rejects(methods.queueUpload(UPLOAD), (err) => err.code === "runner_unset");
    assert.equal(calls.length, 0);
  } finally {
    if (saved === undefined) delete process.env.GUILDOPS_JOB_RUNNER;
    else process.env.GUILDOPS_JOB_RUNNER = saved;
  }
});

test("the panel's status poll is one row of this guild's job, and an id that is not a uuid never reaches SQL", async () => {
  const calls = [];
  const tx = async (strings, ...values) => {
    calls.push({ sql: strings.join("?"), values });
    return [{ id: values[1], status: "queued", step: null, created_at: "2026-12-01T12:51:31Z", updated_at: "2026-12-01T12:51:31Z" }];
  };
  const methods = ingestPostgresMethods(async (_user, fn) => fn(tx));
  const id = "11111111-2222-4333-8444-555555555555";
  const row = await methods.ingestJobStatus({ guildId: "g-synth", userId: "u-1", jobId: id.toUpperCase() });
  assert.equal(row.status, "queued");
  assert.match(calls[0].sql, /guild_uuid\(\?\) and id = \?::uuid/);
  assert.doesNotMatch(calls[0].sql, /summary|ingest_issues/);
  assert.deepEqual(calls[0].values, ["g-synth", id]);
  assert.equal(await methods.ingestJobStatus({ guildId: "g-synth", userId: "u-1", jobId: "1; drop table x" }), null);
  assert.equal(calls.length, 1);
});
