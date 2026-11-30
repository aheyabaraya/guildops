// Operator chat (갈래 C) engine tests. Synthetic workbook only; the made-up
// nickname and amounts below must never reach a model prompt.
import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";

import { zipSync } from "fflate";

import { MAX_COLS, MAX_ROWS, parseWorkbook } from "../../../lib/intake/parse.js";
import { assertZipLimits, craftZipWithDeclaredSize, inspectZip } from "../../../lib/zip.js";
import { CHOICE_IDS } from "./bundles.js";
import {
  MAX_ATTACHMENT_BYTES,
  MAX_TEXT_CHARS,
  TurnRejected,
  WORKBOOK_LIMITS,
  confirmState,
  handleTurn,
  publicView,
} from "./conversation.js";
import { checksCsv, classificationCsv } from "./csv.js";
import { runFakeGraph, runRemoteGraph } from "./graph.js";
import { CHAT_MODEL, anthropicModel, apiRequest, claudeCliArgv, fakeModel, parseCliLine, renderTranscript } from "./model.js";
import { PromptRefused, buildModelInput, findLeaks, maskUserText } from "./prompt.js";
import { _vectors, labelIsAllowlisted, redactLabel } from "./redact.js";
import { createFileStore } from "./store.js";
import { buildStructure, modelView } from "./structure.js";

const require = createRequire(path.join(process.cwd(), "package.json"));
const ExcelJS = require("exceljs");

const NICK = "가람별";
const NICK2 = "Zetaqq";
const AMOUNT = 1234567;

async function syntheticWorkbook() {
  const wb = new ExcelJS.Workbook();
  const boss = wb.addWorksheet("보탐 분배");
  boss.addRow(["날짜", "보스", "아이템", "낙찰", "분배금"]);
  boss.addRow(["2026-11-01", "월드보스", "스킬북", NICK, AMOUNT]);
  boss.addRow(["2026-11-02", "인터보스", "장비", NICK2, AMOUNT]);
  boss.getCell("E4").value = { formula: "SUM(E2:E3)", result: AMOUNT * 2 };

  const att = wb.addWorksheet("출석 명단");
  att.addRow(["이름", "참여", "출석", "횟수"]);
  att.addRow([NICK, "O", "O", 3]);
  att.addRow([NICK2, "O", "", 1]);

  const bank = wb.addWorksheet("은행");
  bank.addRow(["거래일자", "입금", "지급", "잔액"]);
  bank.addRow(["2026-11-03", AMOUNT, 0, AMOUNT]);

  const odd = wb.addWorksheet(`${NICK} 정리`);
  odd.addRow([`${NICK}표`, "아무말"]);
  odd.addRow(["x", "y"]);

  const calc = wb.addWorksheet("정산 계산");
  calc.addRow(["정산", "금액"]);
  calc.addRow([NICK, AMOUNT]);
  calc.getCell("C2").value = { formula: "FOOBAR(B2)", result: 1 };
  calc.getCell("D2").value = { formula: 'QUERY(A1:B2,"select A")', result: NICK };
  calc.getCell("E2").value = { formula: "_xlfn.XLOOKUP(A2,A1:A2,B1:B2)", result: 1 };
  calc.getCell("F2").value = { formula: '__xludf.DUMMYFUNCTION("FILTER(A1:B2,B1:B2>0)")', result: 1 };
  return Buffer.from(await wb.xlsx.writeBuffer());
}

async function tempStore() {
  const dir = await mkdtemp(path.join(tmpdir(), "opchat-"));
  return { store: createFileStore(dir), cleanup: () => rm(dir, { recursive: true, force: true }) };
}

function collector() {
  const events = [];
  return { events, emit: (type, data) => events.push({ type, data: structuredClone(data) }) };
}

const instantGraph = (args) => runFakeGraph({ ...args, delayMs: 0 });

