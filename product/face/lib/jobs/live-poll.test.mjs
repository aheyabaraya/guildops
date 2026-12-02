// 2026-12-01 hosted walkthrough: the job was queued at 12:51:31, the job server took it at :37 and confirmed it at :42,
// and the panel still said "대기 중 · 돌린 곳 아직 없음" until the tester reloaded. Item 1 of the intake-auto-refresh PR.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { dbJobView, jobStatusView } = await import("./db-view.js");
const { POLL_FIRST_MS, POLL_MAX_MS, liveClockText, liveLineText, nextPollDelay, pollAction, pollUrl, startJobPoll } = await import("./live-poll.js");
const { jobStatusAnswer } = await import("./status-read.js");
const { JobsPanel } = await import("../../features/intake/JobsPanel.js");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

const JOB_ID = "11111111-2222-4333-8444-555555555555";

// ---- the rules ----

test("a queued page that reads 'running' must reload its data; the same status must not", () => {
  assert.equal(pollAction("queued", { status: "running", unfinished: true }), "refresh");
  assert.equal(pollAction("running", { status: "confirmed", unfinished: false }), "refresh");
  assert.equal(pollAction("queued", { status: "needs_review", unfinished: false }), "refresh");
  assert.equal(pollAction("queued", { status: "queued", unfinished: true }), "stay");
  assert.equal(pollAction("running", { status: "running", unfinished: true }), "stay");
  assert.equal(pollAction("running", null), "stay", "a failed read keeps the page as it is");
  assert.equal(pollAction("confirmed", { status: "confirmed", unfinished: false }), "stop");
});

test("the wait backs off while nothing changes, caps, and starts over on a change", () => {
  let delay = POLL_FIRST_MS;
  const seen = [delay];
  for (let i = 0; i < 12; i += 1) {
    delay = nextPollDelay(delay, false);
    seen.push(delay);
  }
  assert.ok(seen[1] > seen[0], "it slows down");
  assert.equal(Math.max(...seen), POLL_MAX_MS, "it never waits longer than the cap");
  assert.equal(seen.at(-1), POLL_MAX_MS);
  assert.equal(nextPollDelay(POLL_MAX_MS, true), POLL_FIRST_MS);
  assert.equal(nextPollDelay(NaN, false), POLL_FIRST_MS);
});

test("the panel line shows the wait or the step with seconds, not a frozen sentence", () => {
  assert.match(liveLineText({ status: "queued", step: null, seconds: 6 }), /작업 서버가 가져가기를 기다려요 · 6초째/);
  assert.match(liveLineText({ status: "queued", step: null, seconds: 6 }), /알아서 바뀌어요/);
  assert.doesNotMatch(liveLineText({ status: "queued", step: null, seconds: 6 }), /새로 고/);
  assert.equal(liveLineText({ status: "running", step: "evidence", seconds: 125 }), "지금 단계: evidence · 2분 5초째");
  assert.equal(liveLineText({ status: "running", step: null, seconds: 3 }), "지금 단계: 시작하는 중 · 3초째");
});

// 2026-12-02: a Zeus-size job stayed `running · implement` after the job server's container was gone, and the line only
// counted on. Past the stale window (the one the next wake requeues by) it must say so; before it, it must not.
test("a running step that stood still past the stale window says it is taking longer than usual, not a frozen counter", async () => {
  const { JOB_STALE_MINUTES } = await import("./db-view.js");
  const window = JOB_STALE_MINUTES * 60;
  const stale = liveLineText({ status: "running", step: "implement", seconds: window + 5 });
  assert.match(stale, /^지금 단계: implement · \d+분 5초째 — /);
  assert.match(stale, /평소보다 오래 걸리고 있어요/);
  assert.match(stale, /다시 대기열/);
  for (const seconds of [window - 1, 125, 3]) {
    assert.doesNotMatch(liveLineText({ status: "running", step: "implement", seconds }), /오래 걸리고/);
  }
  // a queued job is not "stale running", however long it waited
  assert.doesNotMatch(liveLineText({ status: "queued", step: null, seconds: window * 2 }), /오래 걸리고/);
  // the clock drawn on the page reaches the same line once the step began longer ago than the window
  const now = Date.parse("2026-12-02T05:00:00Z");
  const startedAt = new Date(now - (window + 60) * 1000).toISOString();
  assert.match(liveClockText({ status: "running", step: "implement", startedAt, now }), /평소보다 오래 걸리고 있어요/);
  assert.doesNotMatch(liveClockText({ status: "running", step: "implement", startedAt: new Date(now - 600_000).toISOString(), now }), /오래 걸리고/);
  // longer than the job function's limit (60 min), so a live job never reaches it
  assert.ok(JOB_STALE_MINUTES > 60);
});

