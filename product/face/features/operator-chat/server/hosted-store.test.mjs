// The deployed chat (2026-12-01: every POST on Vercel was a 500, `ENOENT mkdir /var/task/product/var`). On a simulated
// Vercel environment the shipped routes keep conversations in the job server (fake-job-server.mjs follows the contract
// that ax-agent/jobserver/test_chat_store.py checks), never touch the local disk, never send unmasked sheet text, and
// never hand one user's or one guild's conversation to another. Synthetic workbook only.
process.env.GUILDOPS_FACE_BACKEND = "fixture";
process.env.GUILDOPS_FAKE_GRAPH_DELAY_MS = "0";

import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { createRequire, syncBuiltinESMExports } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";

import { createJobServerStore, maskedForStore } from "../engine/remote-store.js";
import { hashSecrets, wordHash, wordSecrets } from "../engine/secrets.js";
import { createFileStore } from "../engine/store.js";
import {
  chatStoreKind,
  createConversation,
  deleteConversation,
  listConversations,
  postTurn,
  readConversation,
  resetTurnLimitsForTests,
  setChatStoreForTests,
} from "./routes.js";
import { fakeJobServer } from "./test-support/fake-job-server.mjs";

const require = createRequire(path.join(process.cwd(), "package.json"));
const ExcelJS = require("exceljs");
const BASE = "http://127.0.0.1:3456";
const G = "g-zeus";
const TAB_WORD = "Zorblaxi"; // a synthetic tab-name word (not vocab)
const CELL_WORD = "Qwertyz"; // a synthetic member-name-like cell word

async function workbook() {
  const wb = new ExcelJS.Workbook();
  const a = wb.addWorksheet(`${TAB_WORD} 분배`);
  a.addRow(["날짜", "보스", "아이템", "낙찰", "분배금"]);
  a.addRow(["2026-11-01", "월드보스", "스킬북", CELL_WORD, 5000]);
  return Buffer.from(await wb.xlsx.writeBuffer());
}

function url(p, role) {
  return `${BASE}/g/${G}/operator-chat/api${p}?role=${role}`;
}
function get(p, role = "operator") {
  return new Request(url(p, role));
}
function send(p, body, { role = "operator", method = "POST", headers = {} } = {}) {
  return new Request(url(p, role), { method, body, headers: { origin: BASE, ...headers } });
}
function createReq(role = "operator") {
  return send("", JSON.stringify({ kind: "sheet" }), { role, headers: { "content-type": "application/json" } });
}

async function readSse(response) {
  const events = [];
  const decoder = new TextDecoder();
  let buffer = "";
  for await (const chunk of response.body) {
    buffer += decoder.decode(chunk, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      events.push({ type: /^event: (.+)$/m.exec(block)?.[1], data: JSON.parse(/^data: (.+)$/m.exec(block)?.[1] || "null") });
    }
  }
  return events;
}

// Every disk write the face could make (fs/promises and the sync forms), recorded instead of done while `armed`.
const fsp = require("node:fs/promises");
const fss = require("node:fs");
const writes = [];
let armed = false;
const originals = {};
function spy(mod, name, label) {
  originals[label] = mod[name];
  mod[name] = function (...args) {
    if (armed) writes.push(`${label} ${String(args[0])}`);
    return originals[label].apply(this, args);
  };
}
for (const name of ["mkdir", "writeFile", "rename", "appendFile", "rm", "open"]) spy(fsp, name, `fsp.${name}`);
for (const name of ["mkdirSync", "writeFileSync", "renameSync", "appendFileSync", "createWriteStream"]) spy(fss, name, `fs.${name}`);
syncBuiltinESMExports();

