// Chat model clients. The face never calls a model (plan 22, D92): the turn goes to the ax-agent job server, which builds
// the read-only context, calls the model (local `claude -p`, deploy Anthropic API, or "model off"), checks the whole reply
// and streams it back. Vercel holds no model key for the chat. Backends:
//   job_server — POST {GUILDOPS_JOB_URL}/chat/turn with the job token (x-job-token); SSE meta/delta/done/error
//   fake       — deterministic scripted reply (tests; local UI work with GUILDOPS_CHAT_BACKEND=fake)
//   none       — no job server configured: the chat says so (no face-side model fallback)
// Each backend streams text deltas and returns {suggestions, check, issues, usage}.

export class ModelUnavailable extends Error {
  constructor(code) {
    super(code);
    this.name = "ModelUnavailable";
    this.code = code;
  }
}

export function chatBackend(env = process.env) {
  if (env.GUILDOPS_CHAT_BACKEND === "fake") return "fake";
  if (env.GUILDOPS_JOB_URL && env.GUILDOPS_JOB_TOKEN) return "job_server";
  return "none";
}

function abortError(signal) {
  const err = new Error("aborted");
  err.name = "AbortError";
  err.cause = signal?.reason;
  return err;
}

function sleep(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(abortError(signal));
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(abortError(signal));
      },
      { once: true },
    );
  });
}

// ---- fake ---------------------------------------------------------------
export function fakeModel({ reply, chunkMs = 0, failTimes = 0, suggestions = [], check = null, issues = [] } = {}) {
  let failures = 0;
  const calls = [];
  return {
    backend: "fake",
    model: "fake-chat",
    calls,
    async *stream(request) {
      calls.push(structuredClone({ ...request, signal: undefined }));
      const { messages, signal } = request;
      if (failures < failTimes) {
        failures += 1;
        throw new ModelUnavailable("model_failed");
      }
      const last = messages[messages.length - 1]?.content || "";
      const text =
        typeof reply === "function"
          ? reply(request)
          : reply || `확인했습니다. (${last.length}자 질문) 미정 탭은 아래 카드에서 묶음을 골라 주세요.`;
      const parts = text.match(/.{1,12}/gsu) || [text];
      for (const part of parts) {
        if (signal?.aborted) throw abortError(signal);
        if (chunkMs) await sleep(chunkMs, signal);
        yield { type: "text", text: part };
      }
      return { suggestions, check, issues, usage: { input_tokens: 0, output_tokens: 0 } };
    },
  };
}

// ---- job server -----------------------------------------------------------
// HTTP refusals of POST /chat/turn (before any stream) -> chat codes.
const REFUSALS = {
  chat_rate_limited: "chat_rate_limited",
  chat_budget_spent: "chat_budget_spent",
  prompt_leak_refused: "prompt_leak_refused",
  prompt_needs_user_turn: "model_failed",
  unknown_job: "model_failed",
};

export function parseSseBlock(block) {
  const type = /^event: (.+)$/m.exec(block)?.[1];
  const raw = /^data: (.+)$/m.exec(block)?.[1];
  if (!type || raw == null) return null;
  try {
    return { type, data: JSON.parse(raw) };
  } catch {
    return null;
  }
}

export function jobServerModel({ env = process.env, fetchImpl = globalThis.fetch } = {}) {
  const base = String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  return {
    backend: "job_server",
    model: "job-server",
    async *stream({ guild, convId, jobId = null, sheetJobId = null, messages, context, secretHashes = [], signal }) {
      let res;
      try {
        res = await fetchImpl(`${base}/chat/turn`, {
          method: "POST",
          headers: { "content-type": "application/json", "x-job-token": token },
          body: JSON.stringify({ guild, conversation_id: convId, job_id: jobId || null, sheet_job_id: sheetJobId || null, messages, context, secret_hashes: secretHashes }),
          cache: "no-store",
          signal,
        });
      } catch (err) {
        if (signal?.aborted) throw abortError(signal);
        throw new ModelUnavailable("job_server_unreachable");
      }
      if (!res.ok || !res.body) {
        let detail = "";
        try {
          detail = (await res.json())?.detail || "";
        } catch {
          detail = "";
        }
        throw new ModelUnavailable(REFUSALS[detail] || (res.status === 401 || res.status === 503 ? "job_server_unreachable" : "model_failed"));
      }
      const decoder = new TextDecoder();
      let buffer = "";
      let done = null;
      for await (const chunk of res.body) {
        buffer += decoder.decode(chunk, { stream: true });
        let cut;
        while ((cut = buffer.indexOf("\n\n")) >= 0) {
          const event = parseSseBlock(buffer.slice(0, cut));
          buffer = buffer.slice(cut + 2);
          if (!event) continue;
          if (event.type === "delta" && typeof event.data?.text === "string") yield { type: "text", text: event.data.text };
          else if (event.type === "error") throw new ModelUnavailable(event.data?.code === "model_login_required" ? "model_login_required" : "model_failed");
          else if (event.type === "done") done = event.data || {};
        }
      }
      if (signal?.aborted) throw abortError(signal);
      if (!done) throw new ModelUnavailable("model_failed");
      return {
        suggestions: Array.isArray(done.suggestions) ? done.suggestions : [],
        check: done.check || null,
        issues: Array.isArray(done.issues) ? done.issues : [],
        usage: done.usage || {},
      };
    },
  };
}

export function createModel(backend = chatBackend()) {
  if (backend === "job_server") return jobServerModel();
  if (backend === "fake") return fakeModel({ chunkMs: 25 });
  return null;
}
