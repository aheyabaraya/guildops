// 2026-12-01 preview re-test: the line above the upload form said "접수 작업 · 분석 중" for 21 s with no current step and
// no seconds (the live line lived only inside the closed 「접수 작업 자세히 보기」 fold), and the 대기 중 wait was never
// shown with seconds. The visible line now carries the step and a clock.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { dbJobView } = await import("./db-view.js");
const { liveClockText } = await import("./live-poll.js");
const { JobLine } = await import("../../features/intake/JobLine.js");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

const ID = "11111111-2222-4333-8444-555555555555";
const NOW = Date.parse("2026-12-01T10:05:00Z");
const view = (status, extra = {}) =>
  dbJobView({ id: ID, status, step: null, summary: {}, issues: [], created_at: new Date("2026-12-01T10:04:50Z"), updated_at: new Date("2026-12-01T10:04:40Z"), ...extra }, { now: NOW });
const line = (job) => renderToStaticMarkup(h(JobLine, { job, guild: "g-test", role: "operator" }));

test("a running job's visible line names the current step and the seconds on it", () => {
  const out = text(line(view("running", { step: "evidence" })));
  assert.match(out, /접수 작업 · 분석 중/);
  assert.match(out, /지금 단계: evidence · 20초째/);
  assert.match(line(view("running", { step: "evidence" })), /id="intake-job-live"/);
});

test("a running job whose first step is not written yet says it is starting, with seconds", () => {
  assert.match(text(line(view("running"))), /지금 단계: 시작하는 중 · 20초째/);
});

test("a queued job's visible line says it waits for the job server, with the seconds waited", () => {
  const out = text(line(view("queued")));
  assert.match(out, /접수 작업 · 대기 중/);
  assert.match(out, /작업 서버가 가져가기를 기다려요 · 10초째/);
  assert.doesNotMatch(out, /새로 고/);
});

test("a finished job draws no live line", () => {
  for (const status of ["confirmed", "needs_review", "failed", "unchanged"]) {
    const html = line(view(status));
    assert.doesNotMatch(html, /intake-job-live|지금 단계|기다려요/, status);
    assert.match(text(html), /접수 작업 ·/);
  }
  assert.equal(line(null), "");
});

test("the clock moves: the same job read a second later reads one second more, and a poll's step replaces the first paint's", () => {
  const job = view("running", { step: "evidence" });
  const at = (ms, seen = null) => liveClockText({ status: "running", step: job.step, startedAt: job.step_started_at, seen, now: NOW + ms, initialSeconds: job.step_seconds });
  assert.equal(at(0), "지금 단계: evidence · 20초째");
  assert.equal(at(1000), "지금 단계: evidence · 21초째");
  assert.equal(at(41000), "지금 단계: evidence · 1분 1초째");
  const seen = { step: "classify", startedAt: NOW - 3000 };
  assert.equal(at(2000, seen), "지금 단계: classify · 5초째");
  // before the browser clock starts (server markup) the server's own count is used
  assert.equal(liveClockText({ status: "queued", step: null, startedAt: null, now: null, initialSeconds: 7 }), "작업 서버가 가져가기를 기다려요 · 7초째. 이 화면을 열어 두면 알아서 바뀌어요.");
});

test("the 시트 넣기 screen hands the line its guild and role (the status read is polled with them)", () => {
  const source = readFileSync(new URL("../../components/IntakeScreen.js", import.meta.url), "utf8");
  assert.match(source, /<JobLine job=\{job\} guild=\{guild\} role=\{role\} \/>/);
  // without them the line cannot poll, so it says so by drawing nothing live rather than a frozen sentence
  const html = renderToStaticMarkup(h(JobLine, { job: view("running", { step: "evidence" }) }));
  assert.doesNotMatch(html, /intake-job-live/);
});
