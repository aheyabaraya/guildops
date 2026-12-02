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

export function dbJobView(row, { now = Date.now() } = {}) {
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
    at: jobTimeText(row.created_at),
    run_id: row.run_id || null,
    status,
    step: row.step || null,
    // The worker writes `step` at each node start and the same statement sets updated_at, so while a job runs
    // updated_at is when the current step began. Seconds, or null when the row has no usable time.
    step_seconds: status === "running" ? secondsSince(row.updated_at, now) : null,
    // the same moment as a time, so the page's clock can keep counting after the server drew it
    step_started_at: status === "running" && secondsSince(row.updated_at, now) != null ? new Date(Number(now) - secondsSince(row.updated_at, now) * 1000).toISOString() : null,
    // Seconds since the job was queued (created_at), while it is queued: the panel counts them so a waiting job moves.
    queued_seconds: status === "queued" ? secondsSince(row.created_at, now) : null,
    queued_started_at: status === "queued" && secondsSince(row.created_at, now) != null ? new Date(Number(now) - secondsSince(row.created_at, now) * 1000).toISOString() : null,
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
    binding_store: bindingStoreView(summary.binding_store),
  };
}

// 060 (preview 2026-12-02): the work server's store of a confirmed sheet into the screens (048 binding_store). Only
// the state and the short failure code / constraint name (identifiers, never a value); null before a store ran.
export function bindingStoreView(raw) {
  const value = asObject(raw);
  const status = value.status === "stored" || value.status === "failed" ? value.status : "";
  if (!status) return null;
  const code = typeof value.code === "string" && /^[a-z0-9_:.-]{1,80}$/.test(value.code) ? value.code : "";
  const constraint = typeof value.constraint === "string" && /^[a-z0-9_]{1,63}$/.test(value.constraint) ? value.constraint : "";
  return { status, code: code || null, constraint: constraint || null };
}

// The sheet was confirmed but the screens still show the earlier sheet: a plain 확정됨 would hide it (060). 064: the
// same file uploaded again (unchanged) retries that store; its failure is shown the same way.
export function bindingStoreFailed(job) {
  return (job?.status === "confirmed" || job?.status === "unchanged") && job?.binding_store?.status === "failed";
}

// The job's badge: 확정됨 says the screens were filled only when they were. An unchanged job that stored the screens an
// earlier store left out (064) says so.
export function jobBadgeText(job) {
  if (bindingStoreFailed(job)) return `${jobStatusText(job?.status)} · 화면에 못 실음`;
  if (job?.status === "unchanged" && job?.binding_store?.status === "stored") return "변경 없음 · 화면에 다시 실음";
  return jobStatusText(job?.status);
}

// The light read the panel polls while a job is queued or running (2026-12-01 hosted walkthrough: the panel stayed on
// "대기 중" until a manual reload). Only the state and two counters; no summary, no issues, nothing from the workbook.
// Seconds are counted on the server so the browser's clock never matters.
export function jobStatusView(row, { now = Date.now() } = {}) {
  if (!row || !row.id) return null;
  const status = String(row.status || "");
  return {
    job_id: String(row.id),
    status,
    step: text(row.step, 60) || null,
    unfinished: status === "queued" || status === "running",
    step_seconds: status === "running" ? secondsSince(row.updated_at, now) : null,
    queued_seconds: status === "queued" ? secondsSince(row.created_at, now) : null,
  };
}

function secondsSince(value, now) {
  const date = value instanceof Date ? value : new Date(String(value || ""));
  if (Number.isNaN(date.getTime()) || !value) return null;
  return Math.max(0, Math.floor((Number(now) - date.getTime()) / 1000));
}

// 2026-12-02 (a Zeus-size sheet on the preview): the job row stayed `running · implement` after the job server's
// container had gone, and the panel kept counting as if it were moving. A running job whose step has not moved for
// this long is the one the next wake puts back in the queue (ax-agent/jobserver/worker.py STALE_MINUTES, the same
// number, checked by jobserver/test_modal_app.py). It is longer than the job function's 60 min limit, so a live job on
// a big sheet never reaches it. Opening or reloading the page wakes the job server (app/g/[guild]/page.js).
export const JOB_STALE_MINUTES = 70;
export const STALE_STEP_NOTE =
  "평소보다 오래 걸리고 있어요. 작업 서버가 도중에 멈췄을 수 있어요 — 화면을 새로 고치면 멈춘 작업을 다시 대기열에 넣어 처음부터 돌려요.";

