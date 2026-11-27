// One chat turn. The shipped route calls handleTurn; tests call it too.
// Actions: message (text and/or one .xlsx), answer (settle a tab's bundle),
// confirm (server validation, then confirm in the agent's name — D82),
// retry (re-run the last failed/stopped step), start_new_game (template slot).
// The chat never computes or approves amounts, merges identities or changes roles.
import { randomUUID } from "node:crypto";

import { parseWorkbook } from "../../../lib/intake/parse.js";
import { recordModelCall } from "../../../lib/usage.js";
import { BUNDLES, CHOICE_IDS, DISCARD, bundleLabel } from "./bundles.js";
import { STAGES, runGraph } from "./graph.js";
import { PromptRefused, buildModelInput } from "./prompt.js";
import { buildStructure } from "./structure.js";

export const MAX_TEXT_CHARS = 4000;
const MB = 1024 * 1024;
// The chat reads whole real workbooks (2026-11-27 min: "워크북 읽을 수 있도록 늘리시고").
// Measured on the three local workbooks: largest sheet entry ~55MB unzipped, 62MB total,
// up to ~75k rows and ~1.2k columns; all read untruncated in ≤ 6s, ~350MB RSS.
// The shared intake defaults (lib/zip.js, lib/intake/parse.js) stay as they were.
export const MAX_ATTACHMENT_BYTES = 20 * MB;
export const WORKBOOK_LIMITS = {
  zipLimits: { maxEntries: 300, maxEntryUncompressed: 96 * MB, maxTotalUncompressed: 192 * MB, maxRatio: 100 },
  maxSheets: 100,
  maxRows: 200_000,
  maxCols: 4_000,
};
export const AGENT_NAME = "ax-agent(chat)";

export class TurnRejected extends Error {
  constructor(code, status = 400) {
    super(code);
    this.name = "TurnRejected";
    this.code = code;
    this.status = status;
  }
}

export const MESSAGES = {
  attachment_too_large: "파일이 너무 커요. 20MB 이하 .xlsx만 받을 수 있어요.",
  attachment_type_refused: ".xlsx 파일만 받을 수 있어요.",
  attachment_unreadable: "엑셀 파일을 읽지 못했어요. 다른 이름으로 저장한 .xlsx를 올려 주세요.",
  attachment_zip_limit: "압축을 푼 크기가 안전 한도(시트 하나 96MB, 합계 192MB, 압축률 100배)를 넘어 읽지 않았어요.",
  text_too_long: `메시지는 ${MAX_TEXT_CHARS}자까지예요.`,
  empty_turn: "메시지나 파일을 넣어 주세요.",
  tab_unknown: "그 탭을 찾지 못했어요.",
  choice_unknown: "고를 수 없는 묶음이에요.",
  money_tab_cannot_discard: "돈이 오가는 탭은 버릴 수 없어요. 묶음을 골라 주세요.",
  already_confirmed: "이미 확정한 작업이에요. 새 시트를 넣으면 새로 시작해요.",
  confirm_blocked: "아직 확정할 수 없어요.",
  nothing_to_retry: "다시 할 단계가 없어요.",
  prompt_leak_refused: "시트의 이름·값이 모델로 갈 뻔해서 보내지 않았어요.",
  prompt_label_not_allowlisted: "가리지 않은 시트 글이 있어 모델로 보내지 않았어요.",
  model_failed: "답을 만들지 못했어요. 다시 시도해 주세요.",
  model_login_required: "로컬 claude 로그인이 필요해요.",
  model_off: "지금은 모델 대화가 꺼져 있어요. 첨부·질문 답·확정·CSV는 그대로 돼요.",
  graph_failed: "시트 분석이 중간에 멈췄어요. 다시 시도해 주세요.",
  turn_busy: "앞의 답이 아직 진행 중이에요. 멈추거나 끝난 뒤 보내 주세요.",
  conversation_not_found: "대화를 찾지 못했어요.",
};

const ACTIONS = new Set(["message", "answer", "confirm", "retry", "start_new_game"]);
const running = new Set();

