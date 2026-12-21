// One chat turn. The shipped route calls handleTurn; tests call it too.
// Actions: message (text and/or one .xlsx), answer (settle a tab's bundle),
// confirm (server validation, then confirm in the agent's name — D82),
// retry (re-run the last failed/stopped step), start_new_game (template slot).
// The chat never computes or approves amounts, merges identities or changes roles.
// The model call happens in the ax-agent job server (plan 22, D92): this file builds the masked turn, forwards it
// (model.js) and turns the job server's allowed suggestions into server-drawn cards. Stored message text is masked
// text (workbook words -> [가림], long numbers -> [숫자]); model usage rows are written by the job server.
import { randomUUID } from "node:crypto";

import { parseWorkbook } from "../../../lib/intake/parse.js";
import { SUGGESTION_CARDS } from "./boundary.js";
import { BUNDLES, CHOICE_IDS, DISCARD, bundleLabel } from "./bundles.js";
import { QueueRefused, STAGES, runGraph } from "./graph.js";
import { latestConfirmedJobId, wantsGuildSheet } from "./guild-sheet.js";
import { PromptRefused, buildTurnInput, maskUserText } from "./prompt.js";
import { wordSecrets } from "./secrets.js";
import { buildStructure } from "./structure.js";
import { runAssistantTurn } from "../../assistant/loop.js";
import { ROLE_PACK } from "../../assistant/pack.js";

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
  // D107 showcase caps (lib/showcase.js)
  showcase_quota: "샘플 길드에서 오늘 쓸 수 있는 AI 횟수를 다 썼어요. 이미 만든 대화와 결과는 그대로 볼 수 있어요.",
  showcase_sheet_too_big: "샘플 길드에는 1MB 이하 시트만 넣을 수 있어요.",
  attachment_too_large: "파일이 너무 커요. 20MB 이하 .xlsx만 받을 수 있어요.",
  attachment_type_refused: ".xlsx 파일만 받을 수 있어요.",
  attachment_role_refused: "시트는 총무만 넣을 수 있어요. 승인자는 대화로 물어볼 수 있어요.",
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
  job_server_off: "작업 서버가 연결되지 않아 모델 대화가 꺼져 있어요(GUILDOPS_JOB_URL·GUILDOPS_JOB_TOKEN). 첨부·질문 답·확정·CSV는 그대로 돼요.",
  job_server_unreachable: "작업 서버에 닿지 못했어요. 잠시 뒤 다시 시도해 주세요.",
  chat_rate_limited: "질문이 너무 빨라요. 잠시 뒤 다시 보내 주세요.",
  chat_budget_spent: "오늘 이 길드의 대화 한도를 다 썼어요. 내일 다시 쓸 수 있어요.",
  queue_job_active: "이 길드에 아직 끝나지 않은 시트 분석이 있어요. 끝난 뒤 다시 올려 주세요.",
  queue_too_many_files: "저장된 업로드가 너무 많아요. 이전 작업이 정리된 뒤 다시 올려 주세요.",
  queue_file_too_large: "작업 서버로 보내는 시트는 10MB까지예요.",
  queue_refused: "이 시트를 작업 대기열에 넣지 못했어요.",
  graph_wait_timeout: "분석이 아직 끝나지 않았어요. 잠시 뒤 '다시'를 누르면 이어서 봐요.",
  graph_failed: "시트 분석이 중간에 멈췄어요. 다시 시도해 주세요.",
  turn_busy: "앞의 답이 아직 진행 중이에요. 멈추거나 끝난 뒤 보내 주세요.",
  conversation_not_found: "대화를 찾지 못했어요.",
  chat_store_off: "대화를 저장할 곳(작업 서버)이 연결되지 않아 지금은 대화를 쓸 수 없어요. 관리자에게 알려 주세요.",
  chat_store_unreachable: "대화 저장소(작업 서버)에 닿지 못했어요. 잠시 뒤 다시 보내 주세요.",
  chat_store_too_large: "대화가 너무 길어 저장하지 못했어요. 새 대화를 열어 주세요.",
  chat_store_refused: "가리지 않은 시트 글이 있어 대화를 저장하지 않았어요.",
  chat_owner_missing: "로그인이 필요해요.",
  attachment_not_kept: "배포 화면은 올린 파일을 보관하지 않아요. 시트를 다시 올려 주세요.",
  assistant_daily_spent: "오늘 쓸 수 있는 질문을 다 썼어요. 내일 다시 물어봐요.",
  question_too_long: "질문이 너무 길어요. 짧게 줄여 다시 적어 주세요.",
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

