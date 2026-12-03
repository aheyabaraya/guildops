import { splitEqual, splitByPower, splitWeightedPools, splitSheetFormula } from "../../lib/data/splits.js";
import { amountsByRatio, METHOD_LABEL } from "../../lib/ratio/shares.js";
import { TEMPLATE_METHOD_LABEL, TEMPLATE_METHODS, methodLabel } from "../../lib/ratio/draft.js";

const JONG_NONE = 0;
const JONG_RIEUL = 8;
const CARD_NOTE = {
  equal_split: "참여한 사람 수로 똑같이",
  combat_power: "마지막 전투력에 비례",
  sheet_formula: "두 몫을 섞어요",
  sheet: "시트가 정한 공식",
};

function lastHangulJong(word) {
  const last = String(word || "").slice(-1);
  const code = last.codePointAt(0);
  if (code == null || code < 0xac00 || code > 0xd7a3) return null;
  return (code - 0xac00) % 28;
}

export function particleRo(word) {
  const jong = lastHangulJong(word);
  if (jong === JONG_NONE || jong === JONG_RIEUL || jong == null) return "로";
  return "으로";
}

export function withRo(word) {
  return `${word}${particleRo(word)}`;
}

export function methodSentence(label) {
  return `이 길드는 ${withRo(label)} 나눠요`;
}

export function currentMethod(ratio) {
  const approved = ratio?.approved || null;
  if (approved?.origin === "sheet") {
    return { key: "sheet", label: METHOD_LABEL.sheet_formula || "시트 공식" };
  }
  if (approved?.origin === "template") {
    const method = approved.method;
    const key = method === "custom" ? "custom" : TEMPLATE_METHODS.includes(method) ? method : "custom";
    return { key, label: methodLabel(method, "template", METHOD_LABEL) };
  }
  const fallback = ratio?.split_default?.method;
  const key = TEMPLATE_METHODS.includes(fallback) ? fallback : "equal_split";
  return { key, label: methodLabel(key, "template", METHOD_LABEL) };
}

export function methodCards(start, current) {
  if (start?.basis === "template") {
    const chosen = start.method || current?.key;
    return [
      { key: "equal_split", label: TEMPLATE_METHOD_LABEL.equal_split, note: CARD_NOTE.equal_split, value: "equal_split" },
      { key: "combat_power", label: TEMPLATE_METHOD_LABEL.combat_power, note: CARD_NOTE.combat_power, value: "combat_power" },
      { key: "sheet_formula", label: TEMPLATE_METHOD_LABEL.sheet_formula, note: CARD_NOTE.sheet_formula, value: "sheet_formula" },
    ].map((card) => ({ ...card, chosen: card.key === chosen }));
  }
  if (start?.basis === "sheet_approved" || start?.basis === "sheet_server") {
    return [{ key: "sheet", label: "시트 공식", note: CARD_NOTE.sheet, chosen: true }];
  }
  return [];
}

export function previewPeople(rows, { member } = {}) {
  const list = Array.isArray(rows) ? rows : [];
  const attendees = list.filter((row) => Number(row?.attend_n) > 0);
  let basis;
  let source;
  if (attendees.length) {
    basis = "period";
    source = attendees;
  } else if (list.length) {
    basis = "roster";
    source = list;
  } else {
    return { people: [], basis: "none" };
  }
  const people = source.map((row, i) => {
    const n = i + 1;
    const power = row.power ?? null;
    const participation = row.attend_n;
    if (member) {
      return { key: `p-${n}`, label: `참여자 ${n}`, power, participation };
    }
    return {
      key: row.character_id || `p-${n}`,
      label: row.name || `참여자 ${n}`,
      power,
      participation,
    };
  });
  return { people, basis };
}

function weightRole(row) {
  if (row?.role === "participation" || row?.role === "power") return row.role;
  const label = String(row?.label || "");
  if (/전투력/.test(label)) return "power";
  if (/참여/.test(label)) return "participation";
  if (row?.key === "w1") return "participation";
  if (row?.key === "w2") return "power";
  return "";
}

function asPairRow(row) {
  return { key: row.key, label: row.label, value: Number(row.start) || 0, role: weightRole(row) };
}

export function weightPair(start) {
  const rows = (start?.rows || []).filter((row) => row.editable && (row.group || "weights") === "weights");
  if (rows.length !== 2) return null;
  const roles = rows.map(weightRole);
  if (roles.includes("participation") && roles.includes("power")) {
    return {
      a: asPairRow(rows[roles.indexOf("participation")]),
      b: asPairRow(rows[roles.indexOf("power")]),
    };
  }
  return { a: asPairRow(rows[0]), b: asPairRow(rows[1]) };
}

