// Graph client. Until 갈래 A's job server exists the chat runs a fake graph
// that emits the same event shape from the workbook structure (synthetic
// stages, honest unresolved). Event contract (C ← A), one JSON object each:
//   {type:"stage", stage, status:"running"|"done"|"failed", summary?}
//   {type:"proposal", items:[{tab_id, bundle|null, status:"proposed"|"unresolved", basis:[allowlisted words]}]}
//   {type:"issue", issue:{kind, tab_id, apply:false, message}}   // no values, no names
//   {type:"done", job_id}
// Stage ids follow ax-agent/graph.yaml order used in the chat.
import { randomUUID } from "node:crypto";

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
};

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

// Remote graph (갈래 A job server). POST /jobs then read NDJSON events.
export async function* runRemoteGraph({ baseUrl, job, signal, fetchImpl = fetch }) {
  const res = await fetchImpl(new URL("/jobs", baseUrl), {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(job),
    signal,
  });
  if (!res.ok) throw new Error(`graph_job_rejected_${res.status}`);
  const { job_id: jobId } = await res.json();
  const events = await fetchImpl(new URL(`/jobs/${encodeURIComponent(jobId)}/events`, baseUrl), { signal });
  if (!events.ok || !events.body) throw new Error(`graph_events_failed_${events.status}`);
  const decoder = new TextDecoder();
  let buffer = "";
  for await (const chunk of events.body) {
    buffer += decoder.decode(chunk, { stream: true });
    let nl;
    while ((nl = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, nl).trim();
      buffer = buffer.slice(nl + 1);
      if (line) yield JSON.parse(line);
    }
  }
  if (buffer.trim()) yield JSON.parse(buffer.trim());
}

export function graphBackend() {
  return process.env.GUILDOPS_GRAPH_URL ? "remote" : "fake";
}

export function runGraph({ structure, job, signal, delayMs }) {
  if (graphBackend() === "remote") {
    return runRemoteGraph({ baseUrl: process.env.GUILDOPS_GRAPH_URL, job, signal });
  }
  const envDelay = Number(process.env.GUILDOPS_FAKE_GRAPH_DELAY_MS);
  return runFakeGraph({ structure, signal, delayMs: delayMs ?? (Number.isFinite(envDelay) ? envDelay : 350) });
}