async function startWithWorkbook(store, extra = {}) {
  const conv = await store.create("g1");
  const buffer = await syntheticWorkbook();
  const { events, emit } = collector();
  await handleTurn({
    store,
    guild: "g1",
    convId: conv.id,
    actor: "op-1",
    input: { action: "message", text: "시트 넣어요", file: { name: "guild.xlsx", size: buffer.length, buffer } },
    emit,
    graphRunner: instantGraph,
    ...extra,
  });
  return { conv: await store.get("g1", conv.id), events };
}

test("js redaction matches python redact_label vectors", () => {
  assert.ok(_vectors.length >= 20);
  for (const vector of _vectors) assert.equal(redactLabel(vector.in), vector.out, JSON.stringify(vector));
});

test("bracketed headers redact to [[가림]] and still pass the allowlist check", () => {
  const out = redactLabel(`[${NICK}] 분배금`);
  assert.equal(out, "[[가림]] 분배금");
  assert.ok(labelIsAllowlisted(out));
  assert.ok(!labelIsAllowlisted(`[${NICK}] 분배금`));
  assert.ok(!labelIsAllowlisted("[[가림]] 12"), "numbers still fail");
});

test("structure model view holds only allowlisted labels and no values", async () => {
  const { tabs, secrets } = buildStructure(await parseWorkbook(await syntheticWorkbook()));
  assert.ok(secrets.includes(NICK) && secrets.includes(NICK2));
  const view = JSON.stringify(modelView({ tabs }));
  assert.ok(!view.includes(NICK) && !view.includes(NICK2));
  assert.ok(!view.includes(String(AMOUNT)));
  assert.ok(!view.includes("FOOBAR"), "unknown function names stay out of the model view");
  for (const tab of tabs) for (const label of [tab.label, ...tab.headers]) assert.ok(labelIsAllowlisted(label), label);
  const calc = tabs.find((t) => t.name === "정산 계산");
  assert.deepEqual(calc.refused_functions, ["FOOBAR"]);
  assert.equal(calc.money, true);
});

test("prompt token check: workbook names and amounts never reach the model", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const { conv } = await startWithWorkbook(store);
    conv.messages.push({ role: "user", text: `${NICK}님이 ${AMOUNT}다이아 받았는데 ${NICK2}는요?`, status: "done" });
    const { secrets } = buildStructure(await parseWorkbook(await syntheticWorkbook()));
    const input = buildModelInput(conv, { secrets });
    const prompt = input.system + JSON.stringify(input.messages);
    for (const bad of [NICK, NICK2, String(AMOUNT), "1,234,567", "FOOBAR"]) assert.ok(!prompt.includes(bad), bad);
    assert.ok(prompt.includes("[가림]"));
    // Our static rules may share common words with the workbook; what came from the
    // workbook or the conversation must not.
    assert.deepEqual(findLeaks(JSON.stringify(input.messages), secrets), []);
  } finally {
    await cleanup();
  }
});

test("prompt guard: a data word inside a vocab word is not a leak; the same word typed alone is masked", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const { conv } = await startWithWorkbook(store);
    // "분배" is vocab; pretend the sheet also holds the data word "배금" (part of "분배금").
    conv.messages.push({ role: "user", text: "배금 탭 설명해 줘", status: "done" });
    const input = buildModelInput(conv, { secrets: ["배금", NICK] });
    assert.ok(input.system.includes("분배금"), "allowlisted label stays");
    assert.ok(!JSON.stringify(input.messages).includes("배금"), "typed data word is masked");
  } finally {
    await cleanup();
  }
});

test("prompt guard refuses a context label that is not allowlisted", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const { conv } = await startWithWorkbook(store);
    conv.structure.tabs[0].label = `${NICK} 분배`; // simulate a masking bug
    conv.messages.push({ role: "user", text: "어때요", status: "done" });
    assert.throws(() => buildModelInput(conv, { secrets: [NICK] }), (err) => err instanceof PromptRefused && err.code === "prompt_label_not_allowlisted");
    assert.equal(maskUserText(`${NICK} 12345`, [NICK]).text, "[가림] [숫자]");
  } finally {
    await cleanup();
  }
});

