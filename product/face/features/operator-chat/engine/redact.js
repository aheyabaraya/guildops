// JS port of product/service/triage_headers.redact_label (D81). Parity is enforced by
// vectors.json, generated from Python by check/gen_operator_chat_vectors.py.
// Static JSON import: the bundler builds it into the function (a runtime require was missing on Vercel, 2026-12-01).
import VECTORS_JSON from "./vectors.json" with { type: "json" };

const VECTORS = VECTORS_JSON;

export const REDACT = "[가림]";
export const NUMBER_MARK = "[숫자]";
export const DATE_MARK = "[날짜]";
export const MARKS = new Set([REDACT, NUMBER_MARK, DATE_MARK]);

export function normalizeVocabToken(text) {
  return String(text || "").split(/\s+/u).join("").toLowerCase();
}

function buildVocab(words) {
  const out = new Set();
  for (const word of words) {
    const compact = normalizeVocabToken(word);
    if (compact) out.add(compact);
    for (const part of word.split(/\s+/u)) {
      const n = normalizeVocabToken(part);
      if (n) out.add(n);
    }
  }
  return out;
}

export const VOCAB = buildVocab(VECTORS.vocab_words);
export const SUPPORTED_FUNCTIONS = new Set(VECTORS.supported_functions);
export const DISPLAY_ONLY_FUNCTIONS = new Set(VECTORS.display_only_functions);

const DATE_RE =
  "(?:" +
  "\\d{4}년(?:\\d{1,2}월(?:\\d{1,2}일?)?)?" +
  "|\\d{1,2}월\\d{1,2}일?" +
  "|\\d{1,2}월" +
  "|\\d{1,2}일" +
  "|\\d+주차" +
  "|\\d{4}[-./]\\d{1,2}[-./]\\d{1,2}" +
  "|\\d{1,2}[./]\\d{1,2}\\s*[~\\-]\\s*\\d{1,2}[./]\\d{1,2}" +
  ")";
const PUNCT_CLASS = "()\\[\\]{}<>/\\\\|@#$%^&*+=~`'\",.:;!?_·ㆍ—–\\-";
const SCAN_RE = new RegExp(
  `(?<mark>\\[(?:가림|숫자|날짜)\\])` +
    `|(?<date>${DATE_RE})` +
    `|(?<number>\\d+(?:\\.\\d+)?)` +
    `|(?<space>\\s+)` +
    `|(?<punct>[${PUNCT_CLASS}]+)` +
    `|(?<word>[^\\s${PUNCT_CLASS}]+)`,
  "gu",
);

function splitNumberBoundaries(word) {
  const pieces = [];
  let buf = "";
  let mode = null;
  for (const ch of word) {
    const next = /\d/u.test(ch) ? "number" : "word";
    if (mode === null) {
      mode = next;
      buf = ch;
      continue;
    }
    if (next !== mode) {
      pieces.push([mode, buf]);
      buf = ch;
      mode = next;
    } else {
      buf += ch;
    }
  }
  if (buf) pieces.push([mode, buf]);
  return pieces;
}

export function splitLabel(text) {
  const parts = [];
  for (const match of String(text || "").matchAll(SCAN_RE)) {
    const groups = match.groups || {};
    const kind = Object.keys(groups).find((key) => groups[key] !== undefined) || "word";
    const raw = match[0];
    if (kind === "word") parts.push(...splitNumberBoundaries(raw));
    else parts.push([kind, raw]);
  }
  return parts;
}

export function isVocabWord(word) {
  return VOCAB.has(normalizeVocabToken(word));
}

export function redactLabel(text) {
  if (!text) return text;
  const out = [];
  let changed = false;
  for (const [kind, raw] of splitLabel(text)) {
    if (kind === "space" || kind === "punct" || kind === "mark") {
      out.push(raw);
    } else if (kind === "date") {
      out.push(DATE_MARK);
      changed = true;
    } else if (kind === "number") {
      out.push(NUMBER_MARK);
      changed = true;
    } else if (isVocabWord(raw)) {
      out.push(raw);
    } else {
      out.push(REDACT);
      changed = true;
    }
  }
  return changed ? out.join("") : text;
}

// Mark words: a bracketed original like "[name]" redacts to "[[가림]]", and
// re-splitting reads "[[" as punctuation, leaving the mark word on its own.
export const MARK_WORDS = new Set(["가림", "숫자", "날짜"]);

// Every word token of a model-bound sheet label must be a vocab word or a mark.
export function labelIsAllowlisted(label) {
  for (const [kind, raw] of splitLabel(label)) {
    if (kind === "word" && !isVocabWord(raw) && !MARK_WORDS.has(raw)) return false;
    if (kind === "number" || kind === "date") return false;
  }
  return true;
}

export function wordTokens(text) {
  return splitLabel(text)
    .filter(([kind]) => kind === "word")
    .map(([, raw]) => raw);
}

export const _vectors = VECTORS.redact_vectors;