test("the poll address is this guild's job status read", () => {
  assert.equal(pollUrl("g-test", "operator", JOB_ID), `/g/g-test/jobs/${JOB_ID}/status?role=operator`);
});

// ---- the loop, with fake timers and a fake fetch ----

function harness({ reads, hidden = false }) {
  const timers = [];
  let nextId = 1;
  const calls = [];
  const events = { refresh: 0, seen: [] };
  let hiddenNow = hidden;
  const fetchImpl = async (url) => {
    calls.push(url);
    const read = reads.length > 1 ? reads.shift() : reads[0];
    if (read === "fail") throw new Error("offline");
    return { ok: true, json: async () => read };
  };
  const poller = startJobPoll({
    url: "/poll",
    status: "queued",
    step: null,
    fetchImpl,
    isHidden: () => hiddenNow,
    onRefresh: () => (events.refresh += 1),
    onSeen: (read) => events.seen.push(read),
    setTimer: (fn, ms) => {
      const id = nextId++;
      timers.push({ id, fn, ms });
      return id;
    },
    clearTimer: (id) => {
      const at = timers.findIndex((timer) => timer.id === id);
      if (at >= 0) timers.splice(at, 1);
    },
  });
  // run the one waiting timer and let its fetch settle
  const fire = async () => {
    const timer = timers.shift();
    assert.ok(timer, "a poll is waiting");
    timer.fn();
    await new Promise((resolve) => setImmediate(resolve));
    return timer.ms;
  };
  return { poller, timers, calls, events, fire, setHidden: (value) => (hiddenNow = value) };
}

test("a queued job that the server took reloads the page by itself (no manual reload)", async () => {
  const t = harness({ reads: [{ status: "queued", unfinished: true, queued_seconds: 3 }, { status: "running", unfinished: true, step: "evidence", step_seconds: 1 }] });
  assert.equal(await t.fire(), POLL_FIRST_MS);
  assert.equal(t.events.refresh, 0, "still queued: nothing to reload");
  assert.equal(t.events.seen.length, 1);
  await t.fire();
  assert.equal(t.events.refresh, 1, "queued -> running reloads the data");
  t.poller.stop();
});

test("while nothing changes the polls get slower; a failed read does not reload and keeps polling", async () => {
  const t = harness({ reads: ["fail", { status: "queued", unfinished: true, queued_seconds: 9 }] });
  const first = await t.fire();
  assert.equal(t.events.refresh, 0);
  const second = await t.fire();
  assert.ok(second > first, "backoff");
  assert.equal(t.timers.length, 1, "it keeps one poll waiting");
  t.poller.stop();
});

test("a hidden tab reads nothing; showing it reads at once; stop() ends it", async () => {
  const t = harness({ reads: [{ status: "queued", unfinished: true, queued_seconds: 1 }], hidden: true });
  assert.equal(t.timers.length, 0, "no timer while hidden");
  assert.equal(t.calls.length, 0);
  t.setHidden(false);
  t.poller.visibilityChanged();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(t.calls.length, 1, "shown again: one read right away");
  assert.equal(t.timers.length, 1);
  t.setHidden(true);
  t.poller.visibilityChanged();
  assert.equal(t.timers.length, 0, "hidden again: the waiting poll is dropped");
  t.setHidden(false);
  t.poller.stop();
  t.poller.visibilityChanged();
  assert.equal(t.timers.length, 0, "stopped is stopped");
});

test("a finished job stops the loop after the reload", async () => {
  const t = harness({ reads: [{ status: "confirmed", unfinished: false }] });
  await t.fire();
  assert.equal(t.events.refresh, 1);
  t.poller.stop();
  assert.equal(t.timers.length, 0);
});