// Cheap checks the route runs before opening the stream, so a refused turn
// gets a real HTTP status instead of an in-stream error.
export function precheckTurn(input = {}) {
  const action = input.action || "message";
  if (!ACTIONS.has(action)) return { code: "action_unknown", status: 400 };
  if (action !== "message") return null;
  const text = String(input.text || "").trim();
  if (!text && !input.file) return { code: "empty_turn", status: 400 };
  if (text.length > MAX_TEXT_CHARS) return { code: "text_too_long", status: 400 };
  const refused = rejectAttachment(input.file);
  if (refused) return { code: refused, status: refused === "attachment_too_large" ? 413 : 400 };
  return null;
}

const secretsCache = new Map();

function now() {
  return new Date().toISOString();
}

export function rejectAttachment(file) {
  if (!file) return null;
  const name = String(file.name || "").toLowerCase();
  if (!name.endsWith(".xlsx")) return "attachment_type_refused";
  const size = Number(file.size ?? file.buffer?.length ?? 0);
  if (size > MAX_ATTACHMENT_BYTES || (file.buffer && file.buffer.length > MAX_ATTACHMENT_BYTES)) return "attachment_too_large";
  if (!file.buffer || file.buffer.length < 4) return "attachment_unreadable";
  if (file.buffer[0] !== 0x50 || file.buffer[1] !== 0x4b) return "attachment_type_refused";
  return null;
}

export function publicView(conv) {
  return {
    id: conv.id,
    guild: conv.guild,
    kind: conv.kind,
    title: conv.title,
    updated_at: conv.updated_at,
    attachments: (conv.attachments || []).map(({ name, size, at }) => ({ name, size, at })),
    tabs: (conv.structure?.tabs || []).map((tab) => ({
      id: tab.id,
      name: tab.name,
      label: tab.label,
      headers: tab.headers,
      raw_headers: tab.raw_headers || [],
      rows: tab.rows,
      formulas: tab.formulas,
      refused_functions: tab.refused_functions,
      money: tab.money,
    })),
    stages: STAGES.map((stage) => ({ ...stage, ...(conv.run?.stages?.[stage.id] || { status: "waiting" }) })),
    run_status: conv.run?.status || null,
    items: conv.items || [],
    issues: conv.issues || [],
    confirmed: conv.confirmed,
    confirm: confirmState(conv),
    messages: conv.messages,
  };
}

export function confirmState(conv) {
  const blockers = [];
  if (!conv.structure) blockers.push("시트가 없어요");
  if (conv.run && conv.run.status !== "done") blockers.push("분석이 끝나지 않았어요");
  if (!conv.run && conv.structure) blockers.push("분석을 시작하지 않았어요");
  const unresolved = (conv.items || []).filter((item) => item.status === "unresolved");
  if (unresolved.length) blockers.push(`미정 탭 ${unresolved.length}개`);
  const tabs = new Map((conv.structure?.tabs || []).map((tab) => [tab.id, tab]));
  const droppedMoney = (conv.items || []).filter((item) => item.status === "discarded" && tabs.get(item.tab_id)?.money);
  if (droppedMoney.length) blockers.push(`버린 돈 탭 ${droppedMoney.length}개`);
  if (conv.confirmed) blockers.push("이미 확정했어요");
  return { enabled: blockers.length === 0, blockers };
}

async function loadSecrets(store, conv) {
  const att = conv.attachments?.[conv.attachments.length - 1];
  if (!att) return [];
  const key = `${conv.id}:${att.sha256}`;
  if (secretsCache.has(key)) return secretsCache.get(key);
  const buffer = await store.readUpload(conv.id, att.sha256);
  const { secrets } = buildStructure(await parseWorkbook(buffer, WORKBOOK_LIMITS));
  secretsCache.set(key, secrets);
  return secrets;
}

function addMessage(conv, message) {
  const full = { id: randomUUID(), at: now(), status: "done", cards: [], ...message };
  conv.messages.push(full);
  return full;
}

