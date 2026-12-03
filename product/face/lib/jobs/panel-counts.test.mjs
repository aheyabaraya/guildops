// QA 2026-12-01 item 3: the header said "오류 줄 4개" while the body said "처리할 것이 없어요".
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const { itemCountsLine, jobItems, splitItems } = await import("./actions.js");
const { JobResult } = await import("../../features/intake/JobResult.js");
const { JobsPanel } = await import("../../features/intake/JobsPanel.js");

const ISSUE = (kind, apply, extra = {}) => ({ kind, severity: "info", guild_apply: apply, retry: false, message: "m", code: "c", tab_index: 1, cells: [], count: 1, ...extra });
const JOB = (status, issues) => ({ job_id: "11111111-2222-4333-8444-555555555555", status, issues, unfinished: false, guide: null, gates: {}, steps: [] });
const resultHtml = (job) => renderToStaticMarkup(h(JobResult, { guild: "g-test", role: "operator", job }));
const result = (job) => text(resultHtml(job));
const body = (job) => text(renderToStaticMarkup(h(JobsPanel, { guild: "g-test", role: "operator", job, list: null, rerunEnabled: false })));

// the 12-01 job: 4 recorded lines, nothing waiting for a person
const REVIEWED = JOB("confirmed", [
  ISSUE("reupload_changed_tab", "pending", { tab_index: 1 }),
  ISSUE("reupload_changed_tab", "pending", { tab_index: 2 }),
  ISSUE("reupload_changed_tab", "pending", { tab_index: 3 }),
  ISSUE("policy_unresolved", "applied", { severity: "warn", tab_index: 4 }),
]);

test("the header no longer calls every recorded line an error: it says 기록 N줄 and splits them like the body", () => {
  const line = itemCountsLine(REVIEWED);
  assert.doesNotMatch(line, /오류 줄/);
  assert.match(line, /기록 4줄: 처리할 것 0개 · 알아 둘 것 1개 · 끝난 것 3개/);
  const screen = result(REVIEWED);
  assert.doesNotMatch(resultHtml(REVIEWED), /id="intake-todo"/);
  assert.match(screen, /알아 둘 것/);
  const panel = body(REVIEWED);
  assert.match(panel, /끝난 것 3개/);
});

test("header counts equal the body's group counts for every mix of states", () => {
  const mixes = [
    JOB("needs_review", [ISSUE("wrong_cell", "blocked"), ISSUE("view_only_tab", "tab_view_only", { tab_index: 2 }), ISSUE("external_value", "applied", { tab_index: 3 })]),
    JOB("failed", [ISSUE("unknown", "pending")]),
    JOB("confirmed", [ISSUE("external_value", "applied"), ISSUE("missing_tab_ref", "applied", { tab_index: 2 })]),
    JOB("unchanged", [ISSUE("reupload_unchanged", "applied")]),
  ];
  for (const job of mixes) {
    const { todo, info, done } = splitItems(jobItems(job, {}));
    const line = itemCountsLine(job);
    assert.match(line, new RegExp(`기록 ${job.issues.length}줄`));
    assert.match(line, new RegExp(`처리할 것 ${todo.length}개`));
    assert.equal(/알아 둘 것/.test(line), info.length > 0);
    assert.equal(/끝난 것/.test(line), done.length > 0);
    const screen = result(job);
    const panel = body(job);
    if (todo.length) assert.match(screen, new RegExp(`처리할 것 ${todo.length}개`));
    else assert.doesNotMatch(resultHtml(job), /id="intake-todo"/);
    if (info.length && !todo.length && job.status !== "failed") assert.match(screen, /알아 둘 것/);
    if (done.length) assert.match(panel, new RegExp(`끝난 것 ${done.length}개`));
  }
});

test("a job still running or with no lines says nothing about lines", () => {
  const running = { ...JOB("running", []), unfinished: true };
  assert.equal(itemCountsLine(running), "");
  assert.equal(itemCountsLine(JOB("confirmed", [])), "");
  assert.match(body(running), /분석 중/);
});
