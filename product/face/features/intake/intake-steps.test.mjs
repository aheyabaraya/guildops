import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { EmptyState } = await import("../../components/ui/EmptyState.js");
const { StepIndicator } = await import("../../components/ui/StepIndicator.js");
const { IntakeScreen } = await import("../../components/IntakeScreen.js");
const { JobsPanel } = await import("./JobsPanel.js");
const { INTAKE_STEPS, intakeStep } = await import("./steps.js");
const { NODE_ORDER, plainLiveText } = await import("./live-words.js");
const { syntheticJob } = await import("../../lib/jobs/synthetic.js");
const { resolveView } = await import("../../lib/query.js");

const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");

function cssRuleBody(style, selector) {
  const stripped = style.replace(/\/\*[\s\S]*?\*\//g, "");
  const bodies = [];
  const re = /([^{}]+)\{([^}]+)\}/g;
  let match;
  while ((match = re.exec(stripped))) {
    const sel = match[1].replace(/\s+/g, " ").trim();
    if (sel === selector) bodies.push(match[2]);
  }
  return bodies.join("\n");
}

function gapOf(body) {
  const match = String(body || "").match(/gap:\s*([^;]+)/);
  return match ? match[1].trim() : "";
}

function screen(props = {}) {
  return renderToStaticMarkup(h(IntakeScreen, { guild: "g-test", role: "operator", ...props }));
}

function sliceUntil(html, startId, endId) {
  const start = html.indexOf(`id="${startId}"`);
  const end = endId ? html.indexOf(`id="${endId}"`) : html.length;
  return start < 0 ? "" : html.slice(start, end < 0 ? html.length : end);
}

function isInsideDetails(html, id) {
  const at = html.indexOf(`id="${id}"`);
  if (at < 0) return false;
  const before = html.slice(0, at);
  return (before.match(/<details\b/g) || []).length > (before.match(/<\/details>/g) || []).length;
}

function openStep(html) {
  const opens = [...html.matchAll(/data-step-open="1"/g)];
  assert.equal(opens.length, 1, html.slice(0, 400));
  const before = html.slice(0, opens[0].index);
  const li = before.lastIndexOf("<li ");
  const tag = html.slice(li, html.indexOf(">", li) + 1);
  return Number(tag.match(/data-step="(\d+)"/)[1]);
}

function queuedJob(extra = {}) {
  return { status: "queued", job_id: "synth-job-queued", unfinished: true, queued_seconds: 12, issues: [], steps: [], ...extra };
}

function failedJob(extra = {}) {
  return { status: "failed", job_id: "synth-job-failed", unfinished: false, issues: [], steps: [], guide: null, gates: {}, ...extra };
}

function previewTabs(count) {
  return {
    status: "preview",
    unplacedCount: 0,
    tabs: Array.from({ length: count }, (_, index) => ({
      tabIndex: index,
      tabName: `합성시트${index + 1}`,
      area: "guild",
      calcRole: "input",
    })),
  };
}

function jobRows(count, selectedIndex) {
  return Array.from({ length: count }, (_, index) => ({
    job_id: `synth-job-list-${index + 1}`,
    status: "confirmed",
    status_text: "확정됨",
    at: `12-03 10:0${index}`,
    runner: "local",
    ran_on_text: "돌린 곳 local",
    selected: index === selectedIndex,
  }));
}

test("kept link shows 지금 쓰는 시트 and folds the link input", () => {
  const kept = screen({
    sheetLink: { fetchedAt: "2026-12-03T01:02:03.000Z", lastResult: "unchanged" },
    linkEnabled: true,
  });
  const source = sliceUntil(kept, "intake-source", "intake-steps");
  assert.match(source, /지금 쓰는 시트/);
  assert.match(source, /다시 가져오기/);
  assert.match(source, /바뀐 것 없음/);
  const fold = kept.match(/<details id="intake-link-fold"([^>]*)>[\s\S]*?id="intake-link"/);
  assert.ok(fold, "the link input sits in intake-link-fold");
  assert.doesNotMatch(fold[1], /\bopen\b/);
  assert.equal(isInsideDetails(kept, "intake-link"), true);

  const empty = screen({ sheetLink: null, linkEnabled: true });
  assert.doesNotMatch(empty, /지금 쓰는 시트/);
  assert.match(sliceUntil(empty, "intake-source", "intake-steps"), /시트 가져오기/);
  assert.equal(isInsideDetails(empty, "intake-link"), false);
  assert.ok(empty.indexOf('id="intake-link"') < empty.indexOf('id="intake-file-fold"'));
});