// ---- the read behind it ----

test("the status read carries state, step and counters only (no summary, no issues)", () => {
  const now = Date.parse("2026-12-01T12:52:00Z");
  const view = jobStatusView(
    { id: JOB_ID, status: "queued", step: null, summary: { guide: { headline: "x" } }, issues: [{ kind: "k" }], created_at: new Date("2026-12-01T12:51:31Z"), updated_at: new Date("2026-12-01T12:51:31Z") },
    { now },
  );
  assert.deepEqual(Object.keys(view).sort(), ["job_id", "queued_seconds", "status", "step", "step_seconds", "unfinished"]);
  assert.equal(view.queued_seconds, 29);
  assert.equal(view.step_seconds, null);
  assert.equal(view.unfinished, true);
  const running = jobStatusView({ id: JOB_ID, status: "running", step: "evidence", created_at: "2026-12-01T12:51:31Z", updated_at: "2026-12-01T12:51:40Z" }, { now });
  assert.equal(running.step_seconds, 20);
  assert.equal(running.queued_seconds, null);
  assert.equal(jobStatusView(null), null);
});

test("the status answer is staff-only data of this guild's job: bad id, no reader, other guild's id", async () => {
  const calls = [];
  const store = {
    async ingestJobStatus(args) {
      calls.push(args);
      return args.jobId === JOB_ID ? { id: JOB_ID, status: "running", step: "evidence", created_at: "2026-12-01T12:51:31Z", updated_at: "2026-12-01T12:51:40Z" } : null;
    },
  };
  const access = { store, session: { userId: "u-1" } };
  const ok = await jobStatusAnswer({ access, guild: "g-test", jobId: JOB_ID, now: Date.parse("2026-12-01T12:52:00Z") });
  assert.equal(ok.status, 200);
  assert.equal(ok.body.status, "running");
  assert.deepEqual(calls[0], { guildId: "g-test", userId: "u-1", jobId: JOB_ID });
  assert.equal((await jobStatusAnswer({ access, guild: "g-test", jobId: "not-a-uuid" })).status, 404);
  assert.equal(calls.length, 1, "an id that is not a uuid never reaches the store");
  assert.equal((await jobStatusAnswer({ access, guild: "g-test", jobId: "99999999-2222-4333-8444-555555555555" })).status, 404);
  assert.equal((await jobStatusAnswer({ access: { store, session: null }, guild: "g-test", jobId: JOB_ID })).status, 501);
  assert.equal((await jobStatusAnswer({ access: { store: {}, session: { userId: "u-1" } }, guild: "g-test", jobId: JOB_ID })).status, 501);
  const broken = { store: { ingestJobStatus: async () => { throw new Error("db"); } }, session: { userId: "u-1" } };
  assert.equal((await jobStatusAnswer({ access: broken, guild: "g-test", jobId: JOB_ID })).status, 503);
});

// ---- the panel ----

const render = (job) => text(renderToStaticMarkup(h(JobsPanel, { guild: "g-test", role: "operator", job, list: null, rerunEnabled: false })));

test("a queued job's panel counts the wait and says it updates by itself", () => {
  const now = Date.parse("2026-12-01T12:51:41Z");
  const job = dbJobView({ id: JOB_ID, status: "queued", runner: "modal", summary: {}, issues: [], created_at: "2026-12-01T12:51:31Z", updated_at: "2026-12-01T12:51:31Z" }, { now });
  assert.equal(job.queued_seconds, 10);
  const out = render(job);
  assert.match(out, /대기 중/);
  assert.match(out, /작업 서버가 가져가기를 기다려요 · 10초째/);
  assert.doesNotMatch(out, /새로 고치면/);
});

test("a finished job's panel has no live line", () => {
  const job = dbJobView({ id: JOB_ID, status: "confirmed", runner: "modal", summary: { ran_on: "modal" }, issues: [], created_at: "2026-12-01T12:51:31Z", updated_at: "2026-12-01T12:51:42Z" });
  assert.doesNotMatch(render(job), /가져가기를 기다려요|지금 단계/);
});
