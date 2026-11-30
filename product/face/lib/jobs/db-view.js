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
    guide: null,
  };
}
