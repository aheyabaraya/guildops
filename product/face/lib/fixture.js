import { reasonSentence } from "./record/engine-reasons.js";
// Display fixture for the local Next face. Strings are synthetic.
// This module does not divide money. Amounts are posted values only.

export const ZEUS = "g-zeus";

export const MEMBER = {
  name: "synthetic-alpha",
  share: "33",
  bank: "120",
  attendance: "2",
  bids: "1",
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
  { id: "c-alpha", name: "synthetic-alpha", attend: "미체크", klass: "궁수", combat: COMBAT, rate: "4/7" },
  { id: "c-bravo", name: "synthetic-bravo", attend: "참석", klass: "기사", combat: COMBAT, rate: "7/7" },
  { id: "c-charlie", name: "synthetic-charlie", attend: "참석", klass: "마법사", combat: COMBAT, rate: "5/7" },
];

export const HISTORY = [
  {
    event: "일 침공",
    date: "2026-11-23",
    roster: ["c-alpha", "c-bravo", "c-charlie"],
    share: "33",
    attend: "참석",
    status: "반영됨",
    posted: true,
  },
  {
    event: "목 공성",
    kind: "siege",
    date: "2026-11-20",
    roster: ["c-bravo", "c-charlie"],
    share: "—",
    attend: "미체크",
    status: "계산됨",
    posted: false,
  },
  {
    event: "월 침공",
    date: "2026-11-17",
    roster: ["c-alpha", "c-bravo"],
    share: "—",
    attend: "참석",
    status: "승인 대기",
    posted: false,
  },
  {
    event: "10월 침공",
    date: "2026-10-26",
    roster: ["c-alpha", "c-charlie"],
    share: "—",
    attend: "참석",
    status: "반영됨",
    posted: false,
  },
];

export const BANK_LINES = [
  { label: "일 침공 몫", value: "+33", date: "2026-11-23", posted: true },
];

export const SPLITS = [
  { event: "일 침공", date: "2026-11-23", status: "반영됨", amount: "33" },
  { event: "목 공성", kind: "siege", date: "2026-11-20", status: "계산됨", amount: "—" },
  { event: "월 침공", date: "2026-11-17", status: "승인 대기", amount: "—" },
];

export const ITEMS = [{ name: "합성 반지", state: "open", note: "진행 중" }];

export const MEMOS = [
  { title: "연합 규칙", visibility: "공개", day: "2026-11-23", sheet: "합성 일정" },
  { title: "보스 탈것 현황", visibility: "공개", day: "2026-11-22", sheet: "합성 일정" },
  { title: "운영 메모장", visibility: "운영진", day: "2026-11-21", sheet: "합성 운영" },
  { title: "11.24 점검", visibility: "공개", day: "2026-11-20", sheet: "합성 일정" },
  { title: "13:20 시작", visibility: "공개", day: "2026-11-19", sheet: "합성 일정" },
  { title: "이름 3", visibility: "공개", day: "2026-11-18", sheet: "합성 일정" },
  { title: "주간 안내", visibility: "공개", day: "2026-11-17", sheet: "합성 일정" },
  { title: "월요일 메모", visibility: "공개", day: "2026-11-16", sheet: "합성 일정" },
  { title: "synmemo01", visibility: "공개", day: "2026-11-15", sheet: "합성 기타" },
  { title: "날짜 없는 줄", visibility: "공개", day: "", sheet: "" },
];

export const SOURCE_SHEETS = ["합성 명단", "합성 참여", "합성 은행"];

export const REVIEWS = [
  "가중 문구와 입력 칸이 달라요. 계산은 입력 칸을 따라요.",
  "등급·세율·수식·기초잔액 칸은 아직 없어요.",
];

