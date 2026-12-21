// Operator chat routes (what app/g/[guild]/operator-chat/api/* export).
// Fixture backend + dev role hint; synthetic workbook only.
process.env.GUILDOPS_FACE_BACKEND = "fixture";
process.env.GUILDOPS_FAKE_GRAPH_DELAY_MS = "0";

import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";

import { fakeModel } from "../engine/model.js";
import { createFileStore } from "../engine/store.js";
import {
  createConversation,
  downloadCsv,
  listConversations,
  postTurn,
  readConversation,
  resetTurnLimitsForTests,
  setChatStoreForTests,
} from "./routes.js";

const require = createRequire(path.join(process.cwd(), "package.json"));
const ExcelJS = require("exceljs");
const BASE = "http://127.0.0.1:3456";
const G = "g-zeus";

async function workbook() {
  const wb = new ExcelJS.Workbook();
  const a = wb.addWorksheet("보탐 분배");
  a.addRow(["날짜", "보스", "아이템", "낙찰", "분배금"]);
  a.addRow(["2026-11-01", "월드보스", "스킬북", "Qwertyz", 5000]);
  const b = wb.addWorksheet("미상");
  b.addRow(["뭔가", "다른것"]);
  b.addRow(["x", "y"]);
  return Buffer.from(await wb.xlsx.writeBuffer());
}

function url(p, role = "operator") {
  return `${BASE}/g/${G}/operator-chat/api${p}${role ? `?role=${role}` : ""}`;
}

function post(p, body, { role = "operator", origin = BASE, signal, headers = {} } = {}) {
  return new Request(url(p, role), { method: "POST", body, headers: { origin, ...headers }, signal });
}

async function readSse(response, onEvent) {
  const events = [];
  const decoder = new TextDecoder();
  let buffer = "";
  for await (const chunk of response.body) {
    buffer += decoder.decode(chunk, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const type = /^event: (.+)$/m.exec(block)?.[1];
      const data = JSON.parse(/^data: (.+)$/m.exec(block)?.[1] || "null");
      events.push({ type, data });
      onEvent?.({ type, data });
    }
  }
  return events;
}

let dir;
test.before(async () => {
  dir = await mkdtemp(path.join(tmpdir(), "opchat-routes-"));
  setChatStoreForTests(createFileStore(dir));
});
test.after(async () => {
  await rm(dir, { recursive: true, force: true });
});

async function newConversation() {
  const res = await createConversation(post("", JSON.stringify({ kind: "sheet" }), { headers: { "content-type": "application/json" } }), { guild: G });
  assert.equal(res.status, 201);
  return (await res.json()).conversation.id;
}

test("only operators and approvers of the guild reach the chat", async () => {
  assert.equal((await listConversations(new Request(url("", "member")), { guild: G })).status, 403);
  assert.equal((await listConversations(new Request(url("", "")), { guild: G })).status, 401);
  assert.equal((await listConversations(new Request(url("", "approver")), { guild: G })).status, 200);
  const cross = await createConversation(post("", "{}", { origin: "https://evil.example" }), { guild: G });
  assert.equal(cross.status, 403);
});