// The newest sheet's workbook words: the words themselves from the kept upload (file store), or their hashes from the
// job-server store (remote-store.js; the words never left the face).
async function loadSecrets(store, conv) {
  const att = conv.attachments?.[conv.attachments.length - 1];
  if (!att) return [];
  if (typeof store.loadSecrets === "function") return store.loadSecrets(conv);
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

const QUEUE_CODES = {
  job_active: "queue_job_active",
  too_many_files: "queue_too_many_files",
  file_too_large: "queue_file_too_large",
};

async function runGraphTurn({ store, conv, assistant, actor, actorId, signal, emit, graphRunner, uploadStore, buffer, resumeJobId = null }) {
  const att = conv.attachments[conv.attachments.length - 1];
  conv.run = { status: "running", stages: {}, started_at: now(), source: "fake" };
  conv.items = [];
  conv.issues = [];
  conv.review = [];
  conv.confirmed = null;
  const runner = graphRunner || runGraph;
  try {
    const events = runner({
      structure: conv.structure,
      job: { guild: conv.guild, game: conv.game || null, workbook_ref: att.ref, actor, actorId },
      buffer: resumeJobId ? null : buffer || (await store.readUpload(conv.id, att.sha256)),
      uploadStore,
      jobId: resumeJobId,
      signal,
    });
    for await (const event of events) {
      if (event.type === "queued") {
        conv.run.source = "queue";
        conv.run.job_id = event.job_id;
        await store.save(conv);
      } else if (event.type === "stage") {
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
    const code =
      err instanceof QueueRefused
        ? QUEUE_CODES[err.code] || "queue_refused"
        : err?.message === "graph_wait_timeout"
          ? "graph_wait_timeout"
          : err?.code === "attachment_not_kept"
            ? "attachment_not_kept"
            : "graph_failed";
    conv.run.status = aborted ? "stopped" : "failed";
    for (const stage of STAGES) {
      if (conv.run.stages[stage.id]?.status === "running") conv.run.stages[stage.id].status = aborted ? "stopped" : "failed";
    }
    assistant.status = aborted ? "stopped" : "error";
    assistant.error = aborted ? null : code;
    assistant.text = aborted
      ? conv.run.job_id
        ? "보기를 멈췄어요. 작업 서버의 분석은 계속돼요. 다시 시도하면 이어서 봐요."
        : "분석을 멈췄어요. 다시 시도하면 처음부터 해요."
      : MESSAGES[code];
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

function mergeIssues(conv, issues) {
  for (const issue of issues || []) {
    if (!issue || typeof issue.kind !== "string") continue;
    if (conv.issues.some((i) => i.kind === issue.kind && i.tab_id === issue.tab_id)) continue;
    conv.issues.push({ kind: issue.kind, tab_id: issue.tab_id ?? null, apply: false, resolved: false });
  }
}

// Suggestions are ids from the job server's fixed list, already filtered by its state; the face checks its own state
// again and draws the existing cards (their buttons go through the normal turn actions and checks).
function suggestionCards(conv, suggestions) {
  const allowed = {
    open_stages: Boolean(conv.run),
    open_result: (conv.items || []).length > 0,
    open_questions: (conv.items || []).some((i) => i.status === "unresolved") && !conv.confirmed,
    open_confirm: confirmState(conv).enabled,
    download_csv: Boolean(conv.confirmed),
  };
  const cards = [];
  for (const id of suggestions || []) {
    const type = SUGGESTION_CARDS[id];
    if (type && allowed[id] && !cards.some((c) => c.type === type)) cards.push({ type });
  }
  return cards;
}

function isSheetless(conv) {
  return !(conv.attachments && conv.attachments.length) && !conv.run;
}

async function runAssistantModelTurn({ store, conv, roleAssistant, signal, emit }) {
  const looking = ROLE_PACK.looking_sentence;
  const msg = addMessage(conv, { role: "assistant", kind: "model", status: "streaming", text: looking });
  emit("message", msg);
  try {
    const prior = conv.messages.filter((m) => m !== msg && (m.role === "user" || m.role === "assistant") && m.text && m.status !== "error");
    const lastUser = [...prior].reverse().find((m) => m.role === "user");
    const question = lastUser?.text || "";
    const history = prior.filter((m) => m !== lastUser).map((m) => ({ role: m.role, text: m.text }));
    const result = await runAssistantTurn({
      role: roleAssistant.role,
      guild: conv.guild,
      userKey: roleAssistant.userKey,
      history,
      question,
      read: roleAssistant.read,
      step: roleAssistant.step,
      emit: (type, data) => {
        if (type === "status") {
          msg.text = data.text || looking;
          emit("message_update", msg);
        }
      },
      signal,
    });
    msg.text = result.text;
    msg.status = "done";
    if (result.check) msg.check = result.check;
  } catch (err) {
    if (signal?.aborted || err?.name === "AbortError") {
      msg.status = "stopped";
    } else {
      msg.status = "error";
      const code = err?.code && MESSAGES[err.code] ? err.code : "model_failed";
      msg.error = code;
      msg.text = MESSAGES[code];
    }
  }
  await store.save(conv);
  emit("message_update", msg);
}

async function runModelTurn({ store, conv, model, signal, emit, uploadStore = null, actorId = null, roleAssistant = null }) {
  if (roleAssistant && isSheetless(conv)) {
    await runAssistantModelTurn({ store, conv, roleAssistant, signal, emit });
    return;
  }
  if (!model) {
    const off = addMessage(conv, { role: "assistant", text: MESSAGES.job_server_off, kind: "model", status: "done" });
    await store.save(conv);
    emit("message", off);
    return;
  }
  let input;
  let secrets = [];
  try {
    secrets = await loadSecrets(store, conv);
    input = buildTurnInput(conv, { secrets });
  } catch (err) {
    const code = err instanceof PromptRefused ? err.code : "model_failed";
    const msg = addMessage(conv, { role: "assistant", kind: "model", status: "error", error: code, text: MESSAGES[code] || MESSAGES.model_failed });
    await store.save(conv);
    emit("message", msg);
    return;
  }
  const sheetJobId = wantsGuildSheet(conv) ? await latestConfirmedJobId(uploadStore, { guild: conv.guild, userId: actorId }) : null;
  const assistant = addMessage(conv, { role: "assistant", kind: "model", status: "streaming", text: "" });
  emit("message", assistant);
  let result = {};
  try {
    result = await drive(
      model.stream({
        guild: conv.guild,
        convId: conv.id,
        jobId: conv.run?.source === "queue" ? conv.run.job_id || null : null,
        sheetJobId,
        messages: input.messages,
        context: input.context,
        secretHashes: input.secretHashes,
        signal,
      }),
      (text) => {
        assistant.text += text;
        emit("delta", { id: assistant.id, text });
      },
    );
    assistant.status = "done";
    // The job server checked the whole reply before sending it (its workbook-word check uses the hashes of the words
    // this face found, minus words the norms use themselves); the face keeps the check code it reports.
    if (result.check) assistant.check = result.check;
    mergeIssues(conv, result.issues);
    const cards = suggestionCards(conv, result.suggestions);
    if (cards.length) assistant.cards = cards;
  } catch (err) {
    if (signal?.aborted || err?.name === "AbortError") {
      assistant.status = "stopped";
    } else {
      assistant.status = "error";
      const code = err?.code && MESSAGES[err.code] ? err.code : "model_failed";
      assistant.error = code;
      if (!assistant.text) assistant.text = MESSAGES[code];
    }
  }
  await store.save(conv);
  emit("message_update", assistant);
  if (result.issues?.length) emit("state", publicView(conv));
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

async function runTurn({ store, guild, convId, owner = null, input = {}, actor = "operator", actorId = null, model = null, uploadStore = null, emit = () => {}, signal, graphRunner, roleAssistant = null }) {
  const conv = await store.get(guild, convId, owner);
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
      const resumeJobId = conv.run?.source === "queue" && conv.run.job_id ? conv.run.job_id : null;
      await runGraphTurn({ store, conv, assistant: last, actor, actorId, signal, emit, graphRunner, uploadStore, resumeJobId });
    } else {
      conv.messages = conv.messages.filter((m) => m.id !== last.id);
      emit("message_remove", { id: last.id });
      await runModelTurn({ store, conv, model, signal, emit, uploadStore, actorId, roleAssistant });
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
  // stored as masked text (D92): workbook words of the newest sheet (this turn's or the last one) and long numbers
  const parsedSecrets = parsed ? buildStructure(parsed) : null;
  const maskSecrets = parsedSecrets ? parsedSecrets.secrets : await loadSecrets(store, conv);
  const user = addMessage(conv, {
    role: "user",
    kind: "message",
    text: maskUserText(text, maskSecrets).text,
    attachment: file ? { name: String(file.name), size: file.buffer.length } : null,
  });
  if (file) {
    const saved = await store.saveUpload(conv.id, file.buffer);
    const { tabs, secrets } = parsedSecrets;
    secretsCache.set(`${conv.id}:${saved.sha256}`, secrets);
    conv.attachments.push({ name: String(file.name), size: file.buffer.length, sha256: saved.sha256, ref: saved.ref, at: now() });
    conv.structure = { tabs };
    conv.kind = "sheet";
    if (conv.title === "새 시트 작업" || conv.title === "시트 없이 시작") conv.title = String(file.name).replace(/\.xlsx$/i, "").slice(0, 60);
  }
  await store.save(conv);
  if (file && typeof store.saveSecrets === "function") await store.saveSecrets(conv, wordSecrets(parsedSecrets.secrets));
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
    await runGraphTurn({ store, conv, assistant, actor, actorId, signal, emit, graphRunner, uploadStore, buffer: file.buffer });
    return conv;
  }
  await runModelTurn({ store, conv, model, signal, emit, uploadStore, actorId, roleAssistant });
  return conv;
}
