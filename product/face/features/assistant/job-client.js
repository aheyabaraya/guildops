import { ROLE_PACK } from "./pack.js";

export const ASSISTANT_MESSAGES = {
  assistant_daily_spent: "오늘 쓸 수 있는 질문을 다 썼어요. 내일 다시 물어봐요.",
  question_too_long: "질문이 너무 길어요. 짧게 줄여 다시 적어 주세요.",
  chat_rate_limited: "질문이 너무 빨라요. 잠시 뒤 다시 보내 주세요.",
  chat_budget_spent: "오늘 이 길드의 대화 한도를 다 썼어요. 내일 다시 쓸 수 있어요.",
  model_login_required: "로컬 claude 로그인이 필요해요.",
  model_failed: "답을 만들지 못했어요. 다시 시도해 주세요.",
  job_server_unreachable: "작업 서버에 닿지 못했어요. 잠시 뒤 다시 시도해 주세요.",
  model_off: ROLE_PACK.model_off_sentence,
};

const DETAIL_CODES = new Set([
  "assistant_daily_spent",
  "chat_rate_limited",
  "chat_budget_spent",
  "question_too_long",
  "model_login_required",
]);

export function hasJobServer(env = process.env) {
  return Boolean(env.GUILDOPS_JOB_URL && env.GUILDOPS_JOB_TOKEN);
}

function detailOf(body) {
  const detail = body?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && typeof detail.detail === "string") return detail.detail;
  return "";
}

function fail(code, extra = {}) {
  const err = new Error(ASSISTANT_MESSAGES[code] || code);
  err.code = code;
  Object.assign(err, extra);
  return err;
}

export async function assistantStep({ env = process.env, fetchImpl = globalThis.fetch, body, signal } = {}) {
  const base = String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) throw fail("job_server_unreachable");
  let res;
  try {
    res = await fetchImpl(`${base}/assistant/step`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-job-token": token },
      body: JSON.stringify(body),
      cache: "no-store",
      signal,
    });
  } catch (err) {
    if (signal?.aborted || err?.name === "AbortError") throw err;
    throw fail("job_server_unreachable");
  }
  let payload = {};
  try {
    payload = await res.json();
  } catch {
    payload = {};
  }
  if (!res.ok) {
    const detail = detailOf(payload);
    const code = DETAIL_CODES.has(detail) ? detail : "model_failed";
    throw fail(code, { limit: payload.limit, status: res.status });
  }
  return payload;
}

export function fakeAssistant(script) {
  const steps = Array.isArray(script) ? [...script] : [];
  let index = 0;
  return async function step(body) {
    const next = index < steps.length ? steps[index] : steps[steps.length - 1];
    index += 1;
    return typeof next === "function" ? next(body) : next;
  };
}