test("turn route streams stages, answers settle a tab, confirm, csv download", async () => {
  const id = await newConversation();
  const form = new FormData();
  form.set("text", "시트예요");
  form.set("file", new Blob([await workbook()]), "guild.xlsx");
  const res = await postTurn(post(`/${id}/turn`, form), { guild: G, id }, { model: null });
  assert.equal(res.headers.get("content-type"), "text/event-stream; charset=utf-8");
  const events = await readSse(res);
  assert.equal(events.at(-1).type, "end");
  assert.ok(events.some((e) => e.type === "state" && e.data.stages.some((s) => s.id === "triage" && s.status === "done")));
  const state = events.filter((e) => e.type === "state").at(-1).data;
  assert.ok(!JSON.stringify(state).includes("secrets"));
  const unresolved = state.items.filter((i) => i.status === "unresolved");
  assert.equal(unresolved.length, 1);

  const answer = new FormData();
  answer.set("action", "answer");
  answer.set("tab_id", unresolved[0].tab_id);
  answer.set("choice", "other");
  await readSse(await postTurn(post(`/${id}/turn`, answer), { guild: G, id }, { model: null }));
  const confirm = new FormData();
  confirm.set("action", "confirm");
  const confirmEvents = await readSse(await postTurn(post(`/${id}/turn`, confirm), { guild: G, id }, { model: null }));
  assert.ok(confirmEvents.some((e) => e.type === "state" && e.data.confirmed?.by === "ax-agent(chat)"));

  const csv = await downloadCsv(new Request(`${BASE}/g/${G}/operator-chat/api/${id}/csv?role=operator&kind=classification`), { guild: G, id });
  assert.equal(csv.headers.get("content-type"), "text/csv; charset=utf-8");
  assert.match(csv.headers.get("content-disposition"), /attachment; filename="guildops-classification-/);
  const bytes = Buffer.from(await csv.arrayBuffer());
  assert.deepEqual([...bytes.subarray(0, 3)], [0xef, 0xbb, 0xbf], "UTF-8 BOM for Excel");
  assert.ok(bytes.toString("utf8").includes("보탐 분배"));
  const read = await readConversation(new Request(url(`/${id}`)), { guild: G, id });
  assert.equal((await read.json()).conversation.confirmed.by, "ax-agent(chat)");
});

test("refused turns get a status before any stream opens", async () => {
  const id = await newConversation();
  const big = await postTurn(post(`/${id}/turn`, "x", { headers: { "content-length": String(21 * 1024 * 1024) } }), { guild: G, id });
  assert.equal(big.status, 413);
  const csvForm = new FormData();
  csvForm.set("file", new Blob(["a,b\n"]), "a.csv");
  const wrong = await postTurn(post(`/${id}/turn`, csvForm), { guild: G, id });
  assert.equal(wrong.status, 400);
  assert.equal((await wrong.json()).error, "attachment_type_refused");
  const empty = await postTurn(post(`/${id}/turn`, new FormData()), { guild: G, id });
  assert.equal((await empty.json()).error, "empty_turn");
  const missing = new FormData();
  missing.set("text", "hi");
  const notFound = await postTurn(post(`/00000000-0000-0000-0000-000000000000/turn`, missing), { guild: G, id: "00000000-0000-0000-0000-000000000000" });
  assert.equal(notFound.status, 404);
});

// D100 (min 2026-12-02 "승인자라는 건 제외합니다"): the approver may talk in the chat but never attaches a sheet.
test("an approver's sheet attachment is refused with 403 before any stream; the operator's is taken", async () => {
  const made = await createConversation(post("", JSON.stringify({ kind: "sheet" }), { role: "approver", headers: { "content-type": "application/json" } }), { guild: G });
  assert.equal(made.status, 201);
  const id = (await made.json()).conversation.id;
  const form = new FormData();
  form.set("text", "시트예요");
  form.set("file", new Blob([await workbook()]), "guild.xlsx");
  const refused = await postTurn(post(`/${id}/turn`, form, { role: "approver" }), { guild: G, id });
  assert.equal(refused.status, 403);
  assert.equal((await refused.json()).error, "attachment_role_refused");
  const conv = await (await readConversation(new Request(url(`/${id}`, "approver")), { guild: G, id })).json();
  assert.equal(conv.conversation.attachments.length, 0, "nothing of the file is kept");
  assert.equal(conv.conversation.messages.length, 0);
  const opId = await newConversation();
  const opForm = new FormData();
  opForm.set("text", "시트예요");
  opForm.set("file", new Blob([await workbook()]), "guild.xlsx");
  const taken = await postTurn(post(`/${opId}/turn`, opForm), { guild: G, id: opId });
  assert.equal(taken.status, 200);
  await readSse(taken);
});

test("stop: aborting the request stops the model and keeps the partial reply", async () => {
  const id = await newConversation();
  const controller = new AbortController();
  const form = new FormData();
  form.set("text", "길게 말해 주세요");
  const res = await postTurn(post(`/${id}/turn`, form, { signal: controller.signal }), { guild: G, id }, { model: fakeModel({ reply: "나".repeat(300), chunkMs: 5 }) });
  let deltas = 0;
  await readSse(res, (event) => {
    if (event.type === "delta" && ++deltas === 3) controller.abort();
  });
  const conv = (await (await readConversation(new Request(url(`/${id}`)), { guild: G, id })).json()).conversation;
  const reply = conv.messages.at(-1);
  assert.equal(reply.status, "stopped");
  assert.ok(reply.text.length > 0 && reply.text.length < 300);
});

test("a second turn while one is running is refused as busy", async () => {
  const id = await newConversation();
  const slow = new FormData();
  slow.set("text", "하나");
  const fast = new FormData();
  fast.set("text", "둘");
  const model = fakeModel({ reply: "다".repeat(120), chunkMs: 5 });
  const first = postTurn(post(`/${id}/turn`, slow), { guild: G, id }, { model });
  const firstRes = await first;
  const firstEvents = readSse(firstRes);
  await new Promise((r) => setTimeout(r, 20));
  const second = await readSse(await postTurn(post(`/${id}/turn`, fast), { guild: G, id }, { model }));
  assert.ok(second.some((e) => e.type === "error" && e.data.code === "turn_busy"));
  await firstEvents;
});

test("the shipped route forwards a sheet conversation's message to the job server's /chat/turn (no model call in the face)", async () => {
  resetTurnLimitsForTests();
  const id = await newConversation();
  const saved = { url: process.env.GUILDOPS_JOB_URL, token: process.env.GUILDOPS_JOB_TOKEN, fetch: globalThis.fetch };
  const calls = [];
  process.env.GUILDOPS_JOB_URL = "http://jobs.test";
  process.env.GUILDOPS_JOB_TOKEN = "synthetic-token";
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), init });
    const body = 'event: meta\ndata: {}\n\nevent: delta\ndata: {"text":"작업 서버 답이에요."}\n\nevent: done\ndata: {"suggestions":[],"check":null,"issues":[]}\n\n';
    return new Response(body, { status: 200, headers: { "content-type": "text/event-stream" } });
  };
  try {
    const attach = new FormData();
    attach.set("text", "시트예요");
    attach.set("file", new Blob([await workbook()]), "guild.xlsx");
    await readSse(await postTurn(post(`/${id}/turn`, attach), { guild: G, id }, { uploadStore: null }));
    const form = new FormData();
    form.set("text", "T01은 어느 묶음이에요?");
    const events = await readSse(await postTurn(post(`/${id}/turn`, form), { guild: G, id }, { uploadStore: null }));
    assert.ok(events.some((e) => e.type === "delta" && e.data.text === "작업 서버 답이에요."));
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "http://jobs.test/chat/turn");
    assert.equal(calls[0].init.headers["x-job-token"], "synthetic-token");
    assert.equal(JSON.parse(calls[0].init.body).guild, G);
  } finally {
    globalThis.fetch = saved.fetch;
    if (saved.url === undefined) delete process.env.GUILDOPS_JOB_URL;
    else process.env.GUILDOPS_JOB_URL = saved.url;
    if (saved.token === undefined) delete process.env.GUILDOPS_JOB_TOKEN;
    else process.env.GUILDOPS_JOB_TOKEN = saved.token;
  }
});

test("per-guild turn limit answers 429 before any stream", async () => {
  resetTurnLimitsForTests();
  const id = await newConversation();
  const form = () => {
    const f = new FormData();
    f.set("text", "질문");
    return f;
  };
  const model = fakeModel({ reply: "네." });
  await readSse(await postTurn(post(`/${id}/turn`, form()), { guild: G, id }, { model, turnLimit: 1 }));
  const limited = await postTurn(post(`/${id}/turn`, form()), { guild: G, id }, { model, turnLimit: 1 });
  assert.equal(limited.status, 429);
  assert.equal((await limited.json()).error, "chat_rate_limited");
  resetTurnLimitsForTests();
});
