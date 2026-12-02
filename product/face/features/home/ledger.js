// 내 현황 (P0-4, D110): one list of this period's money lines, and what each line says when it is opened.
// Pure: no I/O. The screen does not make amounts. Every figure here is a posted value from face_read (my share, my
// ledger line, the run's budget, the event's head count). The division shown on an 엔빵 line is only drawn when the
// posted share is exactly what the posted budget and head count give; otherwise the screen lists the parts and does
// not claim a formula.

import { ledgerKindLabel, looksLikeEnum } from "../../lib/labels.js";
import { METHOD_LABEL } from "../../lib/ratio/shares.js";

// TODO(P0-1, PR #121): switch to lib/display.js formatNumber / formatSigned once they are on main. Same output:
// "10,500", "+10,500", "−50" (U+2212), "0".
const MINUS = "\u2212";

export function won(value) {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value);
  return n < 0 ? `${MINUS}${Math.abs(n).toLocaleString("ko-KR")}` : n.toLocaleString("ko-KR");
}

export function signedWon(value) {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  if (n === 0) return "0";
  return n > 0 ? `+${won(n)}` : won(n);
}

const STATES = new Set(["posted", "calculated", "pending"]);

function list(value) {
  return Array.isArray(value) ? value : [];
}

function int(value) {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

// The run behind one of my events: the bank 정산 내역 row with the same day and boss. Only one match counts; two
// runs on the same day and boss leave the line without a formula rather than pick one.
function runFor(raid, runs) {
  const same = runs.filter(
    (run) => String(run?.date || "") === String(raid.date || "") && String(run?.label || "") === String(raid.boss || ""),
  );
  const posted = same.filter((run) => run?.state === "posted");
  if (posted.length === 1) return posted[0];
  if (!posted.length && same.length === 1) return same[0];
  return null;
}

function methodName(run) {
  if (!run) return "";
  if (run.method_label) return String(run.method_label);
  const method = run.method === null || run.method === undefined ? "" : String(run.method);
  return METHOD_LABEL[method] || "";
}

// What an opened share line says. `formula` only when the posted parts agree with an even split.
export function shareDetail({ share, budget, attendees, method, posted }) {
  const parts = [];
  const n = int(attendees);
  const total = int(budget);
  const mine = int(share);
  const even = method === "엔빵";
  let formula = "";
  let remainder = null;
  if (posted && even && total !== null && n && mine !== null && Math.floor(total / n) === mine) {
    formula = `${won(total)} ÷ ${n}명 = ${won(mine)}`;
    const left = total - mine * n;
    if (left > 0) remainder = left;
  }
  if (!formula) {
    if (total !== null) parts.push(`보상 ${won(total)}`);
    if (method) parts.push(`방식 ${method}`);
    if (posted && mine !== null) parts.push(`내 몫 ${won(mine)}`);
  }
  return {
    formula,
    remainder,
    parts,
    attendees: n,
    approval: posted ? "승인자가 승인한 뒤 은행에 반영됐어요" : "",
  };
}

// One list, newest first: my events (반영됨 with my share, or 계산됨 · 승인 전 / 분배 전 with no amount) and my other
// ledger lines. A ledger credit that is the posted share of a listed event is not listed twice.
export function homeLedger(data) {
  const raids = list(data?.raids);
  const bankLines = list(data?.bank_lines);
  const basis = data?.line_basis || {};
  const heads = new Map(list(basis.events).map((row) => [String(row?.event_id || ""), int(row?.attendees)]));
  const runs = list(basis.runs);

  const lines = [];
  const credits = bankLines
    .map((row, index) => ({ row, index, used: false }))
    .filter(({ row }) => Number(row?.amount_minor) > 0 && (row?.label === "credit" || !looksLikeEnum(String(row?.label || ""))));

  for (const raid of raids) {
    if (!raid?.attended) continue;
    const state = STATES.has(raid.state) ? raid.state : "pending";
    const posted = state === "posted" && raid.share_minor !== null && raid.share_minor !== undefined;
    if (posted) {
      const hit = credits.find((item) => !item.used && Number(item.row.amount_minor) === Number(raid.share_minor));
      if (hit) hit.used = true;
    }
    const run = runFor(raid, runs);
    const method = methodName(run);
    lines.push({
      key: `event-${raid.event_id}`,
      date: String(raid.date || ""),
      title: String(raid.boss || "이름 없는 기록"),
      state,
      amount: posted ? Number(raid.share_minor) : null,
      detail: shareDetail({
        share: posted ? raid.share_minor : null,
        budget: posted ? run?.amount_minor : null,
        attendees: heads.get(String(raid.event_id || "")) ?? null,
        method,
        posted,
      }),
    });
  }

  const usedIndex = new Set(credits.filter((item) => item.used).map((item) => item.index));
  bankLines.forEach((row, index) => {
    if (usedIndex.has(index)) return;
    const label = String(row?.label || "");
    lines.push({
      key: `bank-${index}`,
      date: String(row?.date || ""),
      title: ledgerKindLabel(label),
      state: "posted",
      amount: int(row?.amount_minor),
      detail: null,
    });
  });

  return lines
    .map((line, order) => ({ line, order }))
    .sort((a, b) => (a.line.date === b.line.date ? a.order - b.order : a.line.date < b.line.date ? 1 : -1))
    .map(({ line }) => line);
}

// The secondary line under the balance. The period's share is said only when it differs from the balance, so one
// figure is never shown twice (D110 §3.1).
export function balanceNote(balance, share) {
  const b = int(balance);
  const s = int(share);
  if (s === null) return "";
  if (b !== null && s === b) return s > 0 ? "모두 이 기간에 들어온 몫이에요" : "";
  if (s === 0) return "이 기간에 들어온 몫은 없어요";
  return `이 기간 ${signedWon(s)}`;
}