test("flow: stages → unresolved questions → answers → server-validated confirm → csv", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const { conv, events } = await startWithWorkbook(store);
    assert.equal(conv.run.status, "done");
    for (const stage of ["inventory", "fidelity", "calc_definition", "triage", "review"]) assert.equal(conv.run.stages[stage].status, "done");
    assert.ok(events.some((e) => e.type === "state" && e.data.stages.some((s) => s.status === "running")), "live stage progress is streamed");
    const byName = Object.fromEntries(conv.structure.tabs.map((t) => [t.name, t.id]));
    const item = (name) => conv.items.find((i) => i.tab_id === byName[name]);
    assert.equal(item("보탐 분배").bundle, "joint_content");
    assert.equal(item("출석 명단").bundle, "participation");
    assert.equal(item("은행").bundle, "bank");
    assert.equal(item(`${NICK} 정리`).status, "unresolved");
    assert.equal(item("정산 계산").status, "unresolved");
    assert.ok(conv.issues.some((i) => i.kind === "function_refused" && i.tab_id === byName["정산 계산"]));

    assert.equal(confirmState(conv).enabled, false);
    await assert.rejects(
      handleTurn({ store, guild: "g1", convId: conv.id, input: { action: "confirm" } }),
      (err) => err instanceof TurnRejected && err.code === "confirm_blocked",
    );
    await assert.rejects(
      handleTurn({ store, guild: "g1", convId: conv.id, input: { action: "answer", tabId: byName["정산 계산"], choice: "discard" } }),
      (err) => err.code === "money_tab_cannot_discard",
    );
    await assert.rejects(
      handleTurn({ store, guild: "g1", convId: conv.id, input: { action: "answer", tabId: byName["은행"], choice: "approve_amount" } }),
      (err) => err.code === "choice_unknown",
    );
    await handleTurn({ store, guild: "g1", convId: conv.id, actor: "op-1", input: { action: "answer", tabId: byName["정산 계산"], choice: "bank" } });
    await handleTurn({ store, guild: "g1", convId: conv.id, actor: "op-1", input: { action: "answer", tabId: byName[`${NICK} 정리`], choice: "discard" } });
    const confirmed = await handleTurn({ store, guild: "g1", convId: conv.id, actor: "op-1", input: { action: "confirm" } });
    assert.equal(confirmed.confirmed.by, "ax-agent(chat)");
    assert.equal(confirmed.confirmed.operator, "op-1");
    assert.equal(confirmed.review.length, 2);
    await assert.rejects(handleTurn({ store, guild: "g1", convId: conv.id, input: { action: "confirm" } }), (err) => err.code === "already_confirmed");

    const csv = classificationCsv(confirmed);
    assert.ok(csv.startsWith("\uFEFF탭_id,"));
    assert.ok(csv.includes("정산 계산") && csv.includes("③ 길드 은행 자산") && csv.includes("버림 (원본 보기만)"));
    const checks = checksCsv(confirmed);
    assert.ok(checks.includes("FOOBAR") && checks.includes("확정"));
    assert.ok(!JSON.stringify(publicView(confirmed)).includes("secrets"));
  } finally {
    await cleanup();
  }
});

test("csv neutralises formula-looking cells", () => {
  const conv = {
    structure: { tabs: [{ id: "T01", name: "=HYPERLINK(1)", money: false, formulas: 0 }] },
    items: [{ tab_id: "T01", bundle: "other", status: "answered", basis: [], decided_by: "op" }],
  };
  assert.ok(classificationCsv(conv).includes("'=HYPERLINK(1)"));
});

