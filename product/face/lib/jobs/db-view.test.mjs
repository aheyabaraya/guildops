import assert from "node:assert/strict";
import test from "node:test";

import { canRerun } from "./rerun.js";
import { dbJobView, runnerLine } from "./db-view.js";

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

test("the panel names the server a job was sent to and the one that ran it (044, #61)", () => {
  const sent = dbJobView({ ...row("queued"), runner: "local" });
  assert.deepEqual([sent.runner, sent.ran_on], ["local", null]);
  assert.equal(runnerLine(sent), "작업 서버: 보낸 곳 local · 돌린 곳 아직 없음");
  const ran = dbJobView({ ...row("confirmed", [], { ran_on: "local" }), runner: "local" });
  assert.equal(runnerLine(ran), "작업 서버: 보낸 곳 local · 돌린 곳 local");
  // an older row: no target (any server could take it), and a summary from before #61 does not say where it ran
  const legacy = dbJobView(row("confirmed"));
  assert.deepEqual([legacy.runner, legacy.ran_on], [null, null]);
  assert.equal(runnerLine(legacy), "작업 서버: 보낸 곳 지정 없음(어느 서버든) · 돌린 곳 기록 없음");
  // the 2026-11-30 case shows up as a mismatch instead of a silent rules-only confirm
  assert.equal(runnerLine(dbJobView({ ...row("confirmed", [], { ran_on: "modal" }), runner: "local" })), "작업 서버: 보낸 곳 local · 돌린 곳 modal");
  assert.equal(dbJobView({ ...row("queued"), runner: "x".repeat(40) }).runner.length, 20);
});

// H3 (run 5, shot 91): the job list and the ?job= pick.
test("only a uuid picks a job; anything else means the newest", async () => {
  const { isJobId } = await import("./db-view.js");
  assert.equal(isJobId("e8f87271-a6f3-4102-bfee-285bbcc72581"), true);
  for (const bad of ["", "1", "../x", "e8f87271-a6f3-4102-bfee-285bbcc72581' or 1=1", null, undefined, ["e8f87271-a6f3-4102-bfee-285bbcc72581"]]) {
    assert.equal(isJobId(bad), false, String(bad));
  }
});

test("the job list keeps order, marks the open job, and says when and where each ran", async () => {
  const { jobListView } = await import("./db-view.js");
  const rows = [
    { id: "22222222-2222-4222-8222-222222222222", status: "needs_review", runner: "local", ran_on: "local", rerun_of: "11111111-1111-4111-8111-111111111111", created_at: "2026-11-30T08:22:00Z" },
    { id: "11111111-1111-4111-8111-111111111111", status: "confirmed", runner: null, ran_on: null, created_at: new Date("2026-11-30T07:11:00Z") },
    { id: "not-a-job", status: "confirmed" },
  ];
  const list = jobListView(rows, "11111111-1111-4111-8111-111111111111");
  assert.deepEqual(list.map((row) => row.job_id), ["22222222-2222-4222-8222-222222222222", "11111111-1111-4111-8111-111111111111"]);
  assert.deepEqual(list.map((row) => row.selected), [false, true]);
  assert.deepEqual(list.map((row) => row.at), ["11-30 17:22", "11-30 16:11"]);
  assert.deepEqual(list.map((row) => row.status_text), ["검토 대기", "확정됨"]);
  assert.equal(list[0].rerun, true);
  assert.equal(list[1].runner, null);
  assert.deepEqual(jobListView(null, null), []);
});
