import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { KIND_TEXT, decisionsLine, jobItems, screenTarget } from "./actions.js";
import { dbJobView, guideView } from "./db-view.js";

// The issue catalog of the graph (ax-agent/pipeline/issues.py): kind -> severity, guild_apply. Read from the file so a
// new kind without a sentence and an action fails here.
function catalog() {
  const text = readFileSync(new URL("../../../../ax-agent/pipeline/issues.py", import.meta.url), "utf8");
  const body = text.slice(text.indexOf("CATALOG: dict[str, dict] = {"), text.indexOf("SEVERITIES = "));
  const out = {};
  for (const match of body.matchAll(/\n {4}"([a-z_]+)": \{\n\s+"severity": "([a-z]+)",\n\s+"guild_apply": "([a-z_]+)"/g)) {
    out[match[1]] = { severity: match[2], guild_apply: match[3] };
  }
  return out;
}

const GUILD = "g-zeus";
const issue = (kind, spec, extra = {}) => ({
  kind, severity: spec.severity, guild_apply: spec.guild_apply, retry: false, message: "m", code: "c",
  tab_index: 1, cells: [], count: 1, ...extra,
});
const job = (status, issues, extra = {}) => ({
  job_id: "11111111-2222-4333-8444-555555555555", status, issues, unfinished: false, guide: null,
  can_rerun: status === "needs_review" && issues.some((row) => ["classification_failed", "model_failed"].includes(row.kind)),
  ...extra,
});

test("every catalog kind has a plain sentence", () => {
  const kinds = Object.keys(catalog());
  assert.ok(kinds.length >= 20, "catalog parsed");
  for (const kind of kinds) assert.ok(KIND_TEXT[kind]?.[0], `no sentence for ${kind}`);
});

test("an open item never comes without an action, for every kind, job status and job server state", () => {
  for (const [kind, spec] of Object.entries(catalog())) {
    for (const status of ["needs_review", "confirmed", "unchanged", "failed"]) {
      for (const rerunEnabled of [true, false]) {
        const [item] = jobItems(job(status, [issue(kind, spec)]), { guild: GUILD, role: "operator", rerunEnabled });
        if (!item.open) continue;
        assert.ok(item.action, `${kind}/${status}/${rerunEnabled}: open item without an action`);
        const target = item.action.href || item.action.action;
        assert.ok(target === "#intake-file" || target.startsWith(`/g/${GUILD}`), `${kind}: action leaves the guild (${target})`);
      }
    }
  }
});

test("an unknown kind is open with the upload action, not dropped", () => {
  const [item] = jobItems(job("needs_review", [issue("made_up", { severity: "block", guild_apply: "blocked" })]), { guild: GUILD });
  assert.equal(item.open, true);
  assert.equal(item.action.type, "upload");
});

test("the walkthrough job: a changed tab in a confirmed job is done, named, and opens the source view", () => {
  const spec = catalog().reupload_changed_tab;
  const guide = guideView({
    headline: "시트를 그대로 옮겼어요. 아래 묶음별로 관리하면 돼요.",
    next_steps: ["다음 1", "다음 2"],
    issues: [{ kind: "reupload_changed_tab", tab_index: 1, tab_name: "합성탭", fix_prompt: "‘합성탭’ 탭의 구조가 지난번과 달라졌어요." }],
  });
  const [item] = jobItems(job("confirmed", [issue("reupload_changed_tab", spec)], { guide }), { guild: GUILD, role: "operator" });
  assert.equal(item.open, false);
  assert.equal(item.stateText, "검토를 마치고 확정에 넣었어요");
  assert.equal(item.where, "‘합성탭’ 탭");
  assert.equal(item.action.href, "/g/g-zeus?role=operator&area=guild&tab=source");
  assert.match(item.prompt, /합성탭/);
  // the same row while the job still waits for review is open
  const [waiting] = jobItems(job("needs_review", [issue("reupload_changed_tab", spec)]), { guild: GUILD });
  assert.equal(waiting.open, true);
  assert.equal(waiting.stateText, "확인 전");
});

test("a changed tab opens the screen it went to; without that screen, the original view", () => {
  const spec = catalog().reupload_changed_tab;
  const guide = guideView({ headline: "h", tabs: [{ tab_index: 1, area: "길드관리", screens: ["은행관리 › 분배"] }] });
  const [item] = jobItems(job("confirmed", [issue("reupload_changed_tab", spec)], { guide }), { guild: GUILD, role: "operator" });
  assert.equal(item.action.href, "/g/g-zeus?role=operator&area=bank&tab=split");
  assert.equal(item.action.label, "은행관리 › 정산 내역 열기");
  const [other] = jobItems(job("confirmed", [issue("reupload_changed_tab", spec, { tab_index: 7 })], { guide }), { guild: GUILD });
  assert.equal(other.action.href, "/g/g-zeus?area=guild&tab=source");
  assert.deepEqual(screenTarget("길드관리 › 기여 · 총무 ‘전투력 올리기’"), { area: "guild", tab: "contribution", label: "길드관리 › 기여 · 총무 ‘전투력 올리기’" });
  assert.equal(screenTarget("총무 › 보탐 기록"), null);
  assert.equal(screenTarget("기타메모 › 메모").area, "memo");
});

test("rerun only through the A19 route and only when the contract allows it", () => {
  const spec = catalog().classification_failed;
  const allowed = jobItems(job("needs_review", [issue("classification_failed", spec)]), { guild: GUILD, rerunEnabled: true })[0];
  assert.equal(allowed.action.type, "rerun");
  assert.equal(allowed.action.action, "/g/g-zeus/jobs/11111111-2222-4333-8444-555555555555/rerun");
  const off = jobItems(job("needs_review", [issue("classification_failed", spec)]), { guild: GUILD, rerunEnabled: false })[0];
  assert.equal(off.action.type, "upload");
  const failed = jobItems(job("failed", [issue("classification_failed", spec)]), { guild: GUILD, rerunEnabled: true })[0];
  assert.notEqual(failed.action.type, "rerun");
});

test("ratio issues link to the ratio tab; nothing in an action approves an amount", () => {
  const spec = catalog().policy_unresolved;
  const [item] = jobItems(job("confirmed", [issue("policy_unresolved", spec)]), { guild: GUILD, role: "operator" });
  assert.equal(item.action.href, "/g/g-zeus?role=operator&area=guild&tab=ratio");
  for (const [kind, s] of Object.entries(catalog())) {
    const [row] = jobItems(job("needs_review", [issue(kind, s)]), { guild: GUILD, rerunEnabled: true });
    const target = row.action?.href || row.action?.action || "";
    assert.doesNotMatch(target, /approve|bank|withdraw|deliver|ratio\?/, `${kind}: ${target}`);
  }
});

test("an unfinished job has no items", () => {
  assert.deepEqual(jobItems({ status: "running", unfinished: true, issues: [issue("wrong_cell", catalog().wrong_cell)] }, { guild: GUILD }), []);
});

test("the guide stored in the job row reaches the panel; a row without one is no guide", () => {
  const summary = {
    guide: { status: "confirmed", headline: "합성 안내", next_steps: ["합성 다음 1", "합성 다음 2"], issues: [] },
    decisions: { proposed: { keep: 2 }, review_changes: 2, confirmed: { combine: 2 } },
  };
  const view = dbJobView({ id: "x1", status: "confirmed", summary, issues: [] });
  assert.equal(view.guide.headline, "합성 안내");
  assert.deepEqual(view.guide.next_steps, ["합성 다음 1", "합성 다음 2"]);
  assert.deepEqual(view.decisions, { proposed: { keep: 2 }, review_changes: 2, confirmed: { combine: 2 } });
  assert.equal(dbJobView({ id: "x2", status: "confirmed", summary: {}, issues: [] }).guide, null);
  assert.equal(dbJobView({ id: "x3", status: "confirmed", summary: JSON.stringify(summary), issues: [] }).guide.headline, "합성 안내");
});

test("decisions read as proposal, then review changes, then the confirmed binding", () => {
  assert.equal(
    decisionsLine({ proposed: { keep: 2 }, review_changes: 2, confirmed: { combine: 2 } }),
    "자동 제안: 그대로 2 → 검토에서 바꾼 항목 2개 → 확정본: 기능에 묶음 2",
  );
  assert.equal(decisionsLine(null), "");
});
