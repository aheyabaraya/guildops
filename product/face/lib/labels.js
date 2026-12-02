// The one place raw enum values become Korean words for people (QA 2026-11-30: credit, withdrawal, lost
// showed on member screens). A view never prints a stored enum value; it asks one of these.
// A value that is not in the map and looks like an enum id (ascii letters, digits, _ or -) reads "기타",
// so a new database value can not leak English into a Korean screen. Text that is already words passes through.

export const LEDGER_KIND_LABEL = {
  credit: "분배",
  remainder: "길드 잔여",
  adjustment: "정정",
  withdrawal: "출금",
  opening: "시작 잔액",
  payment: "지급",
  auction_payment: "경매 낙찰가",
  auction_refund: "경매 취소 환불",
};

export const ITEM_STATUS_LABEL = {
  open: "진행 중",
  sealed: "진행 중",
  won: "낙찰",
  lost: "낙찰 못 했어요",
  drawn_lost: "추첨에서 떨어졌어요",
  no_sale: "미거래",
  cancelled: "취소됨",
  closed: "마감",
};

export const ROSTER_PROPOSAL_LABEL = {
  proposed: "후보",
  accepted: "명단에 넣었어요",
  rejected: "넣지 않았어요",
};

const OTHER = "기타";
const ENUM_ID = /^[A-Za-z][A-Za-z0-9_-]*$/;

export function looksLikeEnum(value) {
  return typeof value === "string" && ENUM_ID.test(value.trim());
}

export function enumLabel(map, value) {
  if (value === null || value === undefined) return OTHER;
  const key = String(value).trim();
  if (Object.prototype.hasOwnProperty.call(map, key)) return map[key];
  return looksLikeEnum(key) ? OTHER : key || OTHER;
}

export const ledgerKindLabel = (value) => enumLabel(LEDGER_KIND_LABEL, value);
export const itemStatusLabel = (value) => enumLabel(ITEM_STATUS_LABEL, value);
export const rosterProposalLabel = (value) => enumLabel(ROSTER_PROPOSAL_LABEL, value);

// A character's name for people and for assistive tech. An id (UUID) is never a name:
// QA 2026-11-30 heard the roster checkboxes read as "dddddddd-0001-…".
const UUID_LIKE = /^[0-9a-f]{8}-[0-9a-f]{4}-/i;
export const UNNAMED_CHARACTER = "이름 없는 캐릭터";

export function personLabel(person) {
  const name = person && typeof person === "object" ? person.name : person;
  const text = name === null || name === undefined ? "" : String(name).trim();
  if (!text || UUID_LIKE.test(text)) return UNNAMED_CHARACTER;
  return text;
}
