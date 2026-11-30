// Workbook → structure. Two views of the same tabs:
//   operator view (raw tab names, local only, shown to the operator who owns them)
//   model view    (opaque ids + allowlist-masked labels + counts; no data values)
// The secret list is every non-vocab word the workbook holds; it never leaves
// the server and is used to mask user text and to refuse leaking prompts.
// A tab name or header that reads like an instruction (boundary.json suspicious_patterns) is masked as a whole and the
// tab is marked `suspicious` (issue suspicious_label, plan 22): its text never reaches the model, even masked word by word.
import { isSuspicious } from "./boundary.js";
import { hasMoneyWord } from "./bundles.js";
import {
  MARK_WORDS,
  REDACT,
  DISPLAY_ONLY_FUNCTIONS,
  SUPPORTED_FUNCTIONS,
  isVocabWord,
  redactLabel,
  wordTokens,
} from "./redact.js";

const HEADER_SCAN_ROWS = 10;
// Mark words are ours ([가림] etc.); a cell holding them is not a secret.

function secretWord(word) {
  return word.length >= 2 && !isVocabWord(word) && !MARK_WORDS.has(word);
}
const FN_RE = /([A-Z_][A-Z0-9_.]*)\s*\(/g;
// Excel future-function prefixes; Google export wraps formulas in __xludf.DUMMYFUNCTION("…"),
// whose inner functions are matched from the string itself.
const FN_PREFIX_RE = /^(?:_XLFN\.|_XLWS\.|__XLUDF\.)+/;
const WRAPPERS = new Set(["DUMMYFUNCTION"]);

function stringCell(cell) {
  if (!cell || cell.f) return null;
  const v = cell.v;
  if (typeof v !== "string") return null;
  const text = v.trim();
  if (!text) return null;
  if (/^-?[\d,]+(\.\d+)?$/.test(text)) return null;
  return text;
}

function headerRow(rows) {
  let best = { index: -1, texts: [] };
  const limit = Math.min(rows.length, HEADER_SCAN_ROWS);
  for (let i = 0; i < limit; i += 1) {
    const texts = [];
    for (const cell of rows[i] || []) {
      const text = stringCell(cell);
      if (text && !texts.includes(text)) texts.push(text);
    }
    if (texts.length >= 2 && texts.length > best.texts.length) best = { index: i, texts };
  }
  return best;
}

function functionsIn(formula) {
  const found = new Set();
  for (const match of String(formula || "").toUpperCase().matchAll(FN_RE)) {
    const name = match[1].replace(FN_PREFIX_RE, "");
    if (name && !WRAPPERS.has(name) && /^[A-Z]/.test(name)) found.add(name);
  }
  return found;
}

function pad(n) {
  return String(n).padStart(2, "0");
}

export function buildStructure(parsedTabs) {
  const secrets = new Set();
  const tabs = parsedTabs.map((tab, index) => {
    const id = `T${pad(index + 1)}`;
    for (const word of wordTokens(tab.name)) if (secretWord(word)) secrets.add(word);
    let nonEmptyRows = 0;
    let formulas = 0;
    const functions = new Set();
    for (const row of tab.rows) {
      let any = false;
      for (const cell of row || []) {
        if (!cell) continue;
        if (cell.f) {
          formulas += 1;
          any = true;
          for (const fn of functionsIn(cell.f)) functions.add(fn);
        } else if (cell.v != null && String(cell.v).trim() !== "") {
          any = true;
        }
        if (typeof cell.v === "string") {
          for (const word of wordTokens(cell.v)) if (secretWord(word)) secrets.add(word);
        }
      }
      if (any) nonEmptyRows += 1;
    }
    const header = headerRow(tab.rows);
    const suspiciousName = isSuspicious(tab.name);
    const suspiciousHeaders = header.texts.some(isSuspicious);
    const maskedHeaders = [...new Set(header.texts.map((text) => (isSuspicious(text) ? REDACT : redactLabel(text))))];
    const maskedName = suspiciousName ? REDACT : redactLabel(tab.name);
    const tokens = [maskedName, ...maskedHeaders].flatMap(wordTokens).filter(isVocabWord);
    const fnList = [...functions].sort();
    return {
      id,
      name: tab.name,
      label: maskedName,
      headers: maskedHeaders,
      // Operator's own header text (local only, shown to the operator; never in modelView).
      raw_headers: header.texts.slice(0, 20),
      header_row: header.index >= 0 ? header.index + 1 : null,
      rows: nonEmptyRows,
      formulas,
      functions: fnList,
      refused_functions: fnList.filter((fn) => !SUPPORTED_FUNCTIONS.has(fn) && !DISPLAY_ONLY_FUNCTIONS.has(fn)),
      money: hasMoneyWord(tokens),
      tokens: [...new Set(tokens)],
      truncated: Boolean(tab.truncated),
      suspicious: suspiciousName || suspiciousHeaders,
    };
  });
  return { tabs, secrets: [...secrets].sort((a, b) => b.length - a.length) };
}

// What a model may see about the workbook. No raw names, no values.
export function modelView(structure) {
  return structure.tabs.map((tab) => ({
    id: tab.id,
    label: tab.label,
    headers: tab.headers,
    rows: tab.rows,
    formulas: tab.formulas,
    // Only engine-known names; anything else could be a user-defined name.
    functions: tab.functions.filter((fn) => SUPPORTED_FUNCTIONS.has(fn) || DISPLAY_ONLY_FUNCTIONS.has(fn)),
    unsupported_functions: tab.refused_functions.length,
    money: tab.money,
  }));
}