test("streaming: deltas build the reply and usage is logged without content", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const conv = await store.create("g1");
    const logs = [];
    const { events, emit } = collector();
    await handleTurn({
      store,
      guild: "g1",
      convId: conv.id,
      input: { text: "보탐 분배는 어떻게 나눠요?" },
      model: fakeModel({ reply: "공동 콘텐츠 묶음에서 시트 기준 그대로 계산해요." }),
      usageStore: { insertUsageLog: async (row) => logs.push(row) },
      emit,
    });
    const deltas = events.filter((e) => e.type === "delta").map((e) => e.data.text);
    assert.ok(deltas.length > 1, "reply arrives in pieces");
    const saved = await store.get("g1", conv.id);
    const reply = saved.messages.at(-1);
    assert.equal(reply.status, "done");
    assert.equal(reply.text, deltas.join(""));
    assert.equal(logs.length, 1);
    assert.equal(logs[0].ok, true);
    assert.ok(!("prompt" in logs[0]) && !("text" in logs[0]));
  } finally {
    await cleanup();
  }
});

test("stop: aborting mid-stream keeps the partial reply as stopped", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const conv = await store.create("g1");
    const controller = new AbortController();
    let seen = 0;
    const emit = (type) => {
      if (type === "delta" && ++seen === 2) controller.abort();
    };
    await handleTurn({
      store,
      guild: "g1",
      convId: conv.id,
      input: { text: "길게 설명해 주세요" },
      model: fakeModel({ reply: "가".repeat(200), chunkMs: 5 }),
      emit,
      signal: controller.signal,
    });
    const reply = (await store.get("g1", conv.id)).messages.at(-1);
    assert.equal(reply.status, "stopped");
    assert.ok(reply.text.length > 0 && reply.text.length < 200);
  } finally {
    await cleanup();
  }
});

test("retry: a failed reply is replaced by a fresh one", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const conv = await store.create("g1");
    const model = fakeModel({ reply: "두 번째에 됐어요.", failTimes: 1 });
    await handleTurn({ store, guild: "g1", convId: conv.id, input: { text: "질문" }, model });
    let saved = await store.get("g1", conv.id);
    assert.equal(saved.messages.at(-1).status, "error");
    await handleTurn({ store, guild: "g1", convId: conv.id, input: { action: "retry" }, model });
    saved = await store.get("g1", conv.id);
    assert.equal(saved.messages.filter((m) => m.role === "assistant").length, 1);
    assert.equal(saved.messages.at(-1).status, "done");
    assert.equal(saved.messages.at(-1).text, "두 번째에 됐어요.");
    await assert.rejects(handleTurn({ store, guild: "g1", convId: conv.id, input: { action: "retry" }, model }), (err) => err.code === "nothing_to_retry");
  } finally {
    await cleanup();
  }
});

test("retry after a stopped graph re-runs the analysis", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const controller = new AbortController();
    const stopping = async function* (args) {
      for await (const event of runFakeGraph({ ...args, delayMs: 0 })) {
        yield event;
        if (event.type === "stage" && event.stage === "fidelity" && event.status === "done") controller.abort();
        if (controller.signal.aborted) throw new Error("aborted");
      }
    };
    const { conv } = await startWithWorkbook(store, { graphRunner: stopping, signal: controller.signal });
    assert.equal(conv.run.status, "stopped");
    assert.equal(confirmState(conv).enabled, false);
    await handleTurn({ store, guild: "g1", convId: conv.id, input: { action: "retry" }, graphRunner: instantGraph });
    const again = await store.get("g1", conv.id);
    assert.equal(again.run.status, "done");
    assert.equal(again.messages.filter((m) => m.kind === "graph").at(-1).status, "done");
  } finally {
    await cleanup();
  }
});

