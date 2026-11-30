// Route handlers for the operator chat. The files under
// app/g/[guild]/operator-chat/api/ only re-export these, so the same code is
// what tests call. Access: operator or approver of that guild (requireGuildRole
// via resolveWriteAccess); writes also need a same-origin request. A message turn is forwarded to the ax-agent job server
// (engine/model.js, plan 22): no model is called from here. A chat attachment goes through the web upload path
// (ingest_enqueue_upload + POST /jobs/wake) when a job server and a store that can queue are configured.
import { resolveWriteAccess } from "../../../lib/data/access.js";
import { getStore } from "../../../lib/data/store.js";
import { cookieValue, requireSameOrigin } from "../../../lib/http.js";
import { MAX_ATTACHMENT_BYTES, MESSAGES, TurnRejected, handleTurn, precheckTurn, publicView } from "../engine/conversation.js";
import { checksCsv, classificationCsv } from "../engine/csv.js";
import { createModel } from "../engine/model.js";
import { createFileStore } from "../engine/store.js";

export const CHAT_ROLES = ["operator", "approver"];
// One attachment plus form fields.
export const MAX_REQUEST_BYTES = MAX_ATTACHMENT_BYTES + 512 * 1024;
// Per guild, per face instance: a first cheap gate. The job server keeps the authoritative turn rate and daily token
// budget (one container), and its refusals come back as chat_rate_limited / chat_budget_spent.
export const FACE_TURNS_PER_MINUTE = Number(process.env.GUILDOPS_CHAT_FACE_TURNS_PER_MINUTE) || 12;
const turnWindows = new Map();

export function admitTurn(guild, limit = FACE_TURNS_PER_MINUTE, nowMs = Date.now()) {
  const window = (turnWindows.get(guild) || []).filter((t) => nowMs - t < 60_000);
  if (window.length >= limit) {
    turnWindows.set(guild, window);
    return false;
  }
  window.push(nowMs);
  turnWindows.set(guild, window);
  return true;
}

export function resetTurnLimitsForTests() {
  turnWindows.clear();
}

let chatStore = null;
export function getChatStore() {
  if (!chatStore) chatStore = createFileStore();
  return chatStore;
}
export function setChatStoreForTests(store) {
  chatStore = store;
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

function fail(code, status) {
  return json({ error: code, message: MESSAGES[code] || code }, status);
}

export async function chatAccess(request, guild, { write = false } = {}) {
  if (write && !requireSameOrigin(request)) return { error: fail("csrf_rejected", 403) };
  const url = new URL(request.url);
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint: url.searchParams.get("role") || "",
    cookieValue: cookieValue(request),
    roles: CHAT_ROLES,
  });
  if (!access.ok) return { error: access.status === 401 ? fail("unauthorized", 401) : fail("forbidden", 403) };
  return { access, actor: access.session?.userId || access.role };
}

export async function listConversations(request, { guild }) {
  const gate = await chatAccess(request, guild);
  if (gate.error) return gate.error;
  return json({ conversations: await getChatStore().list(guild) });
}

export async function createConversation(request, { guild }) {
  const gate = await chatAccess(request, guild, { write: true });
  if (gate.error) return gate.error;
  let body = {};
  try {
    body = await request.json();
  } catch {
    body = {};
  }
  const kind = body.kind === "new_game" ? "new_game" : "sheet";
  const conv = await getChatStore().create(guild, { kind });
  return json({ conversation: publicView(conv) }, 201);
}

export async function readConversation(request, { guild, id }) {
  const gate = await chatAccess(request, guild);
  if (gate.error) return gate.error;
  let conv = null;
  try {
    conv = await getChatStore().get(guild, id);
  } catch {
    conv = null;
  }
  if (!conv) return fail("conversation_not_found", 404);
  return json({ conversation: publicView(conv) });
}

export async function deleteConversation(request, { guild, id }) {
  const gate = await chatAccess(request, guild, { write: true });
  if (gate.error) return gate.error;
  let removed = false;
  try {
    removed = await getChatStore().remove(guild, id);
  } catch {
    removed = false;
  }
  return removed ? json({ ok: true }) : fail("conversation_not_found", 404);
}

export async function downloadCsv(request, { guild, id }) {
  const gate = await chatAccess(request, guild);
  if (gate.error) return gate.error;
  let conv = null;
  try {
    conv = await getChatStore().get(guild, id);
  } catch {
    conv = null;
  }
  if (!conv) return fail("conversation_not_found", 404);
  const kind = new URL(request.url).searchParams.get("kind") === "checks" ? "checks" : "classification";
  const body = kind === "checks" ? checksCsv(conv) : classificationCsv(conv);
  return new Response(body, {
    headers: {
      "content-type": "text/csv; charset=utf-8",
      "content-disposition": `attachment; filename="guildops-${kind}-${conv.id.slice(0, 8)}.csv"`,
      "cache-control": "no-store",
    },
  });
}

async function readTurnInput(request) {
  const form = await request.formData();
  const get = (key) => {
    const value = form.get(key);
    return value == null || typeof value !== "string" ? "" : value;
  };
  const input = { action: get("action") || "message", text: get("text"), tabId: get("tab_id"), choice: get("choice") };
  const file = form.get("file");
  if (file && typeof file === "object" && typeof file.arrayBuffer === "function" && Number(file.size) > 0) {
    input.file = { name: String(file.name || ""), size: Number(file.size), buffer: Buffer.from(await file.arrayBuffer()) };
  }
  return input;
}

// SSE: event lines `event: <type>` + `data: <json>`; the stream always ends with `end`.
export async function postTurn(request, { guild, id }, deps = {}) {
  const gate = await chatAccess(request, guild, { write: true });
  if (gate.error) return gate.error;
  const length = Number(request.headers.get("content-length") || 0);
  if (length > MAX_REQUEST_BYTES) return fail("attachment_too_large", 413);
  let input;
  try {
    input = await readTurnInput(request);
  } catch {
    return fail("empty_turn", 400);
  }
  const pre = precheckTurn(input);
  if (pre) return fail(pre.code, pre.status);
  if ((input.action === "message" || input.action === "retry") && !admitTurn(guild, deps.turnLimit)) return fail("chat_rate_limited", 429);
  const store = deps.store || getChatStore();
  let exists = null;
  try {
    exists = await store.get(guild, id);
  } catch {
    exists = null;
  }
  if (!exists) return fail("conversation_not_found", 404);

  const abort = new AbortController();
  request.signal?.addEventListener("abort", () => abort.abort(), { once: true });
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
        await handleTurn({
          store,
          guild,
          convId: id,
          input,
          actor: gate.actor,
          actorId: gate.access.session?.userId || null,
          model: deps.model !== undefined ? deps.model : createModel(),
          uploadStore: deps.uploadStore !== undefined ? deps.uploadStore : getStore(),
          graphRunner: deps.graphRunner,
          emit,
          signal: abort.signal,
        });
      } catch (err) {
        const code = err instanceof TurnRejected ? err.code : "turn_failed";
        emit("error", { code, message: MESSAGES[code] || "처리하지 못했어요. 다시 시도해 주세요." });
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
    cancel() {
      abort.abort();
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
