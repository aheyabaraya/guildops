// One ingest_jobs row (with its ingest_issues) -> the intake job panel (B4). Pure.
// Contract (stream A): "분류 다시 실행" only when the job waits for review and an issue is classification_failed or
// model_failed. Issue lines keep the catalog sentence, the tab position and cell addresses, never cell values.
const RERUN_KINDS = new Set(["classification_failed", "model_failed"]);
const ISSUE_KEYS = ["kind", "severity", "guild_apply", "retry", "message", "code", "tab_index", "count"];

function asObject(value) {
  if (!value) return {};
  if (typeof value === "string") {
    try {
      return JSON.parse(value) || {};
    } catch {
      return {};
    }
  }
  return typeof value === "object" ? value : {};
}

const text = (value, max) => (typeof value === "string" ? value.slice(0, max) : "");

// The compact operator guide the work server stores in ingest_jobs.summary.guide (from the run's operator_guide.json):
// headline, next steps and one paste-ready sentence per issue. A row written before the guide was stored, or one with
// no headline, is no guide (the panel then says so), never an invented one.
export function guideView(raw) {
  const guide = asObject(raw);
  const headline = text(guide.headline, 200);
  if (!headline) return null;
  return {
    headline,
    next_steps: (Array.isArray(guide.next_steps) ? guide.next_steps : []).map((step) => text(step, 200)).filter(Boolean).slice(0, 10),
    issues: (Array.isArray(guide.issues) ? guide.issues : []).slice(0, 50).map((row) => ({
      kind: text(row?.kind, 40),
      tab_index: Number.isInteger(row?.tab_index) ? row.tab_index : null,
      tab_name: text(row?.tab_name, 100),
      fix_prompt: text(row?.fix_prompt, 400),
    })),
    tabs: (Array.isArray(guide.tabs) ? guide.tabs : []).slice(0, 200).filter((tab) => Number.isInteger(tab?.tab_index)).map((tab) => ({
      tab_index: tab.tab_index,
      area: text(tab.area, 20),
      screens: (Array.isArray(tab.screens) ? tab.screens : []).map((screen) => text(screen, 60)).filter(Boolean).slice(0, 5),
    })),
  };
}

const COUNT_KEYS = ["keep", "combine", "discard", "unresolved"];

function counts(value) {
  if (!value || typeof value !== "object") return null;
  const out = {};
  for (const key of COUNT_KEYS) if (Number.isInteger(value[key]) && value[key] > 0) out[key] = value[key];
  return out;
}

// proposal (service_binding.json, before review) -> review changes -> confirmed binding. Counts only.
export function decisionsView(raw) {
  const value = asObject(raw);
  if (!value.proposed) return null;
  return {
    proposed: counts(value.proposed),
    review_changes: Number.isInteger(value.review_changes) ? value.review_changes : null,
    confirmed: counts(value.confirmed),
  };
}

export function dbJobView(row) {
  if (!row || !row.id) return null;
  const summary = asObject(row.summary);
  const issues = (Array.isArray(row.issues) ? row.issues : []).map((issue) => {
    const line = {};
    for (const key of ISSUE_KEYS) line[key] = issue?.[key] ?? null;
    const cells = typeof issue?.cells === "string" ? asObject(issue.cells) : issue?.cells;
    line.cells = (Array.isArray(cells) ? cells : []).slice(0, 50).map(String);
    return line;
  });
  const byKind = asObject(summary.issue_summary).by_kind || {};
  const kinds = new Set([...issues.map((issue) => issue.kind), ...Object.keys(byKind).filter((kind) => byKind[kind])]);
  const status = String(row.status || "");
  const steps = (Array.isArray(summary.node_log) ? summary.node_log : [])
    .map((node) => (typeof node === "string" ? node : String(node?.node || node?.name || "")))
    .filter(Boolean);
  return {
    job_id: String(row.id),
    run_id: row.run_id || null,
    status,
    step: row.step || null,
    origin: "job",
    rerun_of: row.rerun_of ? String(row.rerun_of) : null,
    // 044: the server the face sent the job to (null: an older row any server could take) and the one that ran it (#61)
    runner: text(row.runner, 20) || null,
    ran_on: text(summary.ran_on, 20) || null,
    gates: {
      confirmed_ok: status === "confirmed",
      strict_pass: Boolean(summary.strict_pass),
      verify_pass: Boolean(summary.verify_pass),
    },
    steps,
    issues,
    issue_total: Number(asObject(summary.issue_summary).total) || issues.length,
    can_rerun: status === "needs_review" && [...kinds].some((kind) => RERUN_KINDS.has(kind)),
    unfinished: status === "queued" || status === "running",
    guide: guideView(summary.guide),
    decisions: decisionsView(summary.decisions),
  };
}

// Which job server the job was sent to and which one ran it (044, #61). An older row has no target (any server could take
// it); a job not finished yet has not run anywhere; a row finished before #61 does not say where it ran.
export function runnerLine(job) {
  const target = job?.runner ? job.runner : "지정 없음(어느 서버든)";
  const unfinished = job?.status === "queued" || job?.status === "running";
  const ran = job?.ran_on ? job.ran_on : unfinished ? "아직 없음" : "기록 없음";
  return `작업 서버: 보낸 곳 ${target} · 돌린 곳 ${ran}`;
}