function graphSummaryText(conv) {
  const items = conv.items || [];
  const counts = {};
  for (const item of items) {
    const key = item.status === "unresolved" ? "미정" : item.status === "discarded" ? "버림" : bundleLabel(item.bundle);
    counts[key] = (counts[key] || 0) + 1;
  }
  const parts = Object.entries(counts).map(([label, n]) => `${label} ${n}`);
  const refused = (conv.issues || []).filter((i) => i.kind === "function_refused").length;
  const unresolved = items.filter((i) => i.status === "unresolved").length;
  const lines = [`탭 ${items.length}개를 살펴봤어요. ${parts.join(" · ")}.`];
  if (refused) lines.push(`엔진이 계산하지 않는 함수가 든 탭 ${refused}개는 원본 보기만 해요(검사 불일치).`);
  lines.push(unresolved ? `정하지 못한 탭 ${unresolved}개는 아래 카드에서 묶음을 골라 주세요.` : "모든 탭에 묶음 제안이 있어요. 확인 뒤 확정할 수 있어요.");
  return lines.join("\n");
}

async function runGraphTurn({ store, conv, assistant, actor, signal, emit, graphRunner }) {
  const att = conv.attachments[conv.attachments.length - 1];
  conv.run = { status: "running", stages: {}, started_at: now() };
  conv.items = [];
  conv.issues = [];
  conv.review = [];
  conv.confirmed = null;
  const runner = graphRunner || runGraph;
  try {
    const events = runner({
      structure: conv.structure,
      job: { guild: conv.guild, game: conv.game || null, workbook_ref: att.ref, actor },
      signal,
    });
    for await (const event of events) {
      if (event.type === "stage") {
        conv.run.stages[event.stage] = { status: event.status, summary: event.summary || null };
      } else if (event.type === "proposal") {
        conv.items = event.items.map((item) => ({ ...item, decided_by: item.status === "proposed" ? AGENT_NAME : null }));
      } else if (event.type === "issue") {
        conv.issues.push({ ...event.issue, resolved: false });
      } else if (event.type === "done") {
        conv.run.status = "done";
        conv.run.job_id = event.job_id;
      }
      emit("state", publicView(conv));
    }
    if (conv.run.status !== "done") throw new Error("graph_incomplete");
    assistant.text = graphSummaryText(conv);
    assistant.status = "done";
  } catch (err) {
    const aborted = signal?.aborted;
    conv.run.status = aborted ? "stopped" : "failed";
    for (const stage of STAGES) {
      if (conv.run.stages[stage.id]?.status === "running") conv.run.stages[stage.id].status = aborted ? "stopped" : "failed";
    }
    assistant.status = aborted ? "stopped" : "error";
    assistant.error = aborted ? null : "graph_failed";
    assistant.text = aborted ? "분석을 멈췄어요. 다시 시도하면 처음부터 해요." : MESSAGES.graph_failed;
  }
  await store.save(conv);
  emit("message_update", assistant);
  emit("state", publicView(conv));
}

async function drive(iterator, onText) {
  for (;;) {
    const { value, done } = await iterator.next();
    if (done) return value || {};
    if (value?.type === "text") onText(value.text);
  }
}

