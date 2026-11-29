// Approving a ratio draft on the work server (stream A's contract). The approver's yes does three things in order:
// 1) if a derived ratio's number is not lifted yet, POST /policy/lift with the proposer as `actor` and the approver as
//    `approved_by` (the lift needs two different people); 2) POST /policy/apply with the draft's ratios; 3) only then
//    the caller records the approval in the store. Any refusal stops before the next call, so a failed lift never
//    reaches /policy/apply and the store records nothing. The server decides every rule; nothing is computed here.
import { REASON_CODES, reasonSentence } from "../record/engine-reasons.js";
import { EVIDENCE_MESSAGES } from "./evidence.js";

const TIMEOUT_MS = 5000;

export const APPROVE_MESSAGES = {
  off: "작업 서버가 꺼져 있어 반영할 수 없어요.",
  unavailable: "작업 서버에 연결하지 못했어요. 지금은 반영할 수 없어요.",
  same_person: "초안을 만든 사람은 승인할 수 없어요. 다른 승인자가 승인해요.",
  proposer_unknown: "초안을 만든 사람을 알 수 없어 lift를 요청할 수 없어요. 초안을 다시 만들어 주세요.",
  approver_must_differ: "초안을 만든 사람과 승인자가 같아 lift를 승인할 수 없어요.",
  not_liftable: "이 수는 이 길드의 lift 대상이 아니에요. 화면을 새로 고쳐 주세요.",
  bad_targets: "lift할 수를 다시 골라 주세요.",
  proof_diff: "lift 전후 계산이 맞지 않아 승인을 멈췄어요. 시트를 확인해 주세요.",
  lift_failed: "lift를 승인하지 못해 비율을 반영하지 않았어요.",
  pct_not_100: "작업 서버가 합계를 100%로 받지 않았어요.",
  bad_percent: "퍼센트는 0부터 100까지의 정수로 적어 주세요.",
  not_adjustable: "이 비율은 조정할 수 없어요. 시트의 공식 안 숫자예요.",
  derived_rate: "판매 합계에서 계산되는 비율은 직접 바꿀 수 없어요.",
  no_policy: "작업 서버에 정책 파일이 없어요.",
  no_calc_store: "작업 서버에 계산 정의가 없어요. 시트를 먼저 넣어 주세요.",
  no_change: "바뀐 비율이 없어요.",
  apply_failed: "반영하지 못했어요.",
};

function serverBase(env) {
  return String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
}

async function call(fetchImpl, url, token, method, body) {
  let res;
  try {
    res = await fetchImpl(url, {
      method,
      headers: body === undefined ? { "x-job-token": token } : { "content-type": "application/json", "x-job-token": token },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { ok: false, status: 503, detail: "unavailable" };
  }
  if (res.status === 200) {
    let json = null;
    try {
      json = await res.json();
    } catch {
      json = null;
    }
    return { ok: true, status: 200, json };
  }
  let detail = "";
  try {
    detail = String((await res.json())?.detail || "");
  } catch {
    detail = "";
  }
  return { ok: false, status: res.status, detail };
}

// The code the server gave (its `detail`), mapped to a sentence. Unknown codes get the stage's generic sentence.
function sentence(stage, detail) {
  if (Object.prototype.hasOwnProperty.call(APPROVE_MESSAGES, detail)) return APPROVE_MESSAGES[detail];
  if (REASON_CODES.includes(detail)) return reasonSentence(detail);
  return stage === "lift" ? APPROVE_MESSAGES.lift_failed : APPROVE_MESSAGES.apply_failed;
}

// The lifts this approval must make: derived ratios whose number is still written inside the formula.
export function liftKeysOf(policy) {
  return (Array.isArray(policy?.ratios) ? policy.ratios : [])
    .filter((row) => row && row.derived_by && !row.lifted && typeof row.key === "string")
    .map((row) => row.key);
}

// Returns {ok: true, lifted: [keys]} or {ok: false, status, message, stage}.
// A draft that carries a nomination (038) is adopted first: the work server proves the named cells again, with the
// proposer as actor and this approver as approved_by, and the cut it adds must be the one the draft shows.
export async function approveDraftOnServer({ guild, proposerId, approverId, ratios, evidence = null, workbookRef = "", env = process.env, fetchImpl = fetch }) {
  const base = serverBase(env);
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { ok: false, status: 503, stage: "off", message: APPROVE_MESSAGES.off };
  if (proposerId && approverId && proposerId === approverId) {
    return { ok: false, status: 400, stage: "check", message: APPROVE_MESSAGES.same_person };
  }
  if (evidence) {
    if (!proposerId) return { ok: false, status: 400, stage: "adopt", message: APPROVE_MESSAGES.proposer_unknown };
    if (!workbookRef) return { ok: false, status: 400, stage: "adopt", message: EVIDENCE_MESSAGES.workbook };
    const adopt = await call(fetchImpl, `${base}/rates/evidence`, token, "POST", {
      guild, group: evidence.group, workbook_ref: workbookRef, tab_index: evidence.tab_index,
      total_cell: evidence.total_cell, distribute_cell: evidence.distribute_cell,
      actor: proposerId, approved_by: approverId, dry_run: false,
    });
    if (!adopt.ok) {
      const status = [400, 404, 409].includes(adopt.status) ? adopt.status : 503;
      return { ok: false, status, stage: "adopt", message: sentence("adopt", adopt.detail) };
    }
    if (adopt.json?.cut_key !== evidence.cut_key) {
      return { ok: false, status: 409, stage: "adopt", message: reasonSentence("evidence_changed") };
    }
  }
  const guildPath = encodeURIComponent(guild);
  const read = await call(fetchImpl, `${base}/policy/${guildPath}`, token, "GET");
  if (!read.ok) {
    if (read.status === 404) return { ok: false, status: 404, stage: "read", message: APPROVE_MESSAGES.no_policy };
    return { ok: false, status: 503, stage: "read", message: APPROVE_MESSAGES.unavailable };
  }
  const keys = liftKeysOf(read.json);
  const lifted = [];
  if (keys.length) {
    if (!proposerId) return { ok: false, status: 400, stage: "lift", message: APPROVE_MESSAGES.proposer_unknown };
    const lift = await call(fetchImpl, `${base}/policy/lift`, token, "POST", {
      guild, keys, actor: proposerId, approved_by: approverId,
    });
    if (!lift.ok) {
      const status = lift.status === 404 || lift.status === 409 || lift.status === 400 ? lift.status : 503;
      return { ok: false, status, stage: "lift", message: sentence("lift", lift.detail) };
    }
    lifted.push(...keys);
  }
  const applied = await call(fetchImpl, `${base}/policy/apply`, token, "POST", { guild, ratios, actor: approverId });
  if (!applied.ok) {
    const status = applied.status === 400 || applied.status === 404 ? applied.status : 503;
    return { ok: false, status, stage: "apply", message: sentence("apply", applied.detail) };
  }
  return { ok: true, lifted };
}
