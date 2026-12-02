// 2026-12-01 hosted walkthrough: right after confirm, before the operator pressed 적용해요 on 분배 비율, the 알아 둘 것
// item said "서비스가 이미 적용했어요… 분배 금액은 시트 계산대로 적용됐어요. 비율 칸의 이름만 남았어요." Item 2.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { jobItems, itemCountsLine } = await import("./actions.js");
const { ratioAppliedOf } = await import("./ratio-state.js");
const { JobsPanel } = await import("../../features/intake/JobsPanel.js");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

const JOB = {
  job_id: "11111111-2222-4333-8444-555555555555",
  status: "confirmed",
  unfinished: false,
  guide: null,
  gates: {},
  steps: [],
  issues: [{ kind: "policy_unresolved", severity: "warn", guild_apply: "applied", retry: false, message: "m", code: "rate_unexplained", tab_index: 4, cells: [], count: 1 }],
};
const panel = (ratioApplied) => text(renderToStaticMarkup(h(JobsPanel, { guild: "g-test", role: "operator", job: JOB, list: null, rerunEnabled: false, ratioApplied })));
const info = (out) => out.slice(out.indexOf("알아 둘 것"));

test("before the operator applies the ratio, the item says it is not applied and links to 분배 비율", () => {
  const out = info(panel(false));
  assert.match(out, /시트의 분배 계산은 시트 그대로 저장했어요/);
  assert.match(out, /분배 비율은 아직 적용하지 않았어요/);
  assert.match(out, /분배 비율은 총무가 적용해야 반영돼요/);
  assert.doesNotMatch(out, /서비스가 이미 적용했어요|분배 금액은 시트 계산대로 적용됐어요|비율 칸의 이름만 남았어요/);
  const [item] = jobItems(JOB, { guild: "g-test", role: "operator", ratioApplied: false });
  assert.equal(item.group, "info", "nothing waits on the sheet itself");
  assert.equal(item.action.href, "/g/g-test?role=operator&area=guild&tab=ratio");
  assert.equal(item.action.label, "분배 비율에서 적용해요");
  assert.equal(item.ratioPending, true);
});

test("after the operator applied the ratio, the item says so and no longer says it is waiting", () => {
  const out = info(panel(true));
  assert.match(out, /분배 비율은 총무가 적용했어요/);
  assert.doesNotMatch(out, /아직 적용하지 않았어요|남은 것:|반영돼요/);
  const [item] = jobItems(JOB, { guild: "g-test", role: "operator", ratioApplied: true });
  assert.equal(item.ratioPending, false);
  assert.equal(item.action.label, "분배 비율 보기");
});

test("when the state is not known the item claims neither", () => {
  const out = info(panel(null));
  assert.doesNotMatch(out, /적용하지 않았어요|총무가 적용했어요|이미 적용했어요/);
  assert.match(out, /분배 비율에서 확인해요/);
});

// 2026-12-01 preview re-test: this item said the sheet's ratio cells "have no name yet" while 길드관리 › 분배 비율 said
// "올린 시트에 조정할 수 있는 비율 칸이 없어요". One fact, the same words, said once, each screen pointing to the other.
test("the item and 분배 비율 say the same fact in the same words, once, and point to each other", async () => {
  const { NO_ADJUSTABLE_RATIO_CELLS } = await import("../ratio/sheet-fact.js");
  const { draftStart } = await import("../ratio/draft.js");
  const noRows = draftStart({ approved: null, sheet_default: null, sheetSource: "work_server", sheetSourceReason: "" });
  assert.equal(noRows.basis, "template");
  assert.ok(noRows.reason.includes(NO_ADJUSTABLE_RATIO_CELLS), "분배 비율 says it");
  assert.match(noRows.reason, /시트 넣기의 접수 작업/, "분배 비율 points to the intake screen");
  for (const applied of [false, true, null]) {
    const out = panel(applied);
    assert.equal(out.split(NO_ADJUSTABLE_RATIO_CELLS).length - 1, 1, `the item says it once (${applied})`);
    assert.doesNotMatch(out, /이름을 붙이지 못|이름이 없|남은 것/, `no second, different account of the ratio cells (${applied})`);
  }
  const [item] = jobItems(JOB, { guild: "g-test", role: "operator", ratioApplied: false });
  assert.equal(item.action.href, "/g/g-test?role=operator&area=guild&tab=ratio", "the item points to 분배 비율");
});

test("the header count line is the same whatever the ratio state", () => {
  assert.equal(itemCountsLine(JOB), "기록 1줄: 처리할 것 0개 · 알아 둘 것 1개");
});

test("ratioAppliedOf: the sheet's own version is not 'applied'; a later approved version is", () => {
  const sheet = { version: 1 };
  assert.equal(ratioAppliedOf({ approved: { version: 1 }, sheet_default: sheet }), false);
  assert.equal(ratioAppliedOf({ approved: { version: 2 }, sheet_default: sheet }), true);
  assert.equal(ratioAppliedOf({ approved: null, sheet_default: sheet }), false);
  assert.equal(ratioAppliedOf({ approved: { version: 2 }, sheet_default: null }), null);
  assert.equal(ratioAppliedOf(null), null);
  assert.equal(ratioAppliedOf({ approved: null, sheet_default: null }), null);
});