const ENV_KEYS = ["VERCEL", "GUILDOPS_JOB_URL", "GUILDOPS_JOB_TOKEN", "GUILDOPS_CHAT_DIR", "GUILDOPS_CHAT_BACKEND"];
let saved;
let dir;
test.beforeEach(async () => {
  saved = { fetch: globalThis.fetch, env: Object.fromEntries(ENV_KEYS.map((k) => [k, process.env[k]])) };
  dir = await mkdtemp(path.join(tmpdir(), "opchat-hosted-"));
  process.env.GUILDOPS_CHAT_DIR = path.join(dir, "never");
  delete process.env.GUILDOPS_CHAT_BACKEND;
  resetTurnLimitsForTests();
  setChatStoreForTests(null);
  writes.length = 0;
});
test.afterEach(async () => {
  armed = false;
  globalThis.fetch = saved.fetch;
  for (const [k, v] of Object.entries(saved.env)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  setChatStoreForTests(null);
  await rm(dir, { recursive: true, force: true });
});

function vercelWithJobServer(options) {
  const server = fakeJobServer(options);
  process.env.VERCEL = "1";
  process.env.GUILDOPS_JOB_URL = server.base;
  process.env.GUILDOPS_JOB_TOKEN = server.token;
  globalThis.fetch = server.fetch;
  return server;
}

test("store choice: job server when configured, nothing on Vercel without one, the file store only on a local disk", () => {
  assert.equal(chatStoreKind({ VERCEL: "1", GUILDOPS_JOB_URL: "http://j", GUILDOPS_JOB_TOKEN: "t" }), "job_server");
  assert.equal(chatStoreKind({ GUILDOPS_JOB_URL: "http://j", GUILDOPS_JOB_TOKEN: "t" }), "job_server");
  assert.equal(chatStoreKind({ VERCEL: "1" }), "off");
  assert.equal(chatStoreKind({ VERCEL: "1", GUILDOPS_JOB_URL: "http://j" }), "off");
  assert.equal(chatStoreKind({}), "file");
});

test("the disk spy sees the local file store write (control for the tests below)", async () => {
  armed = true;
  const res = await createConversation(createReq(), { guild: G });
  armed = false;
  assert.equal(res.status, 201);
  assert.ok(writes.some((w) => w.includes(path.join(dir, "never"))), writes.join("\n"));
});

test("on Vercel with a job server: create, attach, send and read go through the job server and never touch the disk", async () => {
  const server = vercelWithJobServer();
  armed = true;
  const created = await createConversation(createReq(), { guild: G });
  assert.equal(created.status, 201);
  const id = (await created.json()).conversation.id;
  assert.equal(server.docs.size, 1);

  const attach = new FormData();
  attach.set("text", "이 시트 봐 주세요");
  attach.set("file", new File([await workbook()], `${TAB_WORD}.xlsx`));
  const graph = await readSse(await postTurn(send(`/${id}/turn`, attach), { guild: G, id }));
  assert.ok(graph.some((e) => e.type === "state" && e.data.run_status === "done"), JSON.stringify(graph.filter((e) => e.type === "error")));

  const ask = new FormData();
  ask.set("text", `${CELL_WORD}이 받은 몫은 어디에 있어요?`);
  const turn = await readSse(await postTurn(send(`/${id}/turn`, ask), { guild: G, id }));
  assert.ok(turn.some((e) => e.type === "delta" && e.data.text === "작업 서버 답이에요."));

  const read = await readConversation(get(`/${id}`), { guild: G, id });
  assert.equal(read.status, 200);
  const listed = await listConversations(get(""), { guild: G });
  assert.deepEqual((await listed.json()).conversations.map((c) => c.id), [id]);
  armed = false;

  assert.deepEqual(writes, [], "no local disk write on Vercel");
  assert.equal(existsSync(path.join(dir, "never")), false);

  // nothing unmasked left the face: stored documents, word blobs and the model turn
  const stored = JSON.stringify([...server.docs.values()]);
  const sent = JSON.stringify(server.calls);
  for (const word of [TAB_WORD, CELL_WORD]) {
    assert.ok(!stored.includes(word), `stored doc holds ${word}`);
    assert.ok(!sent.includes(word), `a job-server call carried ${word}`);
  }
  const doc = [...server.docs.values()][0];
  assert.equal(doc.owner, "u-zeus-op"); // the fixture session user of the operator role hint
  assert.ok(doc.structure.tabs.every((t) => t.name === t.label && t.raw_headers.length === 0));
  const blob = [...server.words.values()][0];
  assert.ok(blob.hashes.includes(wordHash(CELL_WORD)) && blob.hashes.includes(wordHash(TAB_WORD)));
  // the later turn was masked with the stored hashes (the words were not on this "machine" any more)
  const userTexts = doc.messages.filter((m) => m.role === "user").map((m) => m.text);
  assert.ok(userTexts.at(-1).startsWith("[가림]"), userTexts.at(-1));
  assert.equal(server.turns.length, 1);
  assert.ok(server.turns[0].secret_hashes.includes(wordHash(CELL_WORD)));
});

test("on Vercel without a job server nothing is written and the chat says why (no raw 500)", async () => {
  process.env.VERCEL = "1";
  delete process.env.GUILDOPS_JOB_URL;
  delete process.env.GUILDOPS_JOB_TOKEN;
  armed = true;
  const created = await createConversation(createReq(), { guild: G });
  const listed = await listConversations(get(""), { guild: G });
  armed = false;
  assert.equal(created.status, 503);
  const body = await created.json();
  assert.equal(body.error, "chat_store_off");
  assert.match(body.message, /작업 서버/);
  assert.equal(listed.status, 200);
  assert.deepEqual((await listed.json()).conversations, []);
  assert.deepEqual(writes, []);
  assert.equal(existsSync(path.join(dir, "never")), false);
});

test("a job server that does not answer is a Korean message with 503, never a raw 500", async () => {
  vercelWithJobServer({ down: true });
  const created = await createConversation(createReq(), { guild: G });
  assert.equal(created.status, 503);
  const body = await created.json();
  assert.equal(body.error, "chat_store_unreachable");
  assert.match(body.message, /잠시 뒤 다시/);
  const listed = await listConversations(get(""), { guild: G });
  assert.equal(listed.status, 503);
});

test("another user of the same guild cannot list, read, send to or delete the conversation", async () => {
  vercelWithJobServer();
  const id = (await (await createConversation(createReq("operator"), { guild: G })).json()).conversation.id;
  const other = "approver";
  assert.equal((await readConversation(get(`/${id}`, other), { guild: G, id })).status, 404);
  assert.deepEqual((await (await listConversations(get("", other), { guild: G })).json()).conversations, []);
  const form = new FormData();
  form.set("text", "보여 줘");
  assert.equal((await postTurn(send(`/${id}/turn`, form, { role: other }), { guild: G, id })).status, 404);
  assert.equal((await deleteConversation(send(`/${id}`, null, { role: other, method: "DELETE" }), { guild: G, id })).status, 404);
  assert.equal((await readConversation(get(`/${id}`, "operator"), { guild: G, id })).status, 200);
});

test("another guild cannot read it through the job-server store", async () => {
  const server = fakeJobServer();
  const store = createJobServerStore({ env: { GUILDOPS_JOB_URL: server.base, GUILDOPS_JOB_TOKEN: server.token }, fetchImpl: server.fetch });
  const conv = await store.create(G, { owner: "user-a" });
  assert.equal((await store.get(G, conv.id, "user-a")).id, conv.id);
  assert.equal(await store.get("g-other", conv.id, "user-a"), null);
  assert.equal(await store.get(G, conv.id, "user-b"), null);
  assert.deepEqual(await store.list("g-other", "user-a"), []);
  assert.equal(await store.remove("g-other", conv.id, "user-a"), false);
  await assert.rejects(store.get(G, conv.id, ""), { code: "chat_owner_missing" });
});

test("the local file store also keeps each user's conversations apart", async () => {
  const store = createFileStore(path.join(dir, "local"));
  const conv = await store.create(G, { owner: "user-a" });
  assert.equal((await store.get(G, conv.id, "user-a")).id, conv.id);
  assert.equal(await store.get(G, conv.id, "user-b"), null);
  assert.deepEqual(await store.list(G, "user-b"), []);
  assert.equal(await store.remove(G, conv.id, "user-b"), false);
  assert.equal((await store.list(G, "user-a")).length, 1);
});

test("maskedForStore keeps no raw tab name, header text, file name or local path", () => {
  const conv = {
    id: "00000000-0000-4000-8000-000000000000", guild: G, owner: "u", title: `${TAB_WORD} 정산`,
    attachments: [{ name: `${TAB_WORD}.xlsx`, size: 1, sha256: "a".repeat(64), ref: "/var/task/product/var/x.xlsx", at: "t" }],
    structure: { tabs: [{ id: "T01", name: `${TAB_WORD} 분배`, label: "[가림] 분배", headers: ["보스"], raw_headers: [CELL_WORD] }] },
    messages: [{ role: "user", text: "[가림]", attachment: { name: `${TAB_WORD}.xlsx`, size: 1 } }],
  };
  const doc = maskedForStore(conv);
  const text = JSON.stringify(doc);
  assert.ok(!text.includes(TAB_WORD) && !text.includes(CELL_WORD) && !text.includes("/var/task"), text);
  assert.equal(doc.structure.tabs[0].name, "[가림] 분배");
  assert.equal(doc.attachments[0].name, "[가림].xlsx");
  assert.equal(conv.structure.tabs[0].name, `${TAB_WORD} 분배`, "the in-memory conversation keeps the operator's view");
});

test("hash secrets mask like the words do, Korean particles included", () => {
  const words = wordSecrets(["홍길동", CELL_WORD]);
  const hashes = hashSecrets({ hashes: words.hashes(), lengths: words.lengths() });
  for (const text of ["홍길동이 받은 몫", `${CELL_WORD}, 홍길동!`, "길동 홍 아무개"]) {
    assert.equal(hashes.mask(text).text, words.mask(text).text, text);
  }
  assert.equal(hashes.leaks(`ok ${CELL_WORD}`), 1);
  assert.ok(hashes.hasToken("홍길동") && !hashes.hasToken("길동"));
});
