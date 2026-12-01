// An in-memory stand-in for the job server's chat routes, used as `fetch` in tests. It follows the contract of
// ax-agent/jobserver/chat_store.py (tested there): token, guild + owner on every call, 404 for another guild's or user's
// conversation, a document that names another guild/owner or still holds raw names refused with 422.
const CONV_PATH = /^\/chat\/conversations\/([a-f0-9-]{36})(\/words)?$/;

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function unmasked(doc) {
  for (const tab of doc.structure?.tabs || []) {
    if ((tab.raw_headers || []).length) return "raw_headers";
    if (tab.name !== tab.label) return "raw_tab_name";
  }
  for (const att of doc.attachments || []) if (att.ref) return "attachment_ref";
  return null;
}

export function fakeJobServer({ base = "http://jobs.test", token = "synthetic-token", reply = "작업 서버 답이에요.", down = false } = {}) {
  const docs = new Map(); // `${guild}|${owner}|${id}` -> doc
  const words = new Map();
  const calls = [];
  const turns = [];
  const key = (guild, owner, id) => `${guild}|${owner}|${id}`;

  async function fetchImpl(input, init = {}) {
    const url = new URL(String(input));
    const method = (init.method || "GET").toUpperCase();
    const body = init.body ? JSON.parse(init.body) : null;
    calls.push({ method, path: url.pathname, query: Object.fromEntries(url.searchParams), body });
    if (down) throw new TypeError("fetch failed");
    if (!String(input).startsWith(base)) return json({ detail: "wrong_host" }, 404);
    if ((init.headers || {})["x-job-token"] !== token) return json({ detail: "bad_token" }, 401);
    const q = body || Object.fromEntries(url.searchParams);
    const guild = q.guild;
    const owner = q.owner;

    if (url.pathname === "/chat/turn" && method === "POST") {
      turns.push(body);
      const sse = `event: meta\ndata: {}\n\nevent: delta\ndata: ${JSON.stringify({ text: reply })}\n\nevent: done\ndata: {"suggestions":[],"check":null,"issues":[],"usage":{"input_tokens":18122,"output_tokens":80}}\n\n`;
      return new Response(sse, { status: 200, headers: { "content-type": "text/event-stream" } });
    }
    if (url.pathname === "/chat/conversations" && method === "GET") {
      const out = [...docs.entries()]
        .filter(([k]) => k.startsWith(`${guild}|${owner}|`))
        .map(([, d]) => ({ id: d.id, title: d.title, kind: d.kind, updated_at: d.updated_at, confirmed: Boolean(d.confirmed), unresolved: 0 }));
      return json({ conversations: out });
    }
    if (url.pathname === "/chat/conversations" && method === "POST") {
      const doc = body.conversation;
      if (doc.guild !== guild || doc.owner !== owner) return json({ detail: "doc_mismatch" }, 422);
      const reason = unmasked(doc);
      if (reason) return json({ detail: `unmasked_doc:${reason}` }, 422);
      if (docs.has(key(guild, owner, doc.id))) return json({ detail: "conversation_exists" }, 409);
      docs.set(key(guild, owner, doc.id), structuredClone(doc));
      return json({ conversation: doc }, 201);
    }
    const m = CONV_PATH.exec(url.pathname);
    if (!m) return json({ detail: "Not Found" }, 404);
    const [, id, isWords] = m;
    const k = key(guild, owner, id);
    if (!docs.has(k)) return json({ detail: "conversation_not_found" }, 404);
    if (isWords) {
      if (method === "PUT") {
        words.set(k, { hashes: body.hashes, lengths: body.lengths });
        return json({ count: body.hashes.length, lengths: body.lengths });
      }
      return json(words.get(k) || { hashes: [], lengths: [] });
    }
    if (method === "GET") return json({ conversation: structuredClone(docs.get(k)) });
    if (method === "DELETE") {
      docs.delete(k);
      words.delete(k);
      return json({ ok: true });
    }
    if (method === "PUT") {
      const doc = body.conversation;
      if (doc.guild !== guild || doc.owner !== owner || doc.id !== id) return json({ detail: "doc_mismatch" }, 422);
      const reason = unmasked(doc);
      if (reason) return json({ detail: `unmasked_doc:${reason}` }, 422);
      docs.set(k, structuredClone(doc));
      return json({ conversation: doc });
    }
    return json({ detail: "Method Not Allowed" }, 405);
  }

  return { fetch: fetchImpl, docs, words, calls, turns, base, token };
}