test("exactly one step is open", () => {
  const review = syntheticJob("1");
  const cases = [
    [screen(), 0],
    [screen({ job: syntheticJob("3") }), 1],
    [screen({ job: queuedJob() }), 1],
    [screen({ job: review }), 2],
    [screen({ job: syntheticJob("2") }), 3],
    [screen({ job: failedJob() }), 2],
  ];
  const expected = [0, 1, 1, 2, 3, 2];
  cases.forEach(([html, step], index) => {
    assert.equal(openStep(html), expected[index], `case ${index}`);
    assert.equal(step, expected[index]);
  });
  assert.equal(intakeStep({}), 0);
  assert.equal(intakeStep({ job: syntheticJob("3") }), 1);
  assert.equal(intakeStep({ job: queuedJob() }), 1);
  assert.equal(intakeStep({ job: review }), 2);
  assert.equal(intakeStep({ job: syntheticJob("2") }), 3);
  assert.equal(intakeStep({ job: failedJob() }), 2);
  assert.equal(intakeStep({ preview: { status: "committed" } }), 3);
  assert.equal(intakeStep({ preview: { status: "preview" } }), 2);
  assert.equal(intakeStep({ sending: true }), 1);
});

test("technical words stay in 기록", () => {
  const stepped = (job) => ({ ...job, steps: [...NODE_ORDER] });
  const jobs = [stepped(syntheticJob("3")), stepped(syntheticJob("2")), stepped(syntheticJob("1"))];
  for (const job of jobs) {
    const visible = text(screen({ job }));
    for (const node of NODE_ORDER) {
      assert.doesNotMatch(visible, new RegExp(`(?<![A-Za-z_])${node}(?![A-Za-z_])`), node);
    }
    assert.doesNotMatch(visible, /→/);
    assert.doesNotMatch(visible, /보낸 곳/);
    assert.doesNotMatch(visible, /돌린 곳/);
    assert.doesNotMatch(visible, /modal/);
    assert.doesNotMatch(visible, /자동 제안/);
    assert.doesNotMatch(visible, new RegExp(job.job_id.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
    assert.doesNotMatch(visible, /[0-9a-f]{12,}/i);
  }
  const panel = renderToStaticMarkup(
    h(JobsPanel, { guild: "g-test", role: "operator", job: stepped(syntheticJob("3")), rerunEnabled: false }),
  );
  assert.match(panel, /frame → evidence/);
  const shell = read("../../features/shell/view.js");
  assert.match(shell, /<summary>기록<\/summary>/);
  assert.match(shell, /id="intake-record"/);
  assert.doesNotMatch(shell, /접수 작업 자세히 보기/);
});

test("a running job shows elapsed seconds", () => {
  const running = (seconds) => ({
    status: "running",
    job_id: "synth-job-live",
    unfinished: true,
    step: "evidence",
    step_seconds: seconds,
    issues: [],
    steps: [],
  });
  const seven = screen({ job: running(7) });
  assert.match(text(seven), /탭과 칸을 읽는 중 · 7초째/);
  assert.match(seven, /data-seconds="7"/);
  assert.match(seven, /id="intake-job-progress"[^>]*max="9"/);
  assert.match(seven, /id="intake-job-progress"[^>]*value="2"/);
  assert.match(seven, /aria-busy="true"/);

  const minutes = screen({ job: running(120) });
  assert.match(text(minutes), /2분째/);

  const queued = screen({ job: queuedJob() });
  assert.match(text(queued), /작업 서버를 기다리는 중 · 12초째/);
  assert.match(queued, /aria-busy="true"/);

  assert.match(plainLiveText({ status: "running", step: "unknown-node", seconds: 3 }), /읽는 중/);
  assert.match(plainLiveText({ status: "running", step: null, seconds: 3 }), /읽는 중/);
});

test("알아 둘 것 are plain sentences", () => {
  const job = {
    status: "confirmed",
    unfinished: false,
    job_id: "synth-job-notes",
    issues: [
      { kind: "policy_unresolved", severity: "warn", guild_apply: "applied", retry: false, message: "m", code: "c", tab_index: 4, cells: [], count: 1 },
      { kind: "missing_tab_ref", severity: "warn", guild_apply: "applied", retry: false, message: "m", code: "c", tab_index: 1, cells: [], count: 1 },
    ],
    guide: {
      headline: "시트를 넣었어요.",
      next_steps: [],
      issues: [{ kind: "missing_tab_ref", tab_index: 1, tab_name: "합성탭", fix_prompt: "" }],
    },
    gates: {},
    steps: [],
  };
  const html = screen({ job });
  const notes = html.match(/<section id="intake-notes"[\s\S]*?<\/section>/)[0];
  const items = [...notes.matchAll(/<li\b[^>]*>([\s\S]*?)<\/li>/g)].map(([, inner]) =>
    text(inner.replace(/<a\b[\s\S]*?<\/a>/g, "").replace(/<form\b[\s\S]*?<\/form>/g, "")).trim(),
  );
  assert.ok(items.length >= 2, notes);
  for (const line of items) {
    assert.ok(/[.요]$/.test(line), line);
    assert.doesNotMatch(line, / · /);
  }
  assert.ok(items.some((line) => line.startsWith("‘합성탭’ 탭: ")));
  assert.doesNotMatch(html, /시트를 저장하며 서비스가 처리한 것이에요/);
  const panel = renderToStaticMarkup(h(JobsPanel, { guild: "g-test", role: "operator", job, rerunEnabled: false }));
  assert.doesNotMatch(panel, /id="jobs-info"/);
  assert.doesNotMatch(panel, /id="jobs-open"/);
  const noteCss = read("../../components/IntakeScreen.module.css");
  assert.match(cssRuleBody(noteCss, ".issueRow"), /flex-direction:\s*column/);
  assert.match(cssRuleBody(noteCss, ".issueAction"), /justify-self:\s*start/);
  assert.match(cssRuleBody(noteCss, ".issueAction"), /min-height:\s*var\(--touch\)/);
});

test("lists over five rows fold under 더 보기", () => {
  const seven = screen({ initialPreview: previewTabs(7) });
  const tabs = sliceUntil(seven, "intake-tabs", "intake-commit") || seven.slice(seven.indexOf('id="intake-tabs"'));
  const detailsAt = tabs.indexOf("<details");
  assert.ok(detailsAt > 0);
  const outside = tabs.slice(0, detailsAt);
  assert.equal((outside.match(/intake-tab-row/g) || []).length, 5);
  assert.match(tabs, /더 보기 \(2\)/);
  assert.match(tabs, /접기/);

  const five = screen({ initialPreview: previewTabs(5) });
  assert.doesNotMatch(five, /더 보기/);

  const first = renderToStaticMarkup(
    h(JobsPanel, { guild: "g-test", role: "operator", job: null, list: jobRows(7, 0), rerunEnabled: false }),
  );
  assert.match(first, /더 보기 \(2\)/);
  const firstFold = first.match(/<details class="more"([^>]*)>/);
  assert.ok(firstFold);
  assert.doesNotMatch(firstFold[1], /\bopen\b/);

  const last = renderToStaticMarkup(
    h(JobsPanel, { guild: "g-test", role: "operator", job: null, list: jobRows(7, 6), rerunEnabled: false }),
  );
  const lastFold = last.match(/<details class="more"([^>]*)>/);
  assert.ok(lastFold);
  assert.match(lastFold[1], /\bopen\b/);

  const short = renderToStaticMarkup(
    h(JobsPanel, { guild: "g-test", role: "operator", job: null, list: jobRows(5, 0), rerunEnabled: false }),
  );
  assert.doesNotMatch(short, /더 보기/);
});

test("skeleton and steps components", () => {
  assert.equal(renderToStaticMarkup(h(EmptyState, null, "x")), `<p class="sub ui-empty">x</p>`);
  const loading = renderToStaticMarkup(h(EmptyState, { loading: true, lines: 3 }, "불러오는 중"));
  assert.match(loading, /aria-busy="true"/);
  assert.equal((loading.match(/data-skeleton-line/g) || []).length, 3);
  assert.match(loading, /불러오는 중/);

  const steps = renderToStaticMarkup(h(StepIndicator, { steps: INTAKE_STEPS, current: 2 }));
  assert.deepEqual(
    [...steps.matchAll(/data-state="([^"]+)"/g)].map((match) => match[1]),
    ["done", "done", "current", "todo"],
  );
  assert.equal((steps.match(/✓/g) || []).length, 2);
  assert.equal((steps.match(/aria-current="step"/g) || []).length, 1);
  assert.doesNotMatch(steps, /data-step-open/);
  const ol = steps.match(/<ol([^>]*)>/)[1];
  assert.doesNotMatch(ol, /\bui-steps\b/);
  const stepCss = read("../../components/ui/StepIndicator.module.css");
  assert.doesNotMatch(stepCss, /text-align\s*:\s*center/);
});

test("only the operator gets the intake screen", () => {
  assert.notEqual(resolveView({ area: "intake" }, "approver", null).area, "intake");
  assert.notEqual(resolveView({ area: "intake" }, "member", null).area, "intake");
  assert.equal(resolveView({ area: "intake" }, "operator", null).area, "intake");
});

test("css: desktop grid stretches, more sticks to the foot, nothing overflows", () => {
  const css = read("../../components/IntakeScreen.module.css");
  const desktop = css.match(/@media \(min-width: 1024px\)\s*\{[\s\S]*?repeat\(3, minmax\(0, 1fr\)\)/);
  assert.ok(desktop, "desktop grid is 3 columns");
  assert.match(css, /\.board\s*\{[^}]*align-items:\s*stretch/);
  assert.match(css, /flex-direction:\s*column/);
  assert.match(css, /\.more:not\(\[open\]\)\s*\{[^}]*margin-top:\s*auto/);
  const openSelf = [...css.matchAll(/\.more\[open\]\s*\{([^}]*)\}/g)];
  assert.ok(openSelf.length);
  for (const [, body] of openSelf) {
    assert.doesNotMatch(body, /margin-top:\s*auto/);
  }
  assert.match(css, /overflow-wrap:\s*anywhere/);
  assert.doesNotMatch(css, /ellipsis/);
  assert.doesNotMatch(css, /nowrap/);
});

test("open more keeps the same row gap", () => {
  const intake = read("../../components/IntakeScreen.module.css");
  const jobs = read("./JobsPanel.module.css");
  const intakeOpen = cssRuleBody(intake, ".more[open]");
  const jobsOpen = cssRuleBody(jobs, ".more[open]");
  assert.match(intakeOpen, /padding-top:\s*0/);
  assert.match(jobsOpen, /padding-top:\s*0/);
  const tabGap = gapOf(cssRuleBody(intake, ".tabList"));
  const restTabGap = gapOf(cssRuleBody(intake, ".more[open] .tabList"));
  assert.ok(tabGap, "tab list has a gap");
  assert.equal(restTabGap, tabGap);
  const jobGap = gapOf(cssRuleBody(jobs, ".list ol"));
  const restJobGap = gapOf(cssRuleBody(jobs, ".more[open] ol"));
  assert.ok(jobGap, "job list has a gap");
  assert.equal(restJobGap, jobGap);
});

test("sending is not derived from busy", () => {
  const src = read("../../components/IntakeScreen.js");
  assert.doesNotMatch(src, /sending = Boolean\(busy/);
  assert.match(src, /sendKind/);
  const call = src.match(/intakeStep\(\{[\s\S]*?\}\)/)[0];
  assert.doesNotMatch(call, /\bbusy\b/);
});