async function runModelTurn({ store, conv, model, usageStore, actor, signal, emit }) {
  if (!model) {
    const off = addMessage(conv, { role: "assistant", text: MESSAGES.model_off, kind: "model", status: "done" });
    await store.save(conv);
    emit("message", off);
    return;
  }
  let input;
  try {
    input = buildModelInput(conv, { secrets: await loadSecrets(store, conv) });
  } catch (err) {
    const code = err instanceof PromptRefused ? err.code : "model_failed";
    const msg = addMessage(conv, { role: "assistant", kind: "model", status: "error", error: code, text: MESSAGES[code] || MESSAGES.model_failed });
    await store.save(conv);
    emit("message", msg);
    return;
  }
  const assistant = addMessage(conv, { role: "assistant", kind: "model", status: "streaming", text: "" });
  emit("message", assistant);
  const started = Date.now();
  let result = {};
  let errorKind = null;
  try {
    result = await drive(model.stream({ system: input.system, messages: input.messages, signal }), (text) => {
      assistant.text += text;
      emit("delta", { id: assistant.id, text });
    });
    assistant.status = "done";
  } catch (err) {
    if (signal?.aborted || err?.name === "AbortError") {
      assistant.status = "stopped";
      errorKind = "stopped";
    } else {
      assistant.status = "error";
      assistant.error = err?.code === "model_login_required" ? "model_login_required" : "model_failed";
      errorKind = assistant.error;
    }
  }
  try {
    await recordModelCall(usageStore, {
      feature: "other",
      backend: model.backend === "fake" ? "claude_cli" : model.backend,
      model: result.model || model.model,
      guildId: null,
      userId: null,
      usage: result.usage || {},
      costUsd: result.costUsd ?? null,
      latencyMs: result.latencyMs ?? Date.now() - started,
      ok: assistant.status === "done",
      errorKind,
    });
  } catch {
    /* usage logging must not break the chat */
  }
  await store.save(conv);
  emit("message_update", assistant);
}

function answerTurn({ conv, input, actor }) {
  if (conv.confirmed) throw new TurnRejected("already_confirmed", 409);
  const tab = (conv.structure?.tabs || []).find((t) => t.id === input.tabId);
  const item = (conv.items || []).find((i) => i.tab_id === input.tabId);
  if (!tab || !item) throw new TurnRejected("tab_unknown");
  if (!CHOICE_IDS.has(input.choice)) throw new TurnRejected("choice_unknown");
  if (input.choice === DISCARD.id && tab.money) throw new TurnRejected("money_tab_cannot_discard");
  const before = item.status === "unresolved" ? "미정" : item.status === "discarded" ? DISCARD.label : bundleLabel(item.bundle);
  if (input.choice === DISCARD.id) {
    item.bundle = null;
    item.status = "discarded";
  } else {
    item.bundle = input.choice;
    item.status = "answered";
  }
  item.decided_by = actor;
  const after = bundleLabel(input.choice);
  conv.review.push({ tab_id: tab.id, before, after, reason: "총무 답(대화)", by: actor, at: now() });
  for (const issue of conv.issues) if (issue.kind === "unresolved" && issue.tab_id === tab.id) issue.resolved = true;
  return addMessage(conv, { role: "user", kind: "answer", text: `${tab.id} → ${after}`, tab_id: tab.id });
}

function confirmTurn({ conv, actor }) {
  const state = confirmState(conv);
  if (!state.enabled) throw new TurnRejected(conv.confirmed ? "already_confirmed" : "confirm_blocked", 409);
  conv.confirmed = { at: now(), by: AGENT_NAME, operator: actor, review: conv.review.length };
  const counts = {};
  for (const item of conv.items) {
    const key = item.status === "discarded" ? DISCARD.label : bundleLabel(item.bundle);
    counts[key] = (counts[key] || 0) + 1;
  }
  const text = [
    "확정했어요. 서버 검증(미정 0, 돈 탭 버림 0, 분석 완료)을 통과했어요.",
    Object.entries(counts).map(([label, n]) => `${label} ${n}`).join(" · "),
    "분류표와 검사 요약을 CSV로 받을 수 있어요. 금액 적용은 플랫폼의 승인 흐름에서 따로 해요.",
  ].join("\n");
  return addMessage(conv, { role: "assistant", kind: "confirm", text, cards: [{ type: "summary" }] });
}

function newGameTurn({ conv }) {
  conv.kind = "new_game";
  return addMessage(conv, {
    role: "assistant",
    kind: "template",
    text: "시트 없이 시작하는 길드는 표준 템플릿으로 시작해요. 공통 기준 세 묶음과 기타를 먼저 보여 드릴게요. 템플릿 파일 자체는 마무리 뒤 따로 확정돼요.",
    cards: [{ type: "template", bundles: BUNDLES.map((b) => ({ id: b.id, label: b.label, example: b.words.slice(0, 5) })) }],
  });
}

