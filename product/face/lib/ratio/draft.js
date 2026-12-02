// Where a distribution ratio draft starts, and what each field may do (QA 2026-11-30: no guild could start a draft).
// Pure: no I/O. The store (SQL 041 propose_ratio_draft, or the fixture) decides every rule again; this module only
// shapes the form and refuses an obviously wrong submission early with the same codes.
//
// Three starts, in order:
//   sheet_approved  the guild's approved version came from its sheet: adjust it, starting from the sheet default values
//   sheet_server    no approved sheet version, but the work server's sheet policy (GET /policy) has adjustable rows
//   template        no sheet ratios: the guild's default method (엔빵, 전투력, or 참여·전투력 비율 w1 + w2 = 100)
import { NO_ADJUSTABLE_RATIO_CELLS } from "./sheet-fact.js";
import { parsePct } from "./shares.js";

export const TEMPLATE_METHODS = ["equal_split", "combat_power", "sheet_formula"];
export const TEMPLATE_METHOD_LABEL = {
  equal_split: "엔빵",
  combat_power: "전투력",
  sheet_formula: "참여·전투력 비율",
};
export const TEMPLATE_METHOD_NOTE = {
  equal_split: "참여한 사람 수로 똑같이 나눠요. 조정할 비율이 없어요.",
  combat_power: "참여한 사람의 마지막 전투력 기록에 비례해 나눠요. 조정할 비율이 없어요.",
  sheet_formula: "참여 몫과 전투력 몫을 아래 비율로 섞어요. 두 비율의 합은 100%예요. 적용하면 보상 등록에서 「참여·전투력 비율」로 만드는 새 초안에 적용돼요.",
};
const TEMPLATE_ROWS = [
  { key: "w1", role: "participation", label: "참여 비율", param: "w_participation" },
  { key: "w2", role: "power", label: "전투력 비율", param: "w_power" },
];

// The method name a person reads. A template sheet_formula is not a sheet formula: it is the participation/power mix.
export function methodLabel(method, origin, fallback = {}) {
  if (origin === "template" && TEMPLATE_METHOD_LABEL[method]) return TEMPLATE_METHOD_LABEL[method];
  return fallback[method] || TEMPLATE_METHOD_LABEL[method] || method;
}

function isDerived(row) {
  return Boolean(row && (row.derived_by || row.derivedBy));
}
function groupOf(row) {
  return row?.group || "weights"; // a row without a group is a weight (v0.1 contract shape)
}
function cellText(row) {
  return row?.source?.cell ? ` (탭 ${row.source.tab_index} · ${row.source.cell})` : "";
}

// Why a sheet row can or cannot be changed on this screen, in plain words.
export function sheetRowWhy(row) {
  if (isDerived(row)) return { editable: false, why: "판매 합계에서 계산돼요. 직접 바꾸지 않아요." };
  if (groupOf(row) === "cut") return { editable: false, why: "뗄 비율은 정책 값이에요. 바꾸는 길은 정책 적용뿐이에요." };
  if (!row?.adjustable) {
    if (row?.pct == null || row?.source?.kind === "formula_literal") {
      return { editable: false, why: "시트 공식 안에 적힌 숫자예요. 입력 칸으로 꺼내기(lift) 전에는 바꿀 수 없어요." };
    }
    return { editable: false, why: "시트 기준 그대로 둬요. 조정 대상이 아니에요." };
  }
  if (groupOf(row) === "factors") return { editable: true, why: `시트 공식이 곱하는 수라 0 이상의 정수로 바꿀 수 있어요${cellText(row)}.` };
  return { editable: true, why: `시트 입력 칸의 비율이라 바꿀 수 있어요${cellText(row)}. 비율끼리 합이 100%여야 해요.` };
}

const TEMPLATE_REASON = {
  off: "작업 서버 연결 설정이 없어 시트 비율을 읽지 않았어요. 기본 방식에서 시작해요.",
  no_policy: "이 길드에는 시트 분배 정책이 없어요. 기본 방식에서 시작해요.",
  no_rows: `${NO_ADJUSTABLE_RATIO_CELLS} 기본 방식에서 시작해요. 이유는 시트 넣기의 접수 작업에서 볼 수 있어요.`,
  template: "지금 적용된 비율은 기본 방식이에요. 같은 방식이나 다른 기본 방식으로 초안을 만들어요.",
};

