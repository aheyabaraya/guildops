// Route handlers for the operator chat. The files under
// app/g/[guild]/operator-chat/api/ only re-export these, so the same code is
// what tests call. Access: operator or approver of that guild (requireGuildRole
// via resolveWriteAccess); writes also need a same-origin request. A message turn is forwarded to the ax-agent job server
// (engine/model.js, plan 22): no model is called from here. A chat attachment goes through the web upload path
// (ingest_enqueue_upload + POST /jobs/wake) when a job server and a store that can queue are configured. Only the
// operator attaches a sheet (D100, 2026-12-02); the approver may still talk and read, and a file from them is 403.
// Conversations (D92, 2026-12-01): kept by the job server when one is configured (engine/remote-store.js, masked documents
// per guild and session user); the local file store only on a machine with a disk and no job server; on Vercel without a
// job server nothing is written and the chat says so. Every read and write names the session user (chatOwner): another
// user's conversation reads as not found.
import { resolveWriteAccess } from "../../../lib/data/access.js";
import { getStore } from "../../../lib/data/store.js";
import { cookieValue, requireSameOrigin } from "../../../lib/http.js";
import { makeRoleAssistant } from "../../assistant/bind.js";
import { MAX_ATTACHMENT_BYTES, MESSAGES, TurnRejected, handleTurn, precheckTurn, publicView } from "../engine/conversation.js";
import { checksCsv, classificationCsv } from "../engine/csv.js";
import { createModel } from "../engine/model.js";
import { ChatStoreError, createJobServerStore, createOffStore } from "../engine/remote-store.js";
import { createFileStore } from "../engine/store.js";
import { SHOWCASE_REFUSALS, showcaseModelGate } from "../../../lib/showcase.js";

export const CHAT_ROLES = ["operator", "approver"];
// D100 (min 2026-12-02 "승인자라는 건 제외합니다"): putting a sheet in is the operator's alone.
export const ATTACH_ROLES = ["operator"];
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

// job_server: GUILDOPS_JOB_URL + GUILDOPS_JOB_TOKEN; off: on Vercel (read-only disk) without them; file: local dev only.
export function chatStoreKind(env = process.env) {
  if (env.GUILDOPS_JOB_URL && env.GUILDOPS_JOB_TOKEN) return "job_server";
  if (env.VERCEL) return "off";
  return "file";
}

export function createChatStore(env = process.env, { fetchImpl } = {}) {
  const kind = chatStoreKind(env);
  if (kind === "job_server") return createJobServerStore({ env, fetchImpl: fetchImpl || globalThis.fetch });
  if (kind === "off") return createOffStore();
  return createFileStore();
}

let chatStore = null;
export function getChatStore() {
  if (!chatStore) chatStore = createChatStore();
  return chatStore;
}
// A store object, or null to pick again from the environment on the next call.
export function setChatStoreForTests(store) {
  chatStore = store;
}

// Whose conversations: the session user; with the dev role hint and no session (local only), the role.
export function chatOwner(access) {
  return access?.session?.userId ? String(access.session.userId) : `role:${access?.role || "operator"}`;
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

// A store that cannot answer is a clear Korean message with its status, never a raw 500.
function storeFailure(err) {
  if (err instanceof ChatStoreError) return fail(err.code, err.status || 503);
  return fail("chat_store_unreachable", 503);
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
  return { access, actor: access.session?.userId || access.role, owner: chatOwner(access) };
}

export async function listConversations(request, { guild }) {
  const gate = await chatAccess(request, guild);
  if (gate.error) return gate.error;
  try {
    return json({ conversations: await getChatStore().list(guild, gate.owner) });
  } catch (err) {
    return storeFailure(err);
  }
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
  try {
    const conv = await getChatStore().create(guild, { kind, owner: gate.owner });
    return json({ conversation: publicView(conv) }, 201);
  } catch (err) {
    return storeFailure(err);
  }
}

export async function readConversation(request, { guild, id }) {
  const gate = await chatAccess(request, guild);
  if (gate.error) return gate.error;
  let conv = null;
  try {
    conv = await getChatStore().get(guild, id, gate.owner);
  } catch (err) {
    if (err instanceof ChatStoreError) return storeFailure(err);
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
    removed = await getChatStore().remove(guild, id, gate.owner);
  } catch (err) {
    if (err instanceof ChatStoreError) return storeFailure(err);
    removed = false;
  }
  return removed ? json({ ok: true }) : fail("conversation_not_found", 404);
}

export async function downloadCsv(request, { guild, id }) {
  const gate = await chatAccess(request, guild);
  if (gate.error) return gate.error;
  let conv = null;
  try {
    conv = await getChatStore().get(guild, id, gate.owner);
  } catch (err) {
    if (err instanceof ChatStoreError) return storeFailure(err);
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
  if (input.file && !ATTACH_ROLES.includes(gate.access.role)) return fail("attachment_role_refused", 403);
  const pre = precheckTurn(input);
  if (pre) return fail(pre.code, pre.status);
  if ((input.action === "message" || input.action === "retry") && !admitTurn(guild, deps.turnLimit)) return fail("chat_rate_limited", 429);
  // D107: the public showcase guild has a daily count of operator-AI turns and of attached sheets (no-op elsewhere).
  if (input.action === "message" || input.action === "retry" || input.file) {
    const showcaseStore = gate.access.store;
    let refused = null;
    if (input.file) refused = await showcaseModelGate(showcaseStore, { guildId: guild, session: gate.access.session, kind: "sheet", size: input.file.size });
    if (!refused && input.action !== "file") refused = await showcaseModelGate(showcaseStore, { guildId: guild, session: gate.access.session, kind: "chat" });
    if (refused) return fail(`showcase_${refused}`, SHOWCASE_REFUSALS[refused].status);
  }
  const store = deps.store || getChatStore();
  let exists = null;
  try {
    exists = await store.get(guild, id, gate.owner);
  } catch (err) {
    if (err instanceof ChatStoreError) return storeFailure(err);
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
        const roleAssistant =
          deps.roleAssistant !== undefined
            ? deps.roleAssistant
            : makeRoleAssistant({
                role: gate.access.role,
                env: deps.env || process.env,
                fetchImpl: deps.fetchImpl,
                script: deps.script,
                step: deps.step,
                read: deps.read,
                cookieValue: cookieValue(request),
                guild,
                access: gate.access,
                store: gate.access.store || getStore(),
                signal: abort.signal,
              });
        await handleTurn({
          store,
          guild,
          convId: id,
          owner: gate.owner,
          input,
          actor: gate.actor,
          actorId: gate.access.session?.userId || null,
          model: deps.model !== undefined ? deps.model : createModel(),
          uploadStore: deps.uploadStore !== undefined ? deps.uploadStore : getStore(),
          graphRunner: deps.graphRunner,
          roleAssistant,
          emit,
          signal: abort.signal,
        });
      } catch (err) {
        const code = err instanceof TurnRejected || err instanceof ChatStoreError ? err.code : "turn_failed";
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