export async function handleTurn(args) {
  const key = `${args.guild}:${args.convId}`;
  if (running.has(key)) throw new TurnRejected("turn_busy", 409);
  running.add(key);
  try {
    return await runTurn(args);
  } finally {
    running.delete(key);
  }
}

async function runTurn({ store, guild, convId, input = {}, actor = "operator", model = null, usageStore = null, emit = () => {}, signal, graphRunner }) {
  const conv = await store.get(guild, convId);
  if (!conv) throw new TurnRejected("conversation_not_found", 404);
  const action = input.action || "message";
  const pre = precheckTurn(input);
  if (pre) throw new TurnRejected(pre.code, pre.status);

  if (action === "answer") {
    const msg = answerTurn({ conv, input, actor });
    await store.save(conv);
    emit("message", msg);
    emit("state", publicView(conv));
    return conv;
  }
  if (action === "confirm") {
    const msg = confirmTurn({ conv, actor });
    await store.save(conv);
    emit("message", msg);
    emit("state", publicView(conv));
    return conv;
  }
  if (action === "start_new_game") {
    const msg = newGameTurn({ conv });
    await store.save(conv);
    emit("message", msg);
    emit("state", publicView(conv));
    return conv;
  }
  if (action === "retry") {
    const last = [...conv.messages].reverse().find((m) => m.role === "assistant");
    if (!last || !["error", "stopped"].includes(last.status)) throw new TurnRejected("nothing_to_retry", 409);
    if (last.kind === "graph") {
      last.status = "streaming";
      last.error = null;
      last.text = "시트를 다시 살펴볼게요.";
      emit("message_update", last);
      await runGraphTurn({ store, conv, assistant: last, actor, signal, emit, graphRunner });
    } else {
      conv.messages = conv.messages.filter((m) => m.id !== last.id);
      emit("message_remove", { id: last.id });
      await runModelTurn({ store, conv, model, usageStore, actor, signal, emit });
    }
    return conv;
  }

  // action === "message"
  const text = String(input.text || "").trim();
  const file = input.file || null;

  let parsed = null;
  if (file) {
    try {
      parsed = await parseWorkbook(file.buffer, WORKBOOK_LIMITS);
    } catch (err) {
      // Zip guard (lib/zip.js) with the chat's limits above.
      if (err?.code === "intake_file_rejected") throw new TurnRejected("attachment_zip_limit", 413);
      throw new TurnRejected("attachment_unreadable");
    }
  }
  const user = addMessage(conv, {
    role: "user",
    kind: "message",
    text,
    attachment: file ? { name: String(file.name), size: file.buffer.length } : null,
  });
  if (file) {
    const saved = await store.saveUpload(conv.id, file.buffer);
    const { tabs, secrets } = buildStructure(parsed);
    secretsCache.set(`${conv.id}:${saved.sha256}`, secrets);
    conv.attachments.push({ name: String(file.name), size: file.buffer.length, sha256: saved.sha256, ref: saved.ref, at: now() });
    conv.structure = { tabs };
    conv.kind = "sheet";
    if (conv.title === "새 시트 작업" || conv.title === "시트 없이 시작") conv.title = String(file.name).replace(/\.xlsx$/i, "").slice(0, 60);
  }
  await store.save(conv);
  emit("message", user);
  emit("state", publicView(conv));

  if (file) {
    const assistant = addMessage(conv, {
      role: "assistant",
      kind: "graph",
      status: "streaming",
      text: "시트를 받았어요. 단계를 진행할게요.",
      cards: [{ type: "stages" }, { type: "result" }, { type: "questions" }, { type: "confirm" }],
    });
    emit("message", assistant);
    await runGraphTurn({ store, conv, assistant, actor, signal, emit, graphRunner });
    return conv;
  }
  await runModelTurn({ store, conv, model, usageStore, actor, signal, emit });
  return conv;
}
