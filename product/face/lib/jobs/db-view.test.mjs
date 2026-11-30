import assert from "node:assert/strict";
import test from "node:test";

import { canRerun } from "./rerun.js";
import { dbJobView } from "./db-view.js";

const issue = (kind, extra = {}) => ({
  kind, node: "classify", severity: "block", guild_apply: "pending", retry: false, message: "m", code: "c",
  tab_index: 2, cells: ["A1", "B2"], count: 1, ...extra,
});
const row = (status, issues = [], summary = {}) => ({ id: "11111111-2222-4333-8444-555555555555", status, step: null, run_id: "r", summary, issues });

test("rerun only for needs_review with classification_failed or model_failed", () => {
  assert.equal(canRerun(dbJobView(row("needs_review", [issue("classification_failed")]))), true);
  assert.equal(canRerun(dbJobView(row("needs_review", [issue("model_failed", { severity: "warn" })]))), true);
  assert.equal(canRerun(dbJobView(row("needs_review", [issue("wrong_cell")]))), false);
  assert.equal(canRerun(dbJobView(row("needs_review", [], { issue_summary: { by_kind: { model_failed: 1 } } }))), true);
  assert.equal(canRerun(dbJobView(row("confirmed", [issue("classification_failed")]))), false);
});

test("failed has no rerun", () => {
  assert.equal(canRerun(dbJobView(row("failed", [issue("classification_failed")]))), false);
});

test("queued and running show the step and are unfinished", () => {
  const running = dbJobView({ ...row("running"), step: "classify" });
  assert.equal(running.step, "classify");
  assert.equal(running.unfinished, true);
  assert.equal(dbJobView(row("queued")).unfinished, true);
  assert.equal(dbJobView(row("needs_review")).unfinished, false);
});

test("issue lines keep addresses and the catalog sentence, gates come from the summary", () => {
  const view = dbJobView(row("confirmed", [issue("missing_tab_ref", { cells: JSON.stringify(["C3"]) })], {
    strict_pass: true, verify_pass: true, node_log: [{ node: "frame" }, { node: "handoff" }], issue_summary: { total: 1 },
  }));
  assert.deepEqual(view.issues[0].cells, ["C3"]);
  assert.deepEqual(view.gates, { confirmed_ok: true, strict_pass: true, verify_pass: true });
  assert.deepEqual(view.steps, ["frame", "handoff"]);
  assert.equal(view.job_id, "11111111-2222-4333-8444-555555555555");
  assert.equal(dbJobView(null), null);
});