// ratio: the page's ratio view (store read + applySheetDefault). Returns what the draft form needs.
export function draftStart(ratio) {
  const approved = ratio?.approved || null;
  const sheet = ratio?.sheet_default || null;
  const sheetSource = ratio?.sheetSource || "";
  const serverReason = ratio?.sheetSourceReason || "";
  const sheetPct = (key) => sheet?.ratios?.find((row) => row.key === key)?.pct;

  if (approved && approved.origin === "sheet") {
    const rows = (approved.ratios || []).map((row) => {
      const { editable, why } = sheetRowWhy(row);
      return { key: row.key, label: row.label, group: groupOf(row), pct: row.pct, start: sheetPct(row.key) ?? row.pct ?? 0, editable, why, derived: isDerived(row) };
    });
    return {
      canDraft: true,
      basis: "sheet_approved",
      reason: sheet?.from === "work_server"
        ? "적용된 시트 비율을 고쳐요. 칸의 첫 값은 작업 서버의 시트 기본값이에요."
        : "적용된 시트 비율을 고쳐요. 칸의 첫 값은 시트 기본값(첫 시트 판)이에요.",
      method: approved.method,
      methods: [],
      rows,
    };
  }

  const serverRows = sheet?.from === "work_server" ? sheet.ratios || [] : [];
  const serverEditable = serverRows.some((row) => sheetRowWhy(row).editable);
  if (sheetSource === "work_server" && serverEditable) {
    const rows = serverRows.map((row) => {
      const { editable, why } = sheetRowWhy(row);
      return { key: row.key, label: row.label, group: groupOf(row), pct: row.pct, start: row.pct ?? 0, editable, why, derived: isDerived(row) };
    });
    return {
      canDraft: true,
      basis: "sheet_server",
      reason: "시트에서 읽은 비율로 첫 초안을 만들어요. 칸의 첫 값은 시트 기본값이에요.",
      method: ratio?.sheet_doc?.method || "sheet_formula",
      methods: [],
      rows,
    };
  }

  // A guild whose sheet might hold ratios we could not read: do not let a template quietly replace them.
  if (!approved && sheetSource !== "work_server" && serverReason === "unavailable") {
    return {
      canDraft: false,
      basis: "unknown",
      reason: "작업 서버에 지금 연결하지 못해 시트에 비율이 있는지 알 수 없어요. 잠시 뒤 다시 열어 주세요.",
      method: "",
      methods: [],
      rows: [],
    };
  }

  const current = approved && approved.origin === "template" ? approved : null;
  const splitDefault = ratio?.split_default || null;
  const startMethod = [current?.method, splitDefault?.method].find((m) => TEMPLATE_METHODS.includes(m)) || "equal_split";
  const params = current?.params || splitDefault?.params || {};
  const fromParams = (param) => (typeof params[param] === "number" ? Math.round(params[param] * 100) : null);
  let w1 = fromParams("w_participation");
  let w2 = fromParams("w_power");
  if (w1 == null || w2 == null || w1 + w2 !== 100) [w1, w2] = [50, 50];
  const reasonKey = current ? "template" : sheetSource === "work_server" ? "no_rows" : serverReason === "off" ? "off" : "no_policy";
  return {
    canDraft: true,
    basis: "template",
    reason: TEMPLATE_REASON[reasonKey],
    method: startMethod,
    methods: TEMPLATE_METHODS.map((key) => ({ key, label: TEMPLATE_METHOD_LABEL[key], note: TEMPLATE_METHOD_NOTE[key] })),
    rows: TEMPLATE_ROWS.map((row) => ({
      key: row.key,
      label: row.label,
      group: "weights",
      pct: row.key === "w1" ? w1 : w2,
      start: row.key === "w1" ? w1 : w2,
      editable: true,
      why: "기본 방식의 비율이에요. 「참여·전투력 비율」을 고를 때만 쓰고, 두 칸의 합은 100%예요.",
    })),
  };
}

// The submitted form, read against the start. Returns {ok, method, ratios} or {ok: false, code, total?}.
// form: anything with get(name) (FormData or a Map).
export function readDraftFields(start, form) {
  if (!start?.canDraft) return { ok: false, code: "cannot_draft" };
  const get = (name) => {
    const value = form?.get ? form.get(name) : undefined;
    return value == null ? "" : String(value);
  };
  if (start.basis === "template") {
    const method = get("ratio_method") || start.method;
    if (!TEMPLATE_METHODS.includes(method)) return { ok: false, code: "method_unknown" };
    // 엔빵·전투력 have no ratio: the weight fields on the same form are not sent.
    if (method !== "sheet_formula") return { ok: true, method, ratios: [] };
    const ratios = [];
    for (const row of start.rows) {
      const parsed = parsePct(get(`pct_${row.key}`));
      if (!parsed.ok) return { ok: false, code: "bad_percent" };
      ratios.push({ key: row.key, pct: parsed.pct });
    }
    const total = ratios.reduce((sum, row) => sum + row.pct, 0);
    return total === 100 ? { ok: true, method, ratios } : { ok: false, code: "pct_not_100", total };
  }
  const ratios = [];
  let total = 0;
  let weights = 0;
  for (const row of start.rows) {
    if (!row.editable) continue;
    const text = get(`pct_${row.key}`).trim();
    if (!/^\d{1,6}$/.test(text)) return { ok: false, code: "bad_percent" };
    const pct = Number(text);
    if (row.group === "weights") {
      if (pct > 100) return { ok: false, code: "bad_percent" };
      total += pct;
      weights += 1;
    }
    ratios.push({ key: row.key, pct });
  }
  if (ratios.length === 0) return { ok: false, code: "ratios_missing" };
  if (weights > 0 && total !== 100) return { ok: false, code: "pct_not_100", total };
  return { ok: true, method: null, ratios };
}
