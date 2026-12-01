// The upload answer waits at most WAKE_ANSWER_MS for the job server (speed, 2026-12-01): the server drains the queue
// inside the wake request, so with a job just queued it never answers quickly and every upload waited 2.5 s.
import assert from "node:assert/strict";
import { test } from "node:test";

import { WAKE_ANSWER_MS, wakeJobServerSoon } from "./wake.js";

const env = { GUILDOPS_JOB_URL: "http://jobs.test", GUILDOPS_JOB_TOKEN: "t" };

test("a server that drains (answers late) gives pending at once, and the wake goes on after the answer", async () => {
  let deferred = null;
  let answered = false;
  const fetchImpl = (_url, init) =>
    new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        answered = true;
        resolve(new Response("{}", { status: 200 }));
      }, 600);
      init.signal.addEventListener("abort", () => (clearTimeout(timer), reject(new Error("aborted"))));
    });
  const start = performance.now();
  const out = await wakeJobServerSoon({ env, fetchImpl, defer: (fn) => (deferred = fn) });
  const took = performance.now() - start;
  assert.equal(out, "pending");
  assert.ok(took < WAKE_ANSWER_MS + 150, `answered after ${Math.round(took)} ms`);
  assert.equal(typeof deferred, "function");
  assert.equal(await deferred(), "sent", "the same wake request finishes after the answer");
  assert.equal(answered, true);
});

test("a server that answers within the budget gives sent; no job server gives off", async () => {
  const fast = await wakeJobServerSoon({ env, fetchImpl: async () => new Response("{}", { status: 200 }) });
  assert.equal(fast, "sent");
  assert.equal(await wakeJobServerSoon({ env: {} }), "off");
});

test("a defer that cannot run here (outside a request) still answers", async () => {
  const slow = () => new Promise((resolve) => setTimeout(() => resolve(new Response("{}")), 400));
  const out = await wakeJobServerSoon({ env, fetchImpl: slow, budgetMs: 20, defer: () => { throw new Error("outside a request scope"); } });
  assert.equal(out, "pending");
});
