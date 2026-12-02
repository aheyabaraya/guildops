export { contentKindLabel } from "./content-kind.js";

export function stateLabel(state) {
  if (state === "posted") return "반영됨";
  if (state === "pending") return "승인 대기";
  return "계산됨";
}

// 내 현황 참여 줄: face_read raids.state is about the reward's settlement, not the roster.
// posted = in the ledger; calculated = a draft (or approved run) exists and waits for a different approver;
// pending = no settlement run for that record (roster only, or a reward still waiting for its roster).
// Before (QA 2026-11-30) "pending" read "승인 대기" though nothing was waiting for an approver.
export function raidStateLabel(state) {
  if (state === "posted") return { status: "반영됨", text: "반영됨" };
  if (state === "calculated") return { status: "승인 대기", text: "계산됨 · 승인 대기" };
  return { status: "분배 전", text: "분배 전" };
}

// Numbers on screen always carry thousands commas (§4.2, D110): 10500 -> "10,500". Negative numbers use the
// minus sign U+2212 ("−50"), the same width as "+" in tabular figures. Integer strings of any length (postgres
// bigint arrives as a string) are grouped without going through Number, so they never lose digits. A value that
// is not a plain number is shown as given; null, undefined and "" become "—" like figureMinor.
const MINUS = "\u2212";

function numberParts(value) {
  let text;
  if (typeof value === "bigint") text = value.toString();
  else if (typeof value === "number") {
    if (!Number.isFinite(value)) return null;
    text = Number.isInteger(value) && Math.abs(value) >= 1e21 ? BigInt(value).toString() : String(value);
  } else text = String(value).trim().replace(/,/g, "");
  const match = /^([+\-\u2212]?)(\d+)(\.\d+)?$/.exec(text);
  if (!match) return null;
  const whole = match[2].replace(/^0+(?=\d)/, "");
  const fraction = match[3] || "";
  const zero = /^0+$/.test(whole) && !/[1-9]/.test(fraction);
  const negative = !zero && (match[1] === "-" || match[1] === MINUS);
  return { negative, zero, grouped: whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + fraction };
}

export function formatNumber(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number" && !Number.isFinite(value)) return "—";
  const parts = numberParts(value);
  if (!parts) return String(value);
  return `${parts.negative ? MINUS : ""}${parts.grouped}`;
}

// Same as formatNumber with an explicit "+" on positive amounts ("+10,500", "−50", "0"): ledger lines and
// "이번 주 +10,500". Sign and weight carry the meaning; color stays for states only (§4.1).
export function formatSigned(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number" && !Number.isFinite(value)) return "—";
  const parts = numberParts(value);
  if (!parts) return String(value);
  if (parts.zero) return parts.grouped;
  return `${parts.negative ? MINUS : "+"}${parts.grouped}`;
}

export function figureMinor(value) {
  if (value === null || value === undefined) return "—";
  return String(value);
}

export function combatText(combat) {
  if (!combat || combat.value === null || combat.value === undefined) return "아직 연결 전";
  return String(combat.value);
}

// Measured/seen time -> text a person reads. A date ("2026-11-30") stays; a full timestamp
// ("2026-11-30T09:45:26.666563+00:00") becomes KST "2026-11-30 18:45". Anything else is dropped (""),
// so a raw ISO string never reaches the screen (QA 2026-11-30, 내 현황 전투력 줄).
export function formatMeasuredAt(value) {
  const text = typeof value === "string" ? value.trim() : "";
  if (!text) return "";
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return text;
  if (!/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(text)) return "";
  const when = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/.test(text) ? text : `${text.replace(" ", "T")}Z`);
  if (Number.isNaN(when.getTime())) return "";
  const kst = new Date(when.getTime() + 9 * 60 * 60 * 1000).toISOString();
  return `${kst.slice(0, 10)} ${kst.slice(11, 16)}`;
}

export function formatRange(range) {
  if (!range?.start) return "";
  if (range.start === range.end) return range.start;
  return `${range.start} – ${range.end}`;
}

export function attendRate(n, of) {
  return `${Number(n) || 0}/${Number(of) || 0}`;
}

export function chipCount(n, suffix) {
  return `${Number(n) || 0}${suffix}`;
}

export function visibilityLabel(value) {
  if (value === "staff" || value === "운영진") return "운영진";
  return "공개";
}

export function isStaffNote(row) {
  return row?.visibility === "staff" || row?.visibility === "운영진";
}

export function visibleMemoNotes(notes, role) {
  const rows = Array.isArray(notes) ? notes : [];
  if (role === "operator" || role === "approver") return rows;
  return rows.filter((row) => !isStaffNote(row));
}

const MEMO_UNTITLED = "이름 없는 줄";
const MEMO_NO_SOURCE = "출처 없음";
export const MEMO_FOLD_AFTER = 5;

export function memoTitle(value) {
  const text = value == null ? "" : String(value).trim();
  if (!text) return MEMO_UNTITLED;
  if (/^[A-Za-z0-9-]{8,}$/.test(text)) return MEMO_UNTITLED;
  return text;
}

export function memoDate(row) {
  const value = row?.date ?? row?.day ?? "";
  return String(value).trim();
}

export function memoSource(row) {
  const value = row?.source ?? row?.sheet ?? "";
  return String(value).trim();
}

export function memoSourceLabel(row) {
  return memoSource(row) || MEMO_NO_SOURCE;
}

export function memoHeadline(row) {
  const title = memoTitle(row?.title);
  const date = memoDate(row);
  return date ? `${title} · ${date}` : title;
}

export function groupMemoNotes(notes) {
  const rows = Array.isArray(notes) ? notes : [];
  const groups = [];
  const indexByKey = new Map();
  rows.forEach((row, index) => {
    const key = memoSource(row);
    if (!indexByKey.has(key)) {
      indexByKey.set(key, groups.length);
      groups.push({ source: key, label: key || MEMO_NO_SOURCE, items: [] });
    }
    groups[indexByKey.get(key)].items.push({ row, index });
  });
  return groups.map((group) => {
    const ordered = group.items
      .slice()
      .sort((left, right) => {
        const byDate = memoDate(right.row).localeCompare(memoDate(left.row));
        if (byDate !== 0) return byDate;
        return left.index - right.index;
      })
      .map((item) => item.row);
    return {
      source: group.source,
      label: group.label,
      heading: `${group.label} ${ordered.length}`,
      rows: ordered,
      visible: ordered.slice(0, MEMO_FOLD_AFTER),
      folded: ordered.slice(MEMO_FOLD_AFTER),
    };
  });
}

export function noteBody(row) {
  const value = row?.body ?? row?.content ?? row?.text;
  if (value == null) return "";
  return String(value).trim();
}

export function reviewSource(row) {
  const value = row?.source ?? row?.origin ?? row?.ref;
  if (value == null) return "";
  return String(value).trim();
}

export function reviewKindLabel(severity) {
  if (severity === "check") return "확인 필요";
  if (severity === "blocked") return "처리 보류";
  if (severity === "info") return "안내";
  return "";
}

export function reviewBadgeClass(severity) {
  if (severity === "check") return "badge b-wait";
  if (severity === "blocked") return "badge b-warn";
  return "badge b-calc";
}
