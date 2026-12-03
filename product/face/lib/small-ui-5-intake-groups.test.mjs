// QA 2026-11-30 (6차) item 5: intake items grouped by what is true now.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const { GROUP_ORDER, jobItems } = await import("./jobs/actions.js");
const { JobResult } = await import("../features/intake/JobResult.js");
const { JobsPanel } = await import("../features/intake/JobsPanel.js");

// ---- 5. intake items by real state ----

const ISSUE = (kind, apply, extra = {}) => ({ kind, severity: "info", guild_apply: apply, retry: false, message: "m", code: "c", tab_index: 1, cells: [], count: 1, ...extra });
const JOB = (status, issues, extra = {}) => ({ job_id: "11111111-2222-4333-8444-555555555555", status, issues, unfinished: false, guide: null, gates: {}, steps: [], ...extra });
const renderResult = (job) => renderToStaticMarkup(h(JobResult, { guild: "g-test", role: "operator", job }));
const renderPanel = (job) => renderToStaticMarkup(h(JobsPanel, { guild: "g-test", role: "operator", job, list: null, rerunEnabled: false }));
const section = (html, id) => html.match(new RegExp(`<section id="${id}"[\\s\\S]*?</section>`))?.[0] || "";

test("the 6차 job: reviewed tabs are done, the ratio is info, and nothing is listed as needing action", () => {
  const job = JOB("confirmed", [
    ISSUE("reupload_changed_tab", "pending", { tab_index: 1 }),
    ISSUE("reupload_changed_tab", "pending", { tab_index: 2 }),
    ISSUE("reupload_changed_tab", "pending", { tab_index: 3 }),
    ISSUE("policy_unresolved", "applied", { severity: "warn", tab_index: 4 }),
  ]);
  const items = jobItems(job, { guild: "g-test", role: "operator" });
  assert.deepEqual(items.map((i) => i.group), ["done", "done", "done", "info"]);
  const result = renderResult(job);
  const panel = renderPanel(job);
  assert.doesNotMatch(result, /확인만 할 것/);
  assert.equal(section(result, "intake-todo"), "", "a done item is not listed as needing action");
  assert.equal(section(panel, "jobs-open"), "");
  assert.match(text(section(panel, "jobs-done")), /끝난 것 3개/);
  const info = text(section(result, "intake-notes"));
  assert.match(info, /알아 둘 것/);
  assert.match(info, /시트의 분배 계산은 시트 그대로 저장했어요/);
  assert.doesNotMatch(info, /서비스가 이미 적용했어요|비율 칸의 이름만 남았어요/);
  // "적용됐어요" alone said nothing about what was applied
  assert.equal(items.some((i) => i.stateText === "적용됐어요"), false);
  // the done sentence is past tense, not "바뀐 탭만 다시 검토해요"
  assert.doesNotMatch(text(section(panel, "jobs-done")), /다시 검토해요/);
});

test("an item that still keeps something out of the guild is listed under 처리할 것, in every state it can have", () => {
  for (const apply of ["pending", "blocked", "tab_view_only"]) {
    for (const status of ["needs_review", "failed"]) {
      const [item] = jobItems(JOB(status, [ISSUE("wrong_cell", apply)]), { guild: "g-test", role: "operator" });
      assert.equal(item.group, "todo", `${apply}/${status}`);
      assert.equal(item.open, true);
    }
  }
  const html = renderResult(JOB("needs_review", [ISSUE("wrong_cell", "tab_view_only")]));
  assert.match(text(section(html, "intake-todo")), /처리할 것 1개/);
  assert.equal(section(html, "intake-notes"), "");
  assert.equal(section(renderPanel(JOB("needs_review", [ISSUE("wrong_cell", "tab_view_only")])), "jobs-done"), "");
});

test("group and open never disagree: only todo is open, and every group is one of the three", () => {
  const kinds = ["wrong_cell", "missing_tab_ref", "policy_unresolved", "reupload_changed_tab", "unknown", "made_up"];
  for (const kind of kinds) {
    for (const apply of ["applied", "pending", "blocked", "tab_view_only", "weird"]) {
      for (const status of ["needs_review", "confirmed", "unchanged", "failed"]) {
        const [item] = jobItems(JOB(status, [ISSUE(kind, apply)]), { guild: "g-test", role: "operator" });
        assert.ok(GROUP_ORDER.includes(item.group), `${kind}/${apply}/${status}`);
        assert.equal(item.open, item.group === "todo", `${kind}/${apply}/${status}`);
        if (item.group !== "todo") assert.ok(item.stateText, `${kind}/${apply}/${status}: a settled item says what happened`);
      }
    }
  }
});
