// The operator chat's conversations kept by the ax-agent job server (D92; 2026-12-01: every send on Vercel failed with
// `ENOENT mkdir /var/task/product/var` because the file store wrote to the function's read-only disk).
// Same interface as the file store (store.js). Calls go to GUILDOPS_JOB_URL with the job token, always naming the guild
// and the owner (the session user), so the job server never hands one guild's or one user's conversation to another.
// Nothing unmasked leaves the face: maskedForStore() replaces tab names by their masked labels, drops the operator's own
// header text, masks file names and drops local paths; workbook words go only as sha256 hashes (saveSecrets). The
// attached workbook is not kept here: the graph gets the buffer of that turn, and the web upload path (ingest_files) is
// where the job server reads it.
import { createHash, randomUUID } from "node:crypto";

import { hashSecrets } from "./secrets.js";
import { redactLabel } from "./redact.js";

const GUILD_RE = /^[A-Za-z0-9_-]{1,64}$/;
const ID_RE = /^[a-f0-9-]{36}$/;
const DEFAULT_TITLES = new Set(["새 시트 작업", "시트 없이 시작"]);

export class ChatStoreError extends Error {
  constructor(code, status = 503) {
    super(code);
    this.name = "ChatStoreError";
    this.code = code;
    this.status = status;
  }
}

function maskName(name) {
  const text = String(name || "");
  if (!text) return text;
  const ext = /\.xlsx$/i.test(text) ? text.slice(-5) : "";
  return `${redactLabel(ext ? text.slice(0, -5) : text)}${ext}`;
}

// The document the job server keeps. The conversation in memory (this turn) keeps the raw names for the operator's own
// screen; the stored one never has them.
export function maskedForStore(conv) {
  const doc = structuredClone(conv);
  if (doc.title && !DEFAULT_TITLES.has(doc.title)) doc.title = maskName(doc.title);
  doc.attachments = (doc.attachments || []).map((att) => ({ name: maskName(att.name), size: att.size, sha256: att.sha256, ref: null, at: att.at }));
  if (doc.structure?.tabs) {
    doc.structure = { ...doc.structure, tabs: doc.structure.tabs.map((tab) => ({ ...tab, name: tab.label, raw_headers: [] })) };
  }
  doc.messages = (doc.messages || []).map((m) => (m.attachment ? { ...m, attachment: { ...m.attachment, name: maskName(m.attachment.name) } } : m));
  return doc;
}

export function createJobServerStore({ env = process.env, fetchImpl = globalThis.fetch } = {}) {
  const base = String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
  const token = String(env.GUILDOPS_JOB_TOKEN || "");

  async function call(method, path, { query, body, okStatuses = [200, 201], notFound = false } = {}) {
    const url = new URL(`${base}${path}`);
    for (const [k, v] of Object.entries(query || {})) url.searchParams.set(k, v);
    let res;
    try {
      res = await fetchImpl(url.toString(), {
        method,
        headers: { "x-job-token": token, ...(body ? { "content-type": "application/json" } : {}) },
        body: body ? JSON.stringify(body) : undefined,
        cache: "no-store",
      });
    } catch {
      throw new ChatStoreError("chat_store_unreachable");
    }
    if (notFound && res.status === 404) return null;
    if (!okStatuses.includes(res.status)) {
      let detail = "";
      try {
        detail = String((await res.json())?.detail || "");
      } catch {
        detail = "";
      }
      if (res.status === 413) throw new ChatStoreError("chat_store_too_large", 413);
      if (detail.startsWith("unmasked_doc")) throw new ChatStoreError("chat_store_refused", 500);
      throw new ChatStoreError("chat_store_unreachable");
    }
    return res.json();
  }

  function scope(guild, owner) {
    if (!GUILD_RE.test(guild)) throw new ChatStoreError("conversation_id_invalid", 400);
    if (!owner) throw new ChatStoreError("chat_owner_missing", 401);
    return { guild, owner: String(owner) };
  }

  return {
    kind: "job_server",
    keepsUploads: false,
    async create(guild, { kind = "sheet", title, owner } = {}) {
      const q = scope(guild, owner);
      const now = new Date().toISOString();
      const conv = {
        id: randomUUID(),
        guild,
        owner: q.owner,
        kind,
        title: title || (kind === "new_game" ? "시트 없이 시작" : "새 시트 작업"),
        created_at: now,
        updated_at: now,
        attachments: [],
        structure: null,
        run: null,
        items: [],
        issues: [],
        review: [],
        confirmed: null,
        messages: [],
      };
      const doc = maskedForStore(conv);
      await call("POST", "/chat/conversations", { body: { ...q, conversation: doc } });
      return doc;
    },
    async get(guild, id, owner) {
      if (!ID_RE.test(String(id || ""))) return null;
      const q = scope(guild, owner);
      const out = await call("GET", `/chat/conversations/${id}`, { query: q, notFound: true });
      const conv = out?.conversation || null;
      return conv && conv.guild === guild && conv.owner === q.owner ? conv : null;
    },
    async save(conv) {
      conv.updated_at = new Date().toISOString();
      const q = scope(conv.guild, conv.owner);
      await call("PUT", `/chat/conversations/${conv.id}`, { body: { ...q, conversation: maskedForStore(conv) } });
      return conv;
    },
    async list(guild, owner) {
      if (!GUILD_RE.test(guild)) return [];
      const out = await call("GET", "/chat/conversations", { query: scope(guild, owner) });
      return Array.isArray(out?.conversations) ? out.conversations : [];
    },
    async remove(guild, id, owner) {
      if (!ID_RE.test(String(id || ""))) return false;
      const out = await call("DELETE", `/chat/conversations/${id}`, { query: scope(guild, owner), notFound: true });
      return Boolean(out?.ok);
    },
    // Workbook words as hashes only (the words never leave the face).
    async saveSecrets(conv, secrets) {
      const q = scope(conv.guild, conv.owner);
      await call("PUT", `/chat/conversations/${conv.id}/words`, { body: { ...q, hashes: secrets.hashes(), lengths: secrets.lengths() } });
    },
    async loadSecrets(conv) {
      const q = scope(conv.guild, conv.owner);
      const out = await call("GET", `/chat/conversations/${conv.id}/words`, { query: q, notFound: true });
      return hashSecrets(out || {});
    },
    // Not kept: no disk on Vercel. The sha256 still names the attachment.
    async saveUpload(convId, buffer) {
      return { sha256: createHash("sha256").update(buffer).digest("hex"), ref: null };
    },
    async readUpload() {
      throw new ChatStoreError("attachment_not_kept", 409);
    },
    async removeUpload() {},
  };
}

// No job server and no writable disk (Vercel without GUILDOPS_JOB_URL): every write is refused with a clear code; nothing
// is written anywhere.
export function createOffStore() {
  const off = () => {
    throw new ChatStoreError("chat_store_off");
  };
  return {
    kind: "off",
    keepsUploads: false,
    create: off,
    get: off,
    save: off,
    remove: off,
    saveSecrets: off,
    loadSecrets: off,
    saveUpload: off,
    readUpload: off,
    removeUpload: off,
    async list() {
      return [];
    },
  };
}
