// 2026-12-01 walkthrough #7: two texts did not say what they meant.
//  - the intake item "분배 비율의 이름을 정하지 못했어요" did not say what was applied and what is left;
//  - 반영 대기 showed "초안을 만든 사람은 승인할 수 없어요" with no draft waiting.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { jobItems } = await import("./jobs/actions.js");
const { ApproveArea } = await import("../features/staff/view.js");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

test("the unnamed-ratio item says what was stored and that the sheet has no adjustable ratio cell, once, in plain words", () => {
  const job = { job_id: "j1", status: "confirmed", issues: [{ kind: "policy_unresolved", code: "rate_unexplained", guild_apply: "applied", severity: "warn" }] };
  const [item] = jobItems(job, { guild: "g-syn" });
  assert.doesNotMatch(item.meaning, /분배 비율의 이름을 정하지 못했어요/);
  assert.match(item.meaning, /시트 그대로 저장했어요/);
  assert.match(item.meaning, /올린 시트에 조정할 수 있는 비율 칸이 없어요/);
  assert.doesNotMatch(item.meaning, /남은 것: |이름을 붙이지 못/);
  assert.match(item.stateText, /분배 비율 적용은 분배 비율에서 확인해요/);
  assert.doesNotMatch(item.stateText, /적용됐어요|비율 칸/);
});

test("반영 대기 shows the author rule only when a draft is waiting", () => {
  const empty = text(renderToStaticMarkup(h(ApproveArea, { guild: "g-syn", extras: { pendingRuns: [] } })));
  assert.doesNotMatch(empty, /초안을 만든 사람은 승인할 수 없어요/);
  assert.match(empty, /반영 대기/);
  const run = { run_id: "r1", runId: "r1", rosterStatus: "confirmed", createdByMe: false, boss: "합성 보스", entries: [] };
  const waiting = text(renderToStaticMarkup(h(ApproveArea, { guild: "g-syn", extras: { pendingRuns: [run] } })));
  assert.match(waiting, /초안을 만든 사람은 승인할 수 없어요/);
});