test("attachment limits: size, type and zip signature are checked before parsing", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const conv = await store.create("g1");
    const call = (file, text = "") => handleTurn({ store, guild: "g1", convId: conv.id, input: { text, file } });
    const big = Buffer.alloc(MAX_ATTACHMENT_BYTES + 1, 0x50);
    await assert.rejects(call({ name: "a.xlsx", size: big.length, buffer: big }), (err) => err.code === "attachment_too_large" && err.status === 413);
    await assert.rejects(call({ name: "a.csv", size: 4, buffer: Buffer.from("a,b\n") }), (err) => err.code === "attachment_type_refused");
    await assert.rejects(call({ name: "a.xlsx", size: 8, buffer: Buffer.from("notazip!") }), (err) => err.code === "attachment_type_refused");
    // A zip-bomb ratio is refused by the chat's zip limits, not parsed.
    const bomb = Buffer.from(zipSync({ "xl/worksheets/sheet1.xml": new Uint8Array(21 * 1024 * 1024) }));
    await assert.rejects(call({ name: "a.xlsx", size: bomb.length, buffer: bomb }), (err) => err.code === "attachment_zip_limit" && err.status === 413);
    await assert.rejects(call(null, "가".repeat(MAX_TEXT_CHARS + 1)), (err) => err.code === "text_too_long");
    await assert.rejects(call(null, "   "), (err) => err.code === "empty_turn");
    assert.equal((await store.get("g1", conv.id)).messages.length, 0, "rejected turns store nothing");
  } finally {
    await cleanup();
  }
});

test("conversations are scoped to their guild", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const conv = await store.create("g1");
    assert.equal(await store.get("g2", conv.id), null);
    await assert.rejects(handleTurn({ store, guild: "g2", convId: conv.id, input: { text: "x" } }), (err) => err.status === 404);
    assert.equal((await store.list("g2")).length, 0);
  } finally {
    await cleanup();
  }
});

test("new game path shows the template slot with the three bundles", async () => {
  const { store, cleanup } = await tempStore();
  try {
    const conv = await store.create("g1", { kind: "new_game" });
    await handleTurn({ store, guild: "g1", convId: conv.id, input: { action: "start_new_game" } });
    const msg = (await store.get("g1", conv.id)).messages.at(-1);
    assert.equal(msg.cards[0].type, "template");
    assert.equal(msg.cards[0].bundles.length, 4);
    assert.ok(CHOICE_IDS.has("discard"));
  } finally {
    await cleanup();
  }
});

test("remote graph client reads NDJSON events from the job server", async () => {
  const calls = [];
  const lines = [
    { type: "stage", stage: "inventory", status: "done", summary: { tabs: 1 } },
    { type: "done", job_id: "j1" },
  ];
  const fetchImpl = async (url, init) => {
    calls.push({ url: String(url), init });
    if (String(url).endsWith("/jobs")) return new Response(JSON.stringify({ job_id: "j1" }), { status: 200 });
    const body = lines.map((l) => JSON.stringify(l)).join("\n");
    return new Response(new Blob([body.slice(0, 10), body.slice(10)]).stream(), { status: 200 });
  };
  const out = [];
  for await (const ev of runRemoteGraph({ baseUrl: "http://graph.local", job: { guild: "g1", workbook_ref: "r", actor: "a" }, fetchImpl })) out.push(ev);
  assert.deepEqual(out, lines);
  assert.equal(JSON.parse(calls[0].init.body).workbook_ref, "r");
  assert.ok(calls[1].url.endsWith("/jobs/j1/events"));
});

test("claude cli backend: no tools, system prompt passed, stream-json parsed", () => {
  const argv = claudeCliArgv({ system: "SYS" });
  assert.equal(argv[argv.indexOf("--tools") + 1], "");
  assert.equal(argv[argv.indexOf("--system-prompt") + 1], "SYS");
  assert.ok(argv.includes("--include-partial-messages"));
  assert.deepEqual(parseCliLine(JSON.stringify({ type: "stream_event", event: { type: "content_block_delta", delta: { type: "text_delta", text: "안" } } })), { type: "text", text: "안" });
  assert.equal(parseCliLine("not json"), null);
  assert.ok(renderTranscript([{ role: "user", content: "q" }]).endsWith("도우미:"));
});

