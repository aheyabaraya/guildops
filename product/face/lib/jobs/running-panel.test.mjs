import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { dbJobView, jobListView } = await import("./db-view.js");
const { JobsPanel } = await import("../../features/intake/JobsPanel.js");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

test("the 접수 작업 panel of a running job names the runner and the step's elapsed time", () => {
  const now = Date.parse("2026-12-01T10:05:00Z");
  const job = dbJobView({
    id: "11111111-2222-4333-8444-555555555555", status: "running", step: "evidence", runner: "local", summary: {}, issues: [],
    created_at: new Date("2026-12-01T10:00:00Z"), updated_at: new Date("2026-12-01T10:03:00Z"),
  }, { now });
  const list = jobListView([{ id: job.job_id, status: "running", runner: "local", ran_on: null, created_at: "2026-12-01T10:00:00Z" }], job.job_id);
  const out = text(renderToStaticMarkup(h(JobsPanel, { guild: "g-test", role: "operator", job, list, rerunEnabled: false })));
  assert.match(out, /지금 단계: evidence · 2분째/);
  assert.match(out, /작업 서버: 보낸 곳 local · 돌리는 곳 local/);
  assert.match(out, /돌리는 곳 local/);
  assert.doesNotMatch(out, /돌린 곳 아직 없음|돌린 곳 -/);
});
