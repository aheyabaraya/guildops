import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";

import { handleTurn } from "./conversation.js";
import { latestConfirmedJobId, wantsGuildSheet } from "./guild-sheet.js";
import { fakeModel, jobServerModel } from "./model.js";
import { createFileStore } from "./store.js";

const CONFIRMED = "11111111-2222-4333-8444-555555555555";
const WAITING = "66666666-7777-4888-9999-aaaaaaaaaaaa";

function jobStore(list, seen = []) {
  return {
    async ingestJobs(args) {
      seen.push(args);
      return { job: null, list };
    },
  };
}

test("the newest confirmed job of the guild is picked; nothing else is", async () => {
  const seen = [];
  const store = jobStore([{ id: WAITING, status: "needs_review" }, { id: CONFIRMED.toUpperCase(), status: "confirmed" }], seen);
  assert.equal(await latestConfirmedJobId(store, { guild: "g1", userId: "u1" }), CONFIRMED);
  assert.deepEqual(seen, [{ guildId: "g1", userId: "u1" }]);
  assert.equal(await latestConfirmedJobId(jobStore([{ id: WAITING, status: "needs_review" }]), { guild: "g1", userId: "u1" }), null);
  assert.equal(await latestConfirmedJobId(jobStore([{ id: "x; drop", status: "confirmed" }]), { guild: "g1", userId: "u1" }), null);
  assert.equal(await latestConfirmedJobId({}, { guild: "g1", userId: "u1" }), null, "fixture store: no job list");
  assert.equal(await latestConfirmedJobId(jobStore([{ id: CONFIRMED, status: "confirmed" }]), { guild: "g1", userId: "" }), null);
  const broken = { ingestJobs: async () => { throw new Error("down"); } };
  assert.equal(await latestConfirmedJobId(broken, { guild: "g1", userId: "u1" }), null);
});

test("only a conversation with nothing attached asks for the guild's sheet", () => {
  assert.equal(wantsGuildSheet({}), true);
  assert.equal(wantsGuildSheet({ structure: { tabs: [] } }), false);
  assert.equal(wantsGuildSheet({ run: { source: "queue", job_id: "j" } }), false);
});

test("QA 2026-12-01 #2: a turn with nothing attached carries the guild's confirmed job to the job server", async () => {
  const dir = await mkdtemp(path.join(tmpdir(), "guild-sheet-"));
  try {
    const store = createFileStore(dir);
    const conv = await store.create("g1");
    const model = fakeModel({ reply: "시트는 확정됐어요." });
    await handleTurn({
      store,
      guild: "g1",
      convId: conv.id,
      actorId: "u1",
      input: { text: "시트 올라갔어요?" },
      model,
      uploadStore: jobStore([{ id: CONFIRMED, status: "confirmed" }]),
      emit: () => {},
    });
    assert.equal(model.calls[0].sheetJobId, CONFIRMED);
    assert.equal(model.calls[0].jobId, null);
    // the bad case: without a confirmed job nothing is sent and the context stays the face's
    const conv2 = await store.create("g1");
    const model2 = fakeModel({ reply: "아직이에요." });
    await handleTurn({ store, guild: "g1", convId: conv2.id, actorId: "u1", input: { text: "시트?" }, model: model2, uploadStore: jobStore([]), emit: () => {} });
    assert.equal(model2.calls[0].sheetJobId, null);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test("the job server client sends sheet_job_id", async () => {
  let sent = null;
  const fetchImpl = async (_url, init) => {
    sent = JSON.parse(init.body);
    const body = (async function* () {
      yield new TextEncoder().encode('event: done\ndata: {"ok":true}\n\n');
    })();
    return { ok: true, status: 200, body };
  };
  const model = jobServerModel({ env: { GUILDOPS_JOB_URL: "http://job", GUILDOPS_JOB_TOKEN: "t" }, fetchImpl });
  const it = model.stream({ guild: "g1", convId: "c", sheetJobId: CONFIRMED, messages: [{ role: "user", content: "x" }], context: {} });
  for (let step = await it.next(); !step.done; step = await it.next()) {
    /* drain */
  }
  assert.equal(sent.sheet_job_id, CONFIRMED);
  assert.equal(sent.job_id, null);
});