test("chat zip limits read a sheet the intake default refuses, and still refuse bombs", () => {
  // Declares 25MB unzipped from 1MB stored (ratio 25): past the 20MB intake default, inside the chat limit.
  const zip = craftZipWithDeclaredSize({ name: "xl/worksheets/sheet1.xml", data: Buffer.alloc(1024 * 1024, 0x41), uncompressedSize: 25 * 1024 * 1024 });
  assert.throws(() => inspectZip(zip), (err) => err.reason === "entry_too_large");
  assert.ok(inspectZip(zip, WORKBOOK_LIMITS.zipLimits).length === 1);
  const MB = 1024 * 1024;
  assert.throws(() => assertZipLimits([{ originalSize: 97 * MB, size: 2 * MB }], WORKBOOK_LIMITS.zipLimits), (err) => err.reason === "entry_too_large");
  assert.throws(() => assertZipLimits([{ originalSize: 90 * MB, size: 90 * MB }, { originalSize: 90 * MB, size: 90 * MB }, { originalSize: 20 * MB, size: 20 * MB }], WORKBOOK_LIMITS.zipLimits), (err) => err.reason === "zip_too_large");
  assert.throws(() => assertZipLimits([{ originalSize: 50 * MB, size: 0.4 * MB }], WORKBOOK_LIMITS.zipLimits), (err) => err.reason === "zip_ratio");
});

test("chat reads long and wide sheets without truncation; intake defaults still truncate", async () => {
  const wb = new ExcelJS.Workbook();
  const long = wb.addWorksheet("참여 기록");
  long.addRow(["날짜", "참여", "횟수"]);
  for (let i = 0; i < MAX_ROWS + 50; i += 1) long.addRow(["2026-11-01", "O", 1]);
  const wide = wb.addWorksheet("전투력");
  wide.addRow(Array.from({ length: MAX_COLS + 30 }, (_, i) => (i === 0 ? "전투력" : i)));
  const buffer = Buffer.from(await wb.xlsx.writeBuffer());
  const intake = await parseWorkbook(buffer);
  assert.ok(intake.some((t) => t.truncated), "intake defaults unchanged");
  const chat = await parseWorkbook(buffer, WORKBOOK_LIMITS);
  assert.ok(chat.every((t) => !t.truncated));
  assert.equal(buildStructure(chat).tabs.find((t) => t.name === "참여 기록").rows, MAX_ROWS + 51);
});

test("haiku is the chat model for now; no refusal fallback is sent for it", async () => {
  assert.equal(CHAT_MODEL, "claude-haiku-5-5");
  const haiku = apiRequest({ model: "claude-haiku-5-5", system: "s", messages: [{ role: "user", content: "q" }] });
  assert.equal(haiku.model, "claude-haiku-5-5");
  assert.ok(!("fallbacks" in haiku) && !("betas" in haiku));
  assert.deepEqual(haiku.output_config, { effort: "low" });
  const sonnet = apiRequest({ model: "claude-sonnet-5-5", system: "s", messages: [] });
  assert.equal(sonnet.fallbacks, "default");
  assert.equal(claudeCliArgv({ system: "s" })[claudeCliArgv({ system: "s" }).indexOf("--model") + 1], "claude-haiku-5-5");

  const sent = [];
  const client = {
    beta: {
      messages: {
        stream(params, opts) {
          sent.push({ params, opts });
          const events = [
            { type: "content_block_delta", delta: { type: "text_delta", text: "가" } },
            { type: "content_block_delta", delta: { type: "text_delta", text: "나" } },
          ];
          return {
            async *[Symbol.asyncIterator]() {
              yield* events;
            },
            finalMessage: async () => ({ stop_reason: "end_turn", usage: { input_tokens: 3, output_tokens: 2 }, model: params.model }),
          };
        },
      },
    },
  };
  const it = anthropicModel({ client }).stream({ system: "s", messages: [{ role: "user", content: "q" }] });
  let text = "";
  let result;
  for (;;) {
    const { value, done } = await it.next();
    if (done) {
      result = value;
      break;
    }
    text += value.text;
  }
  assert.equal(text, "가나");
  assert.equal(sent[0].params.model, "claude-haiku-5-5");
  assert.equal(result.usage.output_tokens, 2);
});