function isIntPct(value) {
  return Number.isInteger(value);
}

// Approved board weights for a read-only preview (approver/member, or the operator with no start).
// group missing is a weight (v0.1). Roles must be present: this does not guess from keys.
export function approvedPair(approved) {
  const rows = (approved?.ratios || []).filter((row) => (row.group || "weights") === "weights" && isIntPct(row.pct));
  const a = rows.find((row) => row.role === "participation");
  const b = rows.find((row) => row.role === "power");
  if (!a || !b) return null;
  return {
    a: { key: a.key, label: a.label, value: a.pct, role: "participation" },
    b: { key: b.key, label: b.label, value: b.pct, role: "power" },
  };
}

export function rowName(row) {
  return row?.label || (row?.pct == null ? "시트 공식 안의 숫자" : row.key);
}

function failOf(err) {
  const code = String(err?.message || err || "error");
  if (code === "missing_power") {
    return { ok: false, code, text: "전투력 기록이 없는 사람이 있어요. 0으로 치지 않고 이 방식으로는 나누지 않아요." };
  }
  if (code === "participants_required" || code === "n_required") {
    return { ok: false, code, text: "미리 볼 참여자가 없어요." };
  }
  return { ok: false, code, text: "이 값으로는 미리 볼 수 없어요." };
}

function peopleResult(people, shares, remainder) {
  return {
    ok: true,
    kind: "people",
    rows: people.map((person, i) => ({ key: person.key, label: person.label, amount: shares[i].toString() })),
    residue: remainder.toString(),
  };
}

function pairIsMix(pair) {
  return Boolean(pair && pair.a?.role === "participation" && pair.b?.role === "power");
}

function overlayPair(sheetRows, pair) {
  return (Array.isArray(sheetRows) ? sheetRows : []).map((row) => {
    if (pair && row.key === pair.a.key) return { ...row, pct: pair.a.value };
    if (pair && row.key === pair.b.key) return { ...row, pct: pair.b.value };
    return row;
  });
}

export function previewSplit({ method, budget, people, pair, sheetRows }) {
  const text = String(budget ?? "").trim();
  if (!/^\d{1,12}$/.test(text)) {
    return { ok: false, code: "bad_budget", text: "0 이상의 정수로 적어 주세요." };
  }
  if (!Array.isArray(people) || people.length === 0) {
    return { ok: false, code: "n_required", text: "미리 볼 참여자가 없어요." };
  }
  try {
    if (method === "equal_split") {
      const out = splitEqual(text, people.length);
      return peopleResult(people, out.shares, out.remainder);
    }
    if (method === "combat_power") {
      const out = splitByPower(text, people.map((person) => person.power));
      return peopleResult(people, out.shares, out.remainder);
    }
    if (method === "sheet_formula") {
      if (!pair) return { ok: false, code: "formula_unresolved", text: "이 값으로는 미리 볼 수 없어요." };
      const out = splitWeightedPools(text, pair.a.value, pair.b.value, people.map((person) => person.power));
      return peopleResult(people, out.shares, out.remainder);
    }
    if (method === "sheet") {
      if (pairIsMix(pair)) {
        const out = splitSheetFormula(
          text,
          { w_participation: pair.a.value / 100, w_power: pair.b.value / 100 },
          people.map((person) => ({ participation: person.participation, power: person.power })),
        );
        return peopleResult(people, out.shares, out.remainder);
      }
      const rows = overlayPair(sheetRows, pair).filter((row) => row.pct != null);
      const out = amountsByRatio(text, rows);
      return { ok: true, kind: "pools", rows: out.rows, residue: out.residue };
    }
    return { ok: false, code: "method_unknown", text: "이 값으로는 미리 볼 수 없어요." };
  } catch (err) {
    return failOf(err);
  }
}

export function foldRows(rows, limit = 5) {
  const list = Array.isArray(rows) ? rows : [];
  return { shown: list.slice(0, limit), rest: list.slice(limit) };
}

export function moneyText(minor) {
  return Number(String(minor)).toLocaleString("ko-KR");
}

export function previewHead({ budget, people, basis }) {
  if (basis === "none") return "미리 볼 사람이 없어요";
  if (basis === "roster") return `이 기간 참여 기록이 없어 명단 ${people.length}명으로 보여요`;
  return `보상 ${moneyText(budget)} · 참여 ${people.length}명`;
}
