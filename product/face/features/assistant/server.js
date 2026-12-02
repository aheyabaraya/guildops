// D109: the one AI chat modal's question route for a member (POST /g/<guild>/chat). The scope comes from the session
// (resolveWriteAccess), never from the request: a member who sends role=operator still gets the member's answer, and
// the dev role hint works only where the dev override is on (local fixture). Staff talk to the operator-chat routes
// (D92), which refuse a member (403); this route tells staff to use those.
import { resolveWriteAccess } from "../../lib/data/access.js";
import { faceRead } from "../../lib/data/read.js";
import { getStore } from "../../lib/data/store.js";
import { cookieValue, requireSameOrigin } from "../../lib/http.js";
import { normalizePeriod } from "../../lib/query.js";
import { admitTurn } from "../operator-chat/server/routes.js";
import { MEMBER_QUESTION_MAX, memberAnswer } from "./member-answer.js";
import { ASSISTANT_SCOPES, assistantBackend, assistantScope } from "./scope.js";

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

async function readBody(request) {
  try {
    const type = request.headers.get("content-type") || "";
    if (type.includes("application/json")) return (await request.json()) || {};
    const form = await request.formData();
    return Object.fromEntries(form.entries());
  } catch {
    return {};
  }
}

export async function askAssistant(request, { guild }) {
  if (!requireSameOrigin(request)) return json({ error: "csrf_rejected" }, 403);
  const body = await readBody(request);
  const url = new URL(request.url);
  const roleHint = String(url.searchParams.get("role") || body.role || "");
  const cookie = cookieValue(request);
  const store = getStore();
  const access = await resolveWriteAccess({ guildId: guild, roleHint, cookieValue: cookie, roles: [...ASSISTANT_SCOPES], store });
  if (!access.ok) return json({ error: access.status === 401 ? "unauthorized" : "forbidden" }, access.status === 401 ? 401 : 403);
  const scope = assistantScope(access.role);
  if (assistantBackend(scope) !== "member_numbers") {
    return json({ scope, backend: assistantBackend(scope), error: "use_operator_chat" }, 409);
  }
  const question = String(body.question || "").slice(0, MEMBER_QUESTION_MAX);
  if (!admitTurn(`member:${guild}`, 60)) return json({ scope, error: "rate_limited", answer: "잠시 뒤에 다시 물어요." }, 429);
  // The member's own 내 현황, read the way the page reads it (same session, same guild). Only their rows are in it.
  const { payload } = await faceRead({
    cookieValue: cookie,
    guild,
    area: "home",
    tab: null,
    period: normalizePeriod(body.period),
    roleHint: access.session?.dev ? "member" : "",
    store,
  });
  if (!payload?.ok || payload.role !== "member") return json({ scope, error: "read_failed", answer: "지금은 내 숫자를 읽지 못했어요. 화면을 새로 고쳐요." }, 503);
  return json({ scope, backend: "member_numbers", answer: memberAnswer(question, payload.data) });
}
