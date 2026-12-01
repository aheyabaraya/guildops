// What the face sends to the job server for one chat turn (plan 22, D92). The system prompt (norms) is not here: it is
// the versioned feature pack ax-agent/feature-context/features/operator-chat/, read by the job server. Rules (D81, AGENTS.md):
// - sheet-derived text leaves the face only as opaque ids + allowlist-masked labels + counts; instruction-like labels are
//   masked whole (structure.js, issue suspicious_label)
// - text the operator types is user input, but any workbook word in it is masked, and long numbers (amounts) are masked
// - the outgoing turn is scanned; a workbook word or a non-allowlisted label refuses it before it leaves
// - workbook words go to the job server only as sha256 hashes, for its reply leak scan; a face without a disk (Vercel)
//   keeps only those hashes (secrets.js hashSecrets) and masks with them
import { bundleLabel } from "./bundles.js";
import { STAGES } from "./graph.js";
import { NUMBER_MARK, REDACT, labelIsAllowlisted, wordTokens } from "./redact.js";
import { toSecrets, wordHash } from "./secrets.js";
import { modelView } from "./structure.js";

export { wordHash };

export const MAX_HISTORY = 20;

export class PromptRefused extends Error {
  constructor(code, detail) {
    super(code);
    this.name = "PromptRefused";
    this.code = code;
    this.detail = detail;
  }
}

const LONG_NUMBER_RE = /\d[\d,._]{2,}\d|\d{3,}/gu;

// `secrets`: the workbook words (array) or a secrets object of secrets.js (words or their hashes).
export function maskUserText(text, secrets = []) {
  const SENTINEL = "\u0001";
  const result = toSecrets(secrets).mask(String(text || "").replaceAll(SENTINEL, ""));
  let out = result.text;
  let masked = result.masked;
  out = out.replace(LONG_NUMBER_RE, () => {
    masked += 1;
    return NUMBER_MARK;
  });
  return { text: out.replaceAll(SENTINEL, REDACT), masked };
}

export function findLeaks(text, secrets = []) {
  if (Array.isArray(secrets)) {
    const hay = String(text || "");
    return secrets.filter((secret) => secret && secret.length >= 2 && hay.includes(secret));
  }
  return Array.from({ length: toSecrets(secrets).leaks(text) }, () => "[가림]");
}

export function contextBlock(conv) {
  const structure = conv.structure;
  if (!structure) {
    return { kind: conv.kind || "sheet", workbook: null, note: "아직 첨부한 시트가 없다." };
  }
  const items = (conv.items || []).map((item) => ({
    tab_id: item.tab_id,
    bundle: item.bundle || null,
    bundle_label: item.bundle ? bundleLabel(item.bundle) : "미정",
    status: item.status,
    basis: item.basis || [],
  }));
  return {
    kind: conv.kind || "sheet",
    workbook: { tabs: modelView(structure) },
    stages: STAGES.map((stage) => ({ id: stage.id, label: stage.label, status: conv.run?.stages?.[stage.id]?.status || "waiting" })),
    items,
    issues: (conv.issues || []).map((issue) => ({ kind: issue.kind, tab_id: issue.tab_id })),
    confirmed: Boolean(conv.confirmed),
  };
}

function assertContextAllowlisted(ctx) {
  const tabs = ctx.workbook?.tabs || [];
  for (const tab of tabs) {
    for (const label of [tab.label, ...tab.headers]) {
      if (!labelIsAllowlisted(label)) throw new PromptRefused("prompt_label_not_allowlisted", tab.id);
    }
  }
  for (const item of ctx.items || []) {
    for (const word of item.basis) {
      if (!labelIsAllowlisted(word)) throw new PromptRefused("prompt_label_not_allowlisted", item.tab_id);
    }
  }
}

// The turn the face forwards: masked messages, the structural context (what the job server re-validates and uses until a
// job of its own exists) and the workbook words as hashes. messages: stored conversation messages [{role, text, status}].
export function buildTurnInput(conv, { secrets = [] } = {}) {
  const ctx = contextBlock(conv);
  assertContextAllowlisted(ctx);
  const known = toSecrets(secrets);
  const history = (conv.messages || [])
    .filter((m) => (m.role === "user" || m.role === "assistant") && m.text && m.status !== "error")
    .slice(-MAX_HISTORY);
  const messages = [];
  for (const message of history) {
    const role = message.role;
    const { text } = maskUserText(message.text, known);
    const last = messages[messages.length - 1];
    if (last && last.role === role) last.content += `\n\n${text}`;
    else messages.push({ role, content: text });
  }
  while (messages.length && messages[0].role !== "user") messages.shift();
  if (!messages.length || messages[messages.length - 1].role !== "user") {
    throw new PromptRefused("prompt_needs_user_turn");
  }
  const context = {
    kind: ctx.kind,
    tabs: ctx.workbook?.tabs || [],
    items: ctx.items || [],
    issues: ctx.issues || [],
    stages: ctx.stages || [],
    confirmed: Boolean(ctx.confirmed),
  };
  // Sheet labels are allowlist-checked above, so they are scanned by whole token (a short data word can be part of a
  // vocab word); conversation text is scanned by substring.
  const sheetTokens = [
    ...(ctx.workbook?.tabs || []).flatMap((tab) => [tab.label, ...tab.headers]),
    ...(ctx.items || []).flatMap((item) => item.basis),
  ].flatMap(wordTokens);
  const leaks = [
    ...sheetTokens.filter((token) => known.hasToken(token)),
    ...findLeaks(messages.map((m) => m.content).join("\n"), known),
  ];
  if (leaks.length) throw new PromptRefused("prompt_leak_refused", leaks.length);
  return { messages, context, secretHashes: known.hashes() };
}
