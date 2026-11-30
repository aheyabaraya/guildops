// Chat model backends. Each backend streams text deltas and ends with usage.
//   anthropic_api — Anthropic Messages API stream (deploy; key from env only)
//   claude_cli    — local `claude -p` stream-json (min's Mac, logged-in CLI)
//   fake          — deterministic scripted reply (tests, offline)
//   off           — no model call; the chat still runs graph/answers/confirm
import { spawn } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

// 2026-11-27 min: Haiku reads for now. Override with GUILDOPS_CHAT_MODEL.
export const CHAT_MODEL = process.env.GUILDOPS_CHAT_MODEL || "claude-haiku-5-5";

// Server-side refusal fallback exists for these lines; Haiku 5.5 has none.
export function refusalFallback(model) {
  return /^claude-(opus|sonnet|fable)-/.test(model) ? { betas: ["server-side-fallback-2026-07-01"], fallbacks: "default" } : {};
}

export function apiRequest({ model, system, messages }) {
  return {
    model,
    max_tokens: CHAT_MAX_TOKENS,
    system,
    messages,
    output_config: { effort: "low" },
    ...refusalFallback(model),
  };
}
export const CHAT_MAX_TOKENS = 16000;

export class ModelUnavailable extends Error {
  constructor(code) {
    super(code);
    this.name = "ModelUnavailable";
    this.code = code;
  }
}

export function chatBackend() {
  const forced = process.env.GUILDOPS_CHAT_BACKEND;
  if (["anthropic_api", "claude_cli", "fake", "off"].includes(forced)) return forced;
  if (process.env.VERCEL) return "anthropic_api";
  return "claude_cli";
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
export function fakeModel({ reply, chunkMs = 0, failTimes = 0 } = {}) {
  let failures = 0;
  return {
    backend: "fake",
    model: "fake-chat",
    async *stream({ messages, signal }) {
      if (failures < failTimes) {
        failures += 1;
        throw new ModelUnavailable("model_failed");
      }
      const last = messages[messages.length - 1]?.content || "";
      const text =
        typeof reply === "function"
          ? reply(messages)
          : reply || `확인했습니다. (${last.length}자 질문) 미정 탭은 아래 카드에서 묶음을 골라 주세요.`;
      const parts = text.match(/.{1,12}/gsu) || [text];
      for (const part of parts) {
        if (signal?.aborted) throw abortError(signal);
        if (chunkMs) await sleep(chunkMs, signal);
        yield { type: "text", text: part };
      }
      return { usage: { input_tokens: 0, output_tokens: 0 }, latencyMs: 0 };
    },
  };
}

// ---- anthropic api --------------------------------------------------------
export function anthropicModel({ client: givenClient, model = CHAT_MODEL } = {}) {
  return {
    backend: "anthropic_api",
    model,
    async *stream({ system, messages, signal }) {
      let client = givenClient;
      if (!client) {
        const Anthropic = (await import("@anthropic-ai/sdk")).default;
        client = new Anthropic();
      }
      const started = Date.now();
      const stream = client.beta.messages.stream(apiRequest({ model, system, messages }), { signal });
      for await (const event of stream) {
        if (event.type === "content_block_delta" && event.delta?.type === "text_delta") {
          yield { type: "text", text: event.delta.text };
        }
      }
      const final = await stream.finalMessage();
      if (final.stop_reason === "refusal") yield { type: "refusal" };
      return { usage: final.usage || {}, latencyMs: Date.now() - started, model: final.model || model };
    },
  };
}

// ---- claude cli -----------------------------------------------------------
export function renderTranscript(messages) {
  return messages
    .map((m) => `${m.role === "user" ? "총무" : "도우미"}: ${m.content}`)
    .join("\n\n")
    .concat("\n\n도우미:");
}

export function claudeCliArgv({ system, model = CHAT_MODEL }) {
  return [
    "-p",
    "--model",
    model,
    "--output-format",
    "stream-json",
    "--verbose",
    "--include-partial-messages",
    "--no-session-persistence",
    "--strict-mcp-config",
    "--tools",
    "",
    "--system-prompt",
    system,
  ];
}

export function parseCliLine(line) {
  let obj;
  try {
    obj = JSON.parse(line);
  } catch {
    return null;
  }
  if (obj.type === "stream_event") {
    const ev = obj.event || {};
    if (ev.type === "content_block_delta" && ev.delta?.type === "text_delta") return { type: "text", text: ev.delta.text };
    return null;
  }
  if (obj.type === "result") return { type: "result", raw: obj };
  return null;
}

export function claudeCliModel({ model = CHAT_MODEL, spawnImpl = spawn } = {}) {
  return {
    backend: "claude_cli",
    model,
    async *stream({ system, messages, signal }) {
      const cwd = await mkdtemp(join(tmpdir(), "guildops-chat-"));
      const started = Date.now();
      const child = spawnImpl("claude", claudeCliArgv({ system, model }), { cwd, stdio: ["pipe", "pipe", "pipe"] });
      const onAbort = () => child.kill("SIGTERM");
      signal?.addEventListener("abort", onAbort, { once: true });
      let stderr = "";
      child.stderr.on("data", (chunk) => {
        stderr += chunk;
      });
      const exited = new Promise((resolve) => child.on("close", (code) => resolve(code)));
      const spawnFailed = new Promise((_, reject) => child.on("error", reject));
      child.stdin.end(renderTranscript(messages));
      let result = null;
      let buffer = "";
      try {
        for await (const chunk of child.stdout) {
          buffer += chunk;
          let nl;
          while ((nl = buffer.indexOf("\n")) >= 0) {
            const parsed = parseCliLine(buffer.slice(0, nl));
            buffer = buffer.slice(nl + 1);
            if (!parsed) continue;
            if (parsed.type === "text") yield parsed;
            else result = parsed.raw;
          }
        }
        const code = await Promise.race([exited, spawnFailed]);
        if (signal?.aborted) throw abortError(signal);
        if (code !== 0 || !result || result.is_error) {
          if (/not logged in|login/i.test(stderr + (result?.result || ""))) throw new ModelUnavailable("model_login_required");
          throw new ModelUnavailable("model_failed");
        }
        return {
          usage: result.usage || {},
          latencyMs: result.duration_ms ?? Date.now() - started,
          costUsd: result.total_cost_usd ?? null,
          model,
        };
      } finally {
        signal?.removeEventListener("abort", onAbort);
        if (child.exitCode === null) child.kill("SIGTERM");
        await rm(cwd, { recursive: true, force: true });
      }
    },
  };
}

export function createModel(backend = chatBackend()) {
  if (backend === "anthropic_api") return anthropicModel();
  if (backend === "claude_cli") return claudeCliModel();
  if (backend === "fake") return fakeModel({ chunkMs: 25 });
  return null;
}
