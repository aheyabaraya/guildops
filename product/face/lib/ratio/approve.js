// Applying a ratio draft on the work server (stream A's contract). D95 (min, 2026-12-01): the operator applies ratios
// alone; there is no second approver for ratios (money still has one). The operator's 적용해요 does three things in
// order: 1) if a derived ratio's number is not lifted yet, POST /policy/lift with the operator as `actor` and as
// `approved_by`; 2) POST /policy/apply with the draft's ratios; 3) only then the caller records the version in the
// store (050 apply_ratio_draft). Any refusal stops before the next call, so a failed lift never
//    reaches /policy/apply and the store records nothing. The server decides every rule; nothing is computed here.
const TIMEOUT_MS = 10_000;
// Lift and apply recalculate the guild's calc store; a real workbook (~25k cells) takes far longer than 5s, and a
// timeout here showed the approver 503 while the server went on (QA 2026-12-01). They get two minutes.
export const WRITE_TIMEOUT_MS = 120_000;

export const APPROVE_MESSAGES = {
  off: "작업 서버가 꺼져 있어 반영할 수 없어요.",
  unavailable: "작업 서버에 연결하지 못했어요. 지금은 반영할 수 없어요.",
  actor_unknown: "적용하는 사람을 알 수 없어요. 다시 로그인해 주세요.",
  approver_must_differ: "작업 서버가 아직 두 사람 확인을 요구해 수식 안 숫자를 올리지 못했어요. 작업 서버를 다시 배포한 뒤 적용해 주세요.",
  not_liftable: "이 수는 이 길드의 lift 대상이 아니에요. 화면을 새로 고쳐 주세요.",
  bad_targets: "lift할 수를 다시 골라 주세요.",
  proof_diff: "lift 전후 계산이 맞지 않아 적용을 멈췄어요. 시트를 확인해 주세요.",
  lift_failed: "수식 안 숫자를 올리지 못해 비율을 적용하지 않았어요.",
  pct_not_100: "작업 서버가 합계를 100%로 받지 않았어요.",
  bad_percent: "퍼센트는 0부터 100까지의 정수로 적어 주세요.",
  not_adjustable: "이 비율은 조정할 수 없어요. 시트의 공식 안 숫자예요.",
  derived_rate: "판매 합계에서 계산되는 비율은 직접 바꿀 수 없어요.",
  no_policy: "작업 서버에 정책 파일이 없어요.",
  no_calc_store: "작업 서버에 계산 정의가 없어요. 시트를 먼저 넣어 주세요.",
  no_change: "바뀐 비율이 없어요.",
  apply_failed: "반영하지 못했어요.",
  // 064: a sheet job of this guild runs on the work server (or started during the write, which was undone there)
  job_running: "시트 분석이 도는 중이라 지금은 반영하지 않았어요. 분석이 끝난 뒤 다시 눌러 주세요.",
  job_started: "시트 분석이 도는 중이라 지금은 반영하지 않았어요. 분석이 끝난 뒤 다시 눌러 주세요.",
};

function serverBase(env) {
  return String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
}

async function call(fetchImpl, url, token, method, body, timeoutMs = TIMEOUT_MS) {
  let res;
  try {
    res = await fetchImpl(url, {
      method,
      headers: body === undefined ? { "x-job-token": token } : { "content-type": "application/json", "x-job-token": token },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (err) {
    console.error(`[ratio] ${method} ${new URL(url).pathname.split("/").slice(0, 3).join("/")} failed: ${err?.name || "error"}`);
    return { ok: false, status: 503, detail: "unavailable" };
  }
  if (res.status !== 200) console.error(`[ratio] ${method} ${new URL(url).pathname.split("/").slice(0, 3).join("/")} -> ${res.status}`);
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
  return stage === "lift" ? APPROVE_MESSAGES.lift_failed : APPROVE_MESSAGES.apply_failed;
}

// The lifts this approval must make: derived ratios whose number is still written inside the formula.
export function liftKeysOf(policy) {
  return (Array.isArray(policy?.ratios) ? policy.ratios : [])
    .filter((row) => row && row.derived_by && !row.lifted && typeof row.key === "string")
    .map((row) => row.key);
}

// The ratios this approval sends are already the work server's current values (an earlier press applied them and its
// answer was lost, QA 2026-12-01 #4): applying them again would recalculate the whole sheet for nothing.
export function ratiosAlreadyApplied(policy, ratios) {
  const list = Array.isArray(ratios) ? ratios : [];
  if (!list.length) return false;
  const current = new Map((Array.isArray(policy?.ratios) ? policy.ratios : []).map((row) => [row?.key, row]));
  return list.every((row) => {
    const now = current.get(row?.key);
    return now && typeof now.pct === "number" && typeof row.pct === "number" && Math.abs(now.pct - row.pct) < 1e-9;
  });
}

// Returns {ok: true, lifted: [keys], already?: true} or {ok: false, status, message, stage}.
export async function applyDraftOnServer({ guild, actorId, ratios, env = process.env, fetchImpl = fetch }) {
  const base = serverBase(env);
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { ok: false, status: 503, stage: "off", message: APPROVE_MESSAGES.off };
  if (!actorId) return { ok: false, status: 400, stage: "check", message: APPROVE_MESSAGES.actor_unknown };
  const guildPath = encodeURIComponent(guild);
  const read = await call(fetchImpl, `${base}/policy/${guildPath}`, token, "GET");
  if (!read.ok) {
    if (read.status === 404) return { ok: false, status: 404, stage: "read", message: APPROVE_MESSAGES.no_policy };
    return { ok: false, status: 503, stage: "read", message: APPROVE_MESSAGES.unavailable };
  }
  const keys = liftKeysOf(read.json);
  if (!keys.length && ratiosAlreadyApplied(read.json, ratios)) return { ok: true, lifted: [], already: true };
  const lifted = [];
  if (keys.length) {
    const lift = await call(fetchImpl, `${base}/policy/lift`, token, "POST", {
      guild, keys, actor: actorId, approved_by: actorId,
    }, WRITE_TIMEOUT_MS);
    if (!lift.ok) {
      const status = lift.status === 404 || lift.status === 409 || lift.status === 400 ? lift.status : 503;
      return { ok: false, status, stage: "lift", message: sentence("lift", lift.detail) };
    }
    lifted.push(...keys);
  }
  const applied = await call(fetchImpl, `${base}/policy/apply`, token, "POST", { guild, ratios, actor: actorId }, WRITE_TIMEOUT_MS);
  if (!applied.ok) {
    const status = applied.status === 400 || applied.status === 404 || applied.status === 409 ? applied.status : 503;
    return { ok: false, status, stage: "apply", message: sentence("apply", applied.detail) };
  }
  return { ok: true, lifted };
}
