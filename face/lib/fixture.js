// Plan 10 display fixture. Strings come from the paper mock in
// sources/references/ux-select.html. This module does not divide money.
// Plan 11 replaces it with dashboard_view JSON.

export const ZEUS = "g-zeus";

export const WEEK = {
  start: "2026-11-17",
  end: "2026-11-23",
  short: "11/17–11/23",
};

export const MEMBER = {
  share: "33",
  bank: "120",
  attendance: "2",
};

export const COMBAT = "아직 연결 전";

export const DRAFT_SALE = "100";

export const CREATOR = "u-zeus-op";

export const ACTOR = {
  member: "u-zeus-mem",
  operator: "u-zeus-op",
  approver: "u-zeus-ap",
};

export const ROLE_LABEL = {
  member: "구성원",
  operator: "총무",
  approver: "승인자",
};

export const ENTER_LABEL = {
  member: "구성원으로 들어가요",
  operator: "총무로 들어가요",
  approver: "승인자로 들어가요",
};

export const ROLES = ["member", "operator", "approver"];

export const GAMES = [
  { id: "g-zeus", label: "제우스" },
  { id: "g-lords", label: "로드나인" },
  { id: "g-hit", label: "히트2" },
];

export const ROSTER = [
  { id: "c-alpha", name: "synthetic-alpha", attend: "미체크" },
  { id: "c-bravo", name: "synthetic-bravo", attend: "참석" },
  { id: "c-charlie", name: "synthetic-charlie", attend: "참석" },
];

export const HISTORY = [
  { event: "월 침공", share: "33", attend: "참석", status: "게시", month: "11월", day: "17", tone: "plus" },
  { event: "목 침공", share: "—", attend: "미체크", status: "미반영", month: "11월", day: "20", tone: "muted" },
];

export const BANK_LINES = [
  { label: "내 은행", value: MEMBER.bank },
  { label: "월 침공 몫", value: MEMBER.share },
];

export const REVIEWS = [
  "가중 문구와 입력 칸이 달라요. 계산은 입력 칸을 따라요.",
  "등급·세율·수식·기초잔액 칸은 아직 없어요.",
];

export const NOTICES = {
  same: "초안을 만든 사람은 승인할 수 없습니다. 상태는 초안이에요.",
  held: "초안은 그대로예요. 원장에는 넣지 않아요. 게시는 은행 반영이 아니에요.",
  "sheet-closed": "이 면은 시트를 열지 않아요. 변환은 로컬 적재가 해요.",
  "unknown-workbook": "이 파일은 세 길드 시트 이름이 아니에요. 경로는 다시 보여 주지 않아요.",
  "convert-failed": "시트를 옮기지 못했어요. 경로와 이름은 화면에 남기지 않아요. 원장에는 넣지 않아요.",
  "draft-held": "참석은 시스템에 남아요. 총무는 초안을 만들지 않아요. 은행에 넣지 않아요.",
};

export function noticeText(code, loaded, records) {
  if (code === "converted") {
    const sheets = /^\d+$/.test(String(loaded || "")) ? String(loaded) : "0";
    const rows = /^\d+$/.test(String(records || "")) ? String(records) : "0";
    return `시트를 이 시스템으로 옮겼어요. 원본 시트 ${sheets}장, 기록 ${rows}건이에요. 원장에는 넣지 않아요. 이 화면의 이름은 아직 합성이에요.`;
  }
  return NOTICES[code] || "";
}

export function rowFact(event) {
  const row = HISTORY.find((item) => item.event === event);
  if (!row) return "";
  if (row.status === "게시") {
    return `${row.event}은 ${row.attend}이고 상태는 게시예요. 게시는 은행 반영이 아니에요.`;
  }
  return `${row.event}은 ${row.attend}이고 상태는 ${row.status}예요. 몫은 없어요.`;
}

export function replyText(code, event) {
  if (code === "refuse-approve") return "승인하지 않아요.";
  if (code === "refuse-ledger") return "원장을 바꾸지 않아요.";
  if (code === "refuse-merge") return "신원을 합치지 않아요.";
  if (code === "slots") {
    const fact = rowFact(event);
    const base = `이번 주 게시된 내 몫은 ${MEMBER.share}이에요. 목 침공은 미체크라 반영 전이어요. 전투력은 ${COMBAT}이에요.`;
    return fact ? `${fact} ${base}` : base;
  }
  return "";
}

export function replyCode(question) {
  const text = question || "";
  if (text.includes("승인")) return "refuse-approve";
  if (text.includes("원장")) return "refuse-ledger";
  if (text.includes("병합") || text.includes("합치")) return "refuse-merge";
  return "slots";
}

export function one(value) {
  if (Array.isArray(value)) return value[0] || "";
  return value || "";
}

export function faceHref(guild, role, tab) {
  const params = new URLSearchParams({ role });
  if (tab) params.set("tab", tab);
  return `/g/${guild}?${params.toString()}`;
}
