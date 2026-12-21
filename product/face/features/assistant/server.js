// D109 + plan 24: POST /g/<guild>/chat. The scope comes from the session (resolveWriteAccess), never from the
// request: a member who sends role=operator still gets the member's turn. With a job server every role's question
// goes to POST /assistant/step (the job server calls the model; this face does the session reads). Without a job
// server a member still gets the code answer; staff get the model-off sentence.
import { resolveWriteAccess } from "../../lib/data/access.js";
import { faceRead } from "../../lib/data/read.js";
import { getStore } from "../../lib/data/store.js";
import { cookieValue, requireSameOrigin } from "../../lib/http.js";
import { normalizePeriod } from "../../lib/query.js";
import { SHOWCASE_REFUSALS, showcaseModelGate } from "../../lib/showcase.js";
import { admitTurn } from "../operator-chat/server/routes.js";
import { assistantUserKey, makeAssistantRead, makeAssistantStep, roleAssistantEnabled } from "./bind.js";
import { ASSISTANT_MESSAGES } from "./job-client.js";
import { runAssistantTurn } from "./loop.js";
import { memberAnswer } from "./member-answer.js";
import { ROLE_PACK, roleMaxUserChars } from "./pack.js";
import { ASSISTANT_SCOPES, assistantScope } from "./scope.js";

export { assistantUserKey, makeAssistantRead, makeAssistantStep, makeRoleAssistant, roleAssistantEnabled } from "./bind.js";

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

function sseResponse(run) {
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    async start(ctrl) {
      let open = true;
      const emit = (type, data) => {
        if (!open) return;
        try {
          ctrl.enqueue(encoder.encode(`event: ${type}\ndata: ${JSON.stringify(data)}\n\n`));
        } catch {
          open = false;
        }
      };
      try {
        await run(emit);
      } catch (err) {
        const code = err?.code && ASSISTANT_MESSAGES[err.code] ? err.code : "model_failed";
        emit("error", { code, message: ASSISTANT_MESSAGES[code] });
      } finally {
        emit("end", {});
        open = false;
        try {
          ctrl.close();
        } catch {
          /* already closed */
        }
      }
    },
  });
  return new Response(stream, {
    headers: {
      "content-type": "text/event-stream; charset=utf-8",
      "cache-control": "no-store",
      "x-accel-buffering": "no",
    },
  });
}

export async function askAssistant(request, { guild }, deps = {}) {
  if (!requireSameOrigin(request)) return json({ error: "csrf_rejected" }, 403);
  const body = await readBody(request);
  const url = new URL(request.url);
  const roleHint = String(url.searchParams.get("role") || body.role || "");
  const cookie = cookieValue(request);
  const store = deps.store || getStore();
  const access = await resolveWriteAccess({ guildId: guild, roleHint, cookieValue: cookie, roles: [...ASSISTANT_SCOPES], store });
  if (!access.ok) return json({ error: access.status === 401 ? "unauthorized" : "forbidden" }, access.status === 401 ? 401 : 403);
  const role = assistantScope(access.role);
  if (!role) return json({ error: "forbidden" }, 403);
  const question = String(body.question || "");
  const maxChars = roleMaxUserChars(role);
  if (!admitTurn(`assistant:${guild}`, deps.turnLimit)) {
    return json({ scope: role, error: "rate_limited", answer: ASSISTANT_MESSAGES.chat_rate_limited }, 429);
  }
  const refused = await showcaseModelGate(store, { guildId: guild, session: access.session, kind: "chat" });
  if (refused) {
    const info = SHOWCASE_REFUSALS[refused] || SHOWCASE_REFUSALS.quota;
    return json({ scope: role, error: `showcase_${refused}`, answer: info.message }, info.status);
  }

  const env = deps.env || process.env;
  if (!roleAssistantEnabled(env, deps)) {
    if (role === "member") {
      const { payload } = await faceRead({
        cookieValue: cookie,
        guild,
        area: "home",
        tab: null,
        period: normalizePeriod(body.period),
        roleHint: access.session?.dev ? "member" : "",
        store,
      });
      if (!payload?.ok || payload.role !== "member") {
        return json({ scope: role, error: "read_failed", answer: "지금은 내 숫자를 읽지 못했어요. 화면을 새로 고쳐요." }, 503);
      }
      return json({ scope: role, backend: "member_numbers", answer: memberAnswer(question.slice(0, maxChars), payload.data) });
    }
    return json({ scope: role, backend: "role_assistant", answer: ROLE_PACK.model_off_sentence, check: "model_off" });
  }

  const stepFn = makeAssistantStep({
    env,
    fetchImpl: deps.fetchImpl || globalThis.fetch,
    script: deps.script,
    step: deps.step,
    signal: request.signal,
  });
  const read = deps.read || makeAssistantRead({ cookieValue: cookie, guild, access, store, role });
  const userKey = assistantUserKey(access.session, role);
  const history = Array.isArray(body.history) ? body.history : [];

  return sseResponse(async (emit) => {
    if (question.length > maxChars) {
      emit("error", { code: "question_too_long", message: ASSISTANT_MESSAGES.question_too_long });
      return;
    }
    const result = await runAssistantTurn({
      role,
      guild,
      userKey,
      history,
      question,
      read,
      step: stepFn,
      emit,
      signal: request.signal,
      todayNow: deps.todayNow,
    });
    emit("answer", { text: result.text, check: result.check ?? null });
  });
}
