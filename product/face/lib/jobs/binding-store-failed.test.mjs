// 060 (preview 2026-12-02): g-syn-web3's third upload was confirmed but its binding store failed, and the 접수 panel
// still said a plain 확정됨, so the operator could not know the screens still showed the earlier sheet.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const { dbJobView, jobBadgeText } = await import("./db-view.js");
const { itemCountsLine, jobItems, splitItems } = await import("./actions.js");
const { JobResult } = await import("../../features/intake/JobResult.js");
const { JobsPanel } = await import("../../features/intake/JobsPanel.js");

const ROW = (status, binding_store) => ({
  id: "11111111-2222-4333-8444-555555555555",
  status,
  created_at: "2026-12-02T03:00:00Z",
  summary: { binding_store, guide: { headline: "시트를 확정했어요.", next_steps: [] } },
  issues: [],
});
const FAILED = { status: "failed", code: "db_sql:duplicate_key_value_violates_unique_constraint", constraint: "calc_results_definition_id_tab_row_col_key" };
const panel = (job) => text(renderToStaticMarkup(h(JobsPanel, { guild: "g-syn", role: "operator", job, list: null, rerunEnabled: false })));
const result = (job) => text(renderToStaticMarkup(h(JobResult, { guild: "g-syn", role: "operator", job })));

test("a confirmed job whose store failed is not a plain 확정됨: one open item says the screens were not filled", () => {
  const job = dbJobView(ROW("confirmed", FAILED));
  assert.deepEqual(job.binding_store, FAILED);
  assert.equal(jobBadgeText(job), "확정됨 · 화면에 못 실음");
  const { todo } = splitItems(jobItems(job, { guild: "g-syn", role: "operator" }));
  assert.equal(todo.length, 1);
  assert.equal(todo[0].kind, "binding_store_failed");
  assert.equal(todo[0].action.href, "#intake-file");
  const screen = result(job);
  assert.match(screen, /시트는 확정됐지만 화면에 싣지 못했어요/);
  assert.match(screen, /오류 코드 db_sql:duplicate_key_value_violates_unique_constraint · calc_results_definition_id_tab_row_col_key/);
  assert.match(screen, /처리할 것 1개/);
  assert.doesNotMatch(screen, /처리할 것이 없어요/);
  assert.match(panel(job), /확정됨 · 화면에 못 실음/);
  assert.match(itemCountsLine(job), /기록 1줄: 처리할 것 1개/);
  const body = panel(job);
  assert.doesNotMatch(body, /시트는 확정됐지만 화면에 싣지 못했어요/);
});

test("a stored binding (or a job that stored nothing) keeps the plain state and adds no item", () => {
  for (const job of [dbJobView(ROW("confirmed", { status: "stored", items: 10 })), dbJobView(ROW("unchanged", undefined))]) {
    assert.equal(jobBadgeText(job), job.status === "confirmed" ? "확정됨" : "변경 없음");
    assert.equal(jobItems(job, {}).length, 0);
    assert.equal(itemCountsLine(job), "");
    assert.doesNotMatch(result(job), /화면에 싣지 못했어요/);
    assert.doesNotMatch(panel(job), /화면에 싣지 못했어요/);
  }
});

test("064: the same file again after a failed store says whether the retry filled the screens", () => {
  const retried = dbJobView(ROW("unchanged", { status: "stored", items: 10 }));
  assert.equal(jobBadgeText(retried), "변경 없음 · 화면에 다시 실음");
  assert.equal(jobItems(retried, {}).length, 0);
  const failedAgain = dbJobView(ROW("unchanged", FAILED));
  assert.equal(jobBadgeText(failedAgain), "변경 없음 · 화면에 못 실음");  // bad case: never a plain 변경 없음
  const [item] = jobItems(failedAgain, { guild: "g-syn", role: "operator" });
  assert.equal(item.kind, "binding_store_failed");
  assert.match(result(failedAgain), /화면에 싣지 못했어요/);
});

test("a malformed stored code is not shown, the item still is", () => {
  const job = dbJobView(ROW("confirmed", { status: "failed", code: "ERROR: <script>", constraint: "x\"y" }));
  assert.deepEqual(job.binding_store, { status: "failed", code: null, constraint: null });
  const [item] = jobItems(job, {});
  assert.equal(item.kind, "binding_store_failed");
  assert.equal(item.where, "");
  assert.doesNotMatch(result(job), /script/);
  assert.doesNotMatch(panel(job), /script/);
});
