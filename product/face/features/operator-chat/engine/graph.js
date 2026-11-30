// Graph client. Two runners emit the same event shape (C ← A), one JSON object each:
//   {type:"queued", job_id}                                            // queue runner only: the ingest_jobs row
//   {type:"stage", stage, status:"running"|"done"|"failed", summary?}
//   {type:"proposal", items:[{tab_id, bundle|null, status:"proposed"|"unresolved", basis:[allowlisted words]}]}
//   {type:"issue", issue:{kind, tab_id, apply:false, message}}   // no values, no names
//   {type:"done", job_id}
// - queue (plan 22/23): the attachment goes through the web upload path — ingest_enqueue_upload (038) stores it in
//   ingest_files and queues ingest_jobs, POST /jobs/wake starts the job server, and GET /jobs/{id} is read until the job
//   ends. The job server's POST /jobs is never called (the hosted server refuses it: jobs are queued by the platform).
// - fake: no job server or no store that can queue (fixture backend, local UI work): synthetic stages from the
//   workbook structure, honest unresolved.
// Stage ids follow ax-agent/graph.yaml order used in the chat.
import { randomUUID } from "node:crypto";

import { jobServerConfigured, wakeJobServer } from "../../../lib/jobs/wake.js";
import { proposeBundle } from "./bundles.js";

export const STAGES = [
  { id: "inventory", label: "전수 조사" },
  { id: "fidelity", label: "검사" },
  { id: "calc_definition", label: "계산 정의" },
  { id: "triage", label: "분류" },
  { id: "review", label: "검토" },
];

export const ISSUE_KINDS = {
  function_refused: "엔진이 계산하지 않는 함수가 있어 이 탭은 원본 보기만 합니다.",
  truncated: "행·열이 커서 일부만 읽었습니다. 이 탭은 원본 보기만 합니다.",
  unresolved: "어느 묶음인지 정하지 못했습니다. 총무의 답이 필요합니다.",
  no_header: "머리글 줄을 찾지 못했습니다.",
  suspicious_label: "지시문처럼 보이는 탭 이름이나 머리글이라 가리고 AI에게 보내지 않았습니다. 원본은 그대로입니다.",
};
const JOB_ISSUE_MESSAGE = "작업 서버 분석에서 나온 항목입니다. 접수 작업 패널에서 자세히 봅니다.";

function sleep(ms, signal) {
  if (!ms) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(signal.reason || new Error("aborted"));
      },
      { once: true },
    );
  });
}

export async function* runFakeGraph({ structure, signal, delayMs = 0 }) {
  const tabs = structure.tabs;
  const step = async () => {
    if (signal?.aborted) throw signal.reason || new Error("aborted");
    await sleep(delayMs, signal);
  };

  yield { type: "stage", stage: "inventory", status: "running" };
  await step();
  const formulas = tabs.reduce((sum, tab) => sum + tab.formulas, 0);
  yield {
    type: "stage",
    stage: "inventory",
    status: "done",
    summary: { tabs: tabs.length, formulas, with_formulas: tabs.filter((tab) => tab.formulas > 0).length },
  };

  yield { type: "stage", stage: "fidelity", status: "running" };
  await step();
  const issues = [];
  for (const tab of tabs) {
    if (tab.refused_functions.length) issues.push({ kind: "function_refused", tab_id: tab.id, apply: false });
    if (tab.truncated) issues.push({ kind: "truncated", tab_id: tab.id, apply: false });
    if (tab.header_row == null && tab.rows > 0) issues.push({ kind: "no_header", tab_id: tab.id, apply: false });
    if (tab.suspicious) issues.push({ kind: "suspicious_label", tab_id: tab.id, apply: false });
  }
  for (const issue of issues) yield { type: "issue", issue: { ...issue, message: ISSUE_KINDS[issue.kind] } };
  yield {
    type: "stage",
    stage: "fidelity",
    status: "done",
    summary: { checked: tabs.filter((tab) => tab.formulas > 0).length, refused: issues.filter((i) => i.kind === "function_refused").length },
  };

  yield { type: "stage", stage: "calc_definition", status: "running" };
  await step();
  yield {
    type: "stage",
    stage: "calc_definition",
    status: "done",
    summary: { formula_tabs: tabs.filter((tab) => tab.formulas > 0 && !tab.refused_functions.length).length },
  };

  yield { type: "stage", stage: "triage", status: "running" };
  await step();
  const items = tabs.map((tab) => {
    const proposal = proposeBundle(tab.tokens);
    return { tab_id: tab.id, bundle: proposal.bundle, status: proposal.status, basis: proposal.basis, candidates: proposal.candidates || [] };
  });
  yield { type: "proposal", items };
  yield {
    type: "stage",
    stage: "triage",
    status: "done",
    summary: { proposed: items.filter((i) => i.status === "proposed").length, unresolved: items.filter((i) => i.status === "unresolved").length },
  };

  yield { type: "stage", stage: "review", status: "running" };
  await step();
  for (const item of items.filter((i) => i.status === "unresolved")) {
    yield { type: "issue", issue: { kind: "unresolved", tab_id: item.tab_id, apply: false, message: ISSUE_KINDS.unresolved } };
  }
  yield {
    type: "stage",
    stage: "review",
    status: "done",
    summary: { waiting_for_operator: items.filter((i) => i.status === "unresolved").length },
  };
  yield { type: "done", job_id: `fake-${randomUUID()}` };
}

