import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";

import { jobRunner, jobServerConfigured, wakeJobServer } from "./wake.js";
import { wakeNotice } from "./wake-notice.js";

const ENV = { GUILDOPS_JOB_URL: "http://127.0.0.1:9", GUILDOPS_JOB_TOKEN: "synthetic-token" };

test("off without url or token, and nothing is called", async () => {
  let called = false;
  const fetchImpl = async () => {
    called = true;
  };
  assert.equal(await wakeJobServer({ env: {}, fetchImpl }), "off");
  assert.equal(await wakeJobServer({ env: { GUILDOPS_JOB_URL: "http://x" }, fetchImpl }), "off");
  assert.equal(called, false);
  assert.equal(jobServerConfigured({}), false);
  assert.equal(jobServerConfigured(ENV), true);
});

test("sent on 202, with the token header and POST /jobs/wake", async () => {
  let seen = null;
  const fetchImpl = async (url, init) => {
    seen = { url, init };
    return new Response("{}", { status: 202 });
  };
  assert.equal(await wakeJobServer({ env: { ...ENV, GUILDOPS_JOB_URL: "http://jobs.test/" }, fetchImpl }), "sent");
  assert.equal(seen.url, "http://jobs.test/jobs/wake");
  assert.equal(seen.init.method, "POST");
  assert.equal(seen.init.headers["x-job-token"], "synthetic-token");
});

test("failed on 401/500 and on connection error", async () => {
  for (const status of [401, 500, 503]) {
    assert.equal(await wakeJobServer({ env: ENV, fetchImpl: async () => new Response("", { status }) }), "failed");
  }
  // a closed port: a real connection error, not a timeout
  assert.equal(await wakeJobServer({ env: { ...ENV, GUILDOPS_JOB_URL: "http://127.0.0.1:1" }, timeoutMs: 2000 }), "failed");
});

test("pending on timeout (cold start or a drain in progress)", async () => {
  const server = createServer(() => {}); // never answers
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const out = await wakeJobServer({ env: { ...ENV, GUILDOPS_JOB_URL: `http://127.0.0.1:${port}` }, timeoutMs: 200 });
    assert.equal(out, "pending");
  } finally {
    server.closeAllConnections?.();
    server.close();
  }
});

test("every wake answer says the job stays queued, none says it ran", () => {
  for (const wake of ["sent", "pending", "failed", "off"]) {
    const text = wakeNotice(wake);
    assert.match(text, /대기열에 올렸어요/);
    assert.doesNotMatch(text, /확정|반영했어요/);
  }
});

test("the runner a job is queued for: GUILDOPS_JOB_RUNNER, else modal on Vercel and local elsewhere (044)", () => {
  assert.equal(jobRunner({}), "local");
  assert.equal(jobRunner({ VERCEL: "1" }), "modal");
  assert.equal(jobRunner({ VERCEL: "1", GUILDOPS_JOB_RUNNER: "local" }), "local");
  assert.equal(jobRunner({ GUILDOPS_JOB_RUNNER: " modal " }), "modal");
  // a set value that is not a runner name is no runner at all (the upload is refused), never the default
  assert.equal(jobRunner({ GUILDOPS_JOB_RUNNER: "Modal" }), "");
  assert.equal(jobRunner({ VERCEL: "1", GUILDOPS_JOB_RUNNER: "local; drop" }), "");
});