// True when a running job's current step has stood still for the stale window (seconds since the step began).
export function isStaleStep(status, seconds) {
  return status === "running" && Number.isFinite(seconds) && seconds >= JOB_STALE_MINUTES * 60;
}

// "12초째" under a minute, then "2분 5초째" (2026-12-01 walkthrough #5: "방금 시작" never moved to seconds, so a running
// step gave no sign it was moving). The panel's clock (features/intake/JobLive.js) ticks this every second.
export function elapsedText(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "";
  const whole = Math.floor(seconds);
  const minutes = Math.floor(whole / 60);
  const rest = whole % 60;
  if (minutes < 1) return `${rest}초째`;
  return rest ? `${minutes}분 ${rest}초째` : `${minutes}분째`;
}

// The running job's current step with how long it has been on it: "evidence · 2분째". A step not yet written (the job was just
// claimed) says so instead of staying silent.
export function stepText(job) {
  if (job?.status !== "running") return "";
  const elapsed = elapsedText(job.step_seconds);
  const line = [job.step || "시작하는 중", elapsed].filter(Boolean).join(" · ");
  return isStaleStep(job.status, job.step_seconds) ? `${line} — ${STALE_STEP_NOTE}` : line;
}

// Where the job ran, in words. A job still running runs on the server it was sent to (044: a targeted job is taken only by
// that server), so it says so while it runs instead of leaving the place empty until the end (QA 2026-12-01).
export function ranOnText(job, empty = "기록 없음") {
  if (job?.ran_on) return `돌린 곳 ${job.ran_on}`;
  if (job?.status === "running") return `돌리는 곳 ${job.runner || "확인 중"}`;
  if (job?.status === "queued") return "돌린 곳 아직 없음";
  return `돌린 곳 ${empty}`;
}

// Which job server the job was sent to and which one ran it (044, #61). An older row has no target (any server could take
// it); a row finished before #61 does not say where it ran.
export function runnerLine(job) {
  const target = job?.runner ? job.runner : "지정 없음(어느 서버든)";
  return `작업 서버: 보낸 곳 ${target} · ${ranOnText(job)}`;
}

// H3: a job id in the address (?job=) must look like a uuid before it reaches SQL; anything else means "the newest".
const JOB_ID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isJobId(value) {
  return typeof value === "string" && JOB_ID_RE.test(value);
}

const STATUS_TEXT = {
  queued: "대기 중",
  running: "분석 중",
  confirmed: "확정됨",
  needs_review: "검토 대기",
  unchanged: "변경 없음",
  failed: "실패",
};

export function jobStatusText(status) {
  return STATUS_TEXT[status] || "진행 중";
}

// "11-30 17:22" in KST. Only the time a job was queued; no workbook text.
export function jobTimeText(value) {
  const date = value instanceof Date ? value : new Date(String(value || ""));
  if (Number.isNaN(date.getTime())) return "";
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Seoul",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    })
      .formatToParts(date)
      .map((part) => [part.type, part.value]),
  );
  return `${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
}

// The short job list for the panel (newest first): id, status, when, which server it went to and ran on.
export function jobListView(rows, selectedId) {
  return (Array.isArray(rows) ? rows : [])
    .filter((row) => row && isJobId(String(row.id || "")))
    .map((row) => {
      const status = String(row.status || "");
      return {
        job_id: String(row.id),
        status,
        status_text: jobStatusText(status),
        at: jobTimeText(row.created_at),
        runner: text(row.runner, 20) || null,
        ran_on: text(row.ran_on, 20) || null,
        ran_on_text: ranOnText({ status, runner: text(row.runner, 20) || null, ran_on: text(row.ran_on, 20) || null }, "-"),
        rerun: Boolean(row.rerun_of),
        selected: String(row.id) === String(selectedId || ""),
      };
    });
}

// Seconds on the current step at `now`, from step_started_at (null when unknown). The clock never goes below 0.
export function stepClockSeconds(startedAt, now) {
  const started = Date.parse(String(startedAt || ""));
  if (!startedAt || Number.isNaN(started)) return null;
  return Math.max(0, Math.floor((Number(now) - started) / 1000));
}