export const NOTICES = {
  "withdraw-requested": "출금을 요청했어요. 총무가 게임 안에서 준 뒤 처리해요.",
  "withdraw-cancelled": "출금 요청을 취소했어요.",
  "withdraw-processed": "출금을 처리했어요. 다른 승인자가 확인하기 전에는 미확인으로 보여요.",
  "withdraw-rejected": "출금 요청을 거절했어요.",
  "withdraw-confirmed": "출금 처리를 확인했어요.",
  "insufficient-balance": "잔액보다 많이 요청할 수 없어요.",
  "amount-invalid": "금액은 1 이상의 정수로 적어 주세요.",
  "reason-required": "거절 이유를 적어 주세요.",
  "not-open": "이미 처리됐거나 열려 있지 않은 요청이에요.",
  "same-person": "처리한 사람은 확인할 수 없어요.",
  "delivered": "아이템을 전달했어요.",
  "delivery-undone": "전달 표시를 되돌렸어요.",
  "delivery-confirmed": "아이템 전달을 확인했어요.",
  "task-not-ready": "아직 마감되지 않았거나 낙찰자가 없는 경매예요.",
  "opening-posted": "시작 잔액을 원장에 넣었어요.",
  "opening-rejected": "시작 잔액 제안을 거절했어요.",
  "opening-exists": "시작 잔액은 한 번만 넣을 수 있어요.",
  "roster-saved": "명단을 기록했어요. 보상이 없어서 분배 초안은 만들지 않았어요.",
  "roster-updated": "명단을 고쳤어요. 승인 전 분배 초안은 같은 방식으로 다시 계산했어요.",
  "roster-updated-nodraft": "명단을 고쳤어요. 이 기록에는 분배 초안이 없어요.",
  "roster-drafted": "명단을 저장하고 적어 둔 보상으로 분배 초안을 만들었어요. 명단을 확정하면 다른 승인자의 반영 대기에 올라가요.",
  "roster-awaits-people": "보상이 적힌 기록이에요. 참석자를 저장해 분배 초안을 만든 뒤에 확정해요.",
  "roster-missing-power": "전투력이 없는 사람이 있어 명단을 바꾸지 않았어요. 전투력을 먼저 올려요.",
  "reward-awaits-roster": "보상을 적었어요. 참석자가 없어 아직 계산하지 않았어요. 이 기록의 명단을 저장하면 분배 초안이 만들어져요. 은행에 넣지 않아요.",
  "ratio-missing-power": "참석자 중 전투력 기록이 없는 사람이 있어 참여·전투력 비율 초안을 만들지 않았어요. 0으로 치지 않아요. 보상은 이 기록에 남아 있어요. 전투력 올리기에서 넣은 뒤 명단 기록에서 이 기록의 명단을 다시 저장하면 초안이 만들어져요. 은행에 넣지 않아요.",
  "roster-ratio-missing-power": "명단을 저장했어요. 전투력 기록이 없는 참석자가 있어 참여·전투력 비율 초안은 만들지 않았어요(0으로 치지 않아요). 전투력을 넣은 뒤 명단을 다시 저장하면 초안이 만들어져요. 그 전에는 명단을 확정할 수 없어요.",
  "ratio-not-approved": "승인된 참여·전투력 비율이 없어 그 방식으로 나누지 못해요. 길드관리 › 분배 비율에서 승인된 비율을 확인해요. 아무것도 저장하지 않았어요.",
  "reward-needs-roster": "참석자가 없어 분배 초안을 만들지 않았어요. 비율·시트 공식 분배는 참석자를 골라 다시 적어요. 은행에 넣지 않아요.",
  "roster-updated-custom": "명단을 고쳤어요. 비율 분배 초안은 비율을 다시 적어야 해서 지웠어요.",
  "roster-confirmed": "명단을 확정했어요. 확정한 명단은 고치지 않아요.",
  "roster-locked": "확정한 명단은 고칠 수 없어요.",
  "roster-not-confirmed": "명단을 확정하기 전에는 승인할 수 없어요.",
  "candidate-added": "신규 인원 후보로 올렸어요. 총무가 승인하면 명단에 들어가요.",
  "candidate-member": "같은 이름이 이미 명단에 있어요.",
  "candidate-approved": "신규 인원을 길드 명단에 넣었어요. 기록의 참석 명단은 그대로예요. 참석했다면 그 기록에서 체크하고 저장해요.",
  "candidate-approved-event": "신규 인원을 길드 명단과 그 기록의 참석 명단에 넣었어요.",
  "candidate-rejected": "신규 인원 후보를 뺐어요.",
  "candidate-excluded": "이 이름을 제외했어요. 다음 시트 업로드에서도 다시 후보로 올리지 않아요. 제외한 이름에서 다시 후보로 돌릴 수 있어요.",
  "candidate-restored": "제외한 이름을 다시 후보로 올렸어요. 총무가 추가해야 명단에 들어가요.",
  "candidate-pending": "같은 이름이 이미 후보로 올라와 있어요.",
  "member-linked": "구성원을 캐릭터와 연결했어요. 그 구성원은 이제 내 현황·은행에서 자기 몫을 봐요.",
  "member-unlinked": "연결을 끊었어요. 그 구성원은 다시 연결할 때까지 자기 몫을 보지 못해요. 캐릭터의 기록은 그대로예요.",
  "member-unlink-confirm": "연결을 끊으려면 확인 칸을 체크해요. 아무것도 바꾸지 않았어요.",
  "member-link-pick": "구성원과 캐릭터를 하나씩 골라 주세요. 아무것도 바꾸지 않았어요.",
  "member-link-taken": "이 캐릭터는 이미 다른 사람과 연결돼 있어요. 아무것도 바꾸지 않았어요.",
  "member-link-has": "이 구성원은 이미 캐릭터와 연결돼 있어요. 먼저 연결을 끊어요. 아무것도 바꾸지 않았어요.",
  "member-link-missing": "이 길드의 구성원이나 명단 캐릭터가 아니에요. 화면을 새로 고쳐 다시 골라요. 아무것도 바꾸지 않았어요.",
  "member-link-unowned": "이 캐릭터는 이미 연결이 없어요. 아무것도 바꾸지 않았어요.",
  "candidates-approved-all": "시트에서 읽은 이름을 모두 명단에 넣었어요. 시트의 전투력도 같이 붙였어요.",
  "candidates-none": "명단에 넣을 시트 이름이 없어요.",
  same: "초안을 만든 사람은 승인할 수 없어요. 상태는 초안이에요.",
  held: "초안은 그대로예요. 원장에는 넣지 않아요. 게시는 은행 반영이 아니에요.",
  "sheet-closed": "이 면은 시트를 열지 않아요. 변환은 로컬 적재가 해요.",
  "unknown-workbook": "이 파일은 세 길드 시트 이름이 아니에요. 경로는 다시 보여 주지 않아요.",
  "convert-failed": "시트를 옮기지 못했어요. 경로와 이름은 화면에 남기지 않아요. 원장에는 넣지 않아요.",
  "draft-held": "참석은 시스템에 남아요. 총무는 초안을 만들지 않아요. 은행에 넣지 않아요.",
  "draft-preview": "계산됨 · 승인 전. 은행에 넣지 않아요.",
  "calc-unresolved": "시트 계산과 맞지 않아 초안을 만들지 않았어요. 참석은 남아요. 은행에 넣지 않아요.",
  "engine-needed": "시트 공식 분배는 계산 엔진에서 해요. 작업 서버가 연결돼야 초안을 만들 수 있어요. 참석은 남아요. 은행에 넣지 않아요.",
  "rejected": "초안을 반려했어요. 은행에 넣지 않아요.",
  "rejected-restored": "초안을 반려하고 계산 기록을 되돌렸어요. 은행에 넣지 않아요.",
  "reject-calc-unresolved": "계산 기록을 되돌리지 못해 반려하지 않았어요. 초안은 그대로예요.",
  "roster-calc-unresolved": "계산 초안이 있어 명단을 바꾸지 않았어요. 계산이 새 명단을 받지 못해요. 초안은 그대로예요.",
  posted: "은행에 반영했어요.",
  "auction-opened": "입찰을 열었어요.",
  "auction-repeat": "방금 연 같은 경매가 있어 새로 열지 않았어요. 아래 카드가 그 경매예요.",
  "auction-closed": "경매를 마감했어요.",
  "auction-extended": "마감을 늦췄어요.",
  "auction-photo": "경매에 사진을 붙였어요.",
  "auction-result-cancelled": "낙찰을 정정했어요.",
  "bid-placed": "입찰을 넣었어요.",
  "bid-withdrawn": "입찰을 철회했어요.",
  "withdraw-repeat": "방금 같은 출금 요청을 받았어요. 새로 만들지 않았어요.",
  "reward-repeat": "방금 같은 보상을 적었어요. 다시 만들지 않았어요.",
  "ratio-drafted": "분배 비율 초안을 저장했어요. 「적용해요」를 누르면 계산에 적용돼요.",
  "ratio-approved": "분배 비율을 적용했어요.",
  "ratio-applied": "분배 비율을 적용했어요.",
  "screenshot-saved": "확인한 줄만 남겼어요. 사진은 저장하지 않아요.",
  "power-saved": "전투력 스냅샷을 남겼어요. 이전 값은 그대로 있어요.",
};

export function noticeText(code, loaded, records) {
  if (typeof code === "string" && code.startsWith("calc-")) return reasonSentence(code.slice(5));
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
  if (row.posted) {
    return `${row.event}은 ${row.attend}이고 상태는 반영됨이에요. 게시는 은행 반영이 아니에요.`;
  }
  return `${row.event}은 ${row.attend}이고 상태는 ${row.status}예요. 몫은 없어요.`;
}

export function replyText(code, event) {
  if (code === "refuse-approve") return "승인하지 않아요.";
  if (code === "refuse-ledger") return "원장을 바꾸지 않아요.";
  if (code === "refuse-merge") return "신원을 합치지 않아요.";
  if (code === "slots") {
    const fact = rowFact(event);
    const base = `이번 주 게시된 내 몫은 ${MEMBER.share}이에요. 목 공성은 미체크라 반영 전이어요. 전투력은 ${COMBAT}이에요.`;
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

export function badgeClass(status) {
  if (status === "반영됨") return "badge b-ok";
  if (status === "승인 대기") return "badge b-wait";
  return "badge b-calc";
}