// ax-agent graph nodes (ax-agent/pipeline/graph.py order) -> chat stages
export const STEP_STAGE = {
  frame: "inventory",
  evidence: "inventory",
  findings: "fidelity",
  options: "calc_definition",
  structure: "triage",
  human_packet: "review",
  implement: "review",
  judge_result: "review",
  handoff: "review",
};
const TERMINAL = new Set(["confirmed", "needs_review", "unchanged", "failed"]);
export const JOB_WAIT_MS = 280_000;

export class QueueRefused extends Error {
  constructor(code) {
    super(code);
    this.name = "QueueRefused";
    this.code = code;
  }
}

function tabId(index) {
  return `T${String(Number(index) + 1).padStart(2, "0")}`;
}

async function readJob({ base, token, jobId, fetchImpl, signal }) {
  const res = await fetchImpl(`${base}/jobs/${encodeURIComponent(jobId)}`, { headers: { "x-job-token": token }, cache: "no-store", signal });
  if (!res.ok) throw new Error(`graph_job_read_${res.status}`);
  return res.json();
}

// The attachment through the upload path, then the job's progress from the job server. `jobId` resumes a job queued by
// an earlier turn (retry) instead of queueing the file again.
export async function* runQueuedGraph({
  structure,
  job,
  buffer,
  uploadStore,
  jobId: existing = null,
  env = process.env,
  fetchImpl = globalThis.fetch,
  signal,
  pollMs = 2000,
  waitMs = JOB_WAIT_MS,
}) {
  const base = String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  let jobId = existing;
  if (!jobId) {
    try {
      jobId = (await uploadStore.queueUpload({ guildId: job.guild, actorId: job.actorId, bytes: buffer })).jobId;
    } catch (err) {
      throw new QueueRefused(err?.code || "queue_failed");
    }
  }
  yield { type: "queued", job_id: jobId };
  yield { type: "stage", stage: "inventory", status: "running" };
  await wakeJobServer({ env, fetchImpl });
  const started = Date.now();
  const seen = new Map([["inventory", "running"]]);
  let current = null;
  for (;;) {
    if (signal?.aborted) throw signal.reason || new Error("aborted");
    current = await readJob({ base, token, jobId, fetchImpl, signal });
    const at = STEP_STAGE[current.step] || null;
    if (at) {
      for (const stage of STAGES) {
        if (stage.id === at) break;
        if (seen.get(stage.id) !== "done") {
          seen.set(stage.id, "done");
          yield { type: "stage", stage: stage.id, status: "done" };
        }
      }
      if (!seen.has(at)) {
        seen.set(at, "running");
        yield { type: "stage", stage: at, status: "running" };
      }
    }
    if (TERMINAL.has(current.status)) break;
    if (Date.now() - started > waitMs) throw new Error("graph_wait_timeout");
    await sleep(pollMs, signal);
  }
  if (current.status === "failed") throw new Error("graph_job_failed");
  for (const stage of STAGES) {
    if (seen.get(stage.id) !== "done") {
      if (!seen.has(stage.id)) yield { type: "stage", stage: stage.id, status: "running" };
      seen.set(stage.id, "done");
      yield { type: "stage", stage: stage.id, status: "done", summary: stage.id === "review" ? { job_status: current.status } : undefined };
    }
  }
  const ids = new Set(structure.tabs.map((tab) => tab.id));
  for (const row of current.issues || []) {
    const id = row.tab_index == null ? null : tabId(row.tab_index);
    if (id && !ids.has(id)) continue;
    yield { type: "issue", issue: { kind: String(row.kind), tab_id: id, apply: false, count: Number(row.count) || 0, message: ISSUE_KINDS[row.kind] || JOB_ISSUE_MESSAGE } };
  }
  for (const tab of structure.tabs) {
    if (tab.suspicious) yield { type: "issue", issue: { kind: "suspicious_label", tab_id: tab.id, apply: false, message: ISSUE_KINDS.suspicious_label } };
  }
  // Bundle proposals stay the face's allowlisted rule proposal until the job server exposes per-tab bundles; the chat
  // model reads the run's own bundles through the job id.
  const items = structure.tabs.map((tab) => {
    const proposal = proposeBundle(tab.tokens);
    return { tab_id: tab.id, bundle: proposal.bundle, status: proposal.status, basis: proposal.basis, candidates: proposal.candidates || [] };
  });
  yield { type: "proposal", items };
  for (const item of items.filter((i) => i.status === "unresolved")) {
    yield { type: "issue", issue: { kind: "unresolved", tab_id: item.tab_id, apply: false, message: ISSUE_KINDS.unresolved } };
  }
  yield { type: "done", job_id: jobId };
}

export function graphBackend({ env = process.env, uploadStore = null } = {}) {
  return jobServerConfigured(env) && typeof uploadStore?.queueUpload === "function" ? "queue" : "fake";
}

export function runGraph({ structure, job, signal, delayMs, buffer, uploadStore, jobId, env = process.env }) {
  if (graphBackend({ env, uploadStore }) === "queue") {
    return runQueuedGraph({ structure, job, buffer, uploadStore, jobId, env, signal });
  }
  const envDelay = Number(env.GUILDOPS_FAKE_GRAPH_DELAY_MS);
  return runFakeGraph({ structure, signal, delayMs: delayMs ?? (Number.isFinite(envDelay) ? envDelay : 350) });
}
