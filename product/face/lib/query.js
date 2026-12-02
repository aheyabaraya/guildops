import { one } from "./fixture.js";

export const PERIODS = {
  "1d": {
    key: "1d",
    label: "1일",
    start: "2026-11-23",
    end: "2026-11-23",
    range: "2026-11-23",
  },
  "7d": {
    key: "7d",
    label: "7일",
    start: "2026-11-17",
    end: "2026-11-23",
    range: "2026-11-17 – 2026-11-23",
  },
  "30d": {
    key: "30d",
    label: "1달",
    start: "2026-10-25",
    end: "2026-11-23",
    range: "2026-10-25 – 2026-11-23",
  },
};

export const AREAS = {
  home: { label: "내 현황", short: "내 현황", roles: ["member", "operator", "approver"] },
  guild: { label: "길드관리", short: "길드", roles: ["member", "operator", "approver"] },
  bank: { label: "은행관리", short: "은행", roles: ["member", "operator", "approver"] },
  memo: { label: "기타메모", short: "메모", roles: ["member", "operator", "approver"] },
  raid: { label: "보상 등록", roles: ["operator"] },
  tasks: { label: "처리함", roles: ["operator"] },
  // D100 (min 2026-12-02 "승인자라는 건 제외합니다"): only the operator puts sheets in. The approver keeps the read-only
  // areas; ?area=intake sends the approver home.
  intake: { label: "시트 넣기", roles: ["operator"] },
  rules: { label: "길드 규칙", roles: ["operator"] },
  power: { label: "전투력 올리기", roles: ["operator"] },
  bid: { label: "입찰", roles: ["member", "operator", "approver"] },
  approve: { label: "반영 대기", roles: ["approver"] },
};

export const MAIN_AREAS = ["home", "guild", "bank", "memo"];

export const GUILD_TABS = [
  ["roster", "명단"],
  ["raids", "참여 기록"],
  ["contribution", "기여"],
  ["ratio", "분배 비율"],
  ["source", "원본 보기"],
];

export const BANK_TABS_ALL = [
  ["split", "정산 내역"],
  ["personal", "개인 은행"],
  ["sales", "판매·입찰"],
  ["ledger", "입출금"],
  ["support", "지원"],
  ["checks", "검산"],
  ["warehouse", "길드창고"],
];

// D84 ② 참여 기록: same tab id, label follows the viewer (명단 기록 / 참여 내역).
export function guildTabsFor(role) {
  const staff = role === "operator" || role === "approver";
  return GUILD_TABS.map(([id, label]) => [id, id === "raids" ? (staff ? "명단 기록" : "참여 내역") : label]);
}

const BANK_TAB_IDS = new Set(BANK_TABS_ALL.map(([id]) => id));
const GUILD_TAB_IDS = new Set(GUILD_TABS.map(([id]) => id));

export function bankTabsFor(frame) {
  return BANK_TABS_ALL.filter(([id]) => {
    if (id === "support" && frame?.game === "hit2") return false;
    if (id === "warehouse" && frame && frame.game !== "hit2") return false;
    return true;
  });
}

export function normalizePeriod(value) {
  const key = one(value);
  return PERIODS[key] ? key : "7d";
}

export function inPeriod(date, period) {
  if (!date) return true;
  const spec = PERIODS[normalizePeriod(period)];
  return date >= spec.start && date <= spec.end;
}

export function roleOwns(role, area) {
  return (AREAS[area]?.roles || []).includes(role);
}

export function resolveView(query, role, frame) {
  let area = one(query.area);
  let tab = one(query.tab);
  const sheet = one(query.sheet);
  const period = normalizePeriod(query.period);
  const sortRaw = one(query.sort);
  const sort = sortRaw === "attend" || sortRaw === "power" ? sortRaw : "";

  if (!area) {
    if (sheet === "off" && role === "operator") area = "intake";
    else if (tab === "bank" || BANK_TAB_IDS.has(tab)) {
      area = "bank";
      if (tab === "bank") tab = "split";
    } else if (GUILD_TAB_IDS.has(tab) || tab === "sheets") {
      area = "guild";
      if (tab === "sheets") tab = "source";
    } else if (tab === "memo") area = "memo";
    else if (tab === "tonight" || tab === "raid") area = "raid";
    else if (tab === "week") area = "home";
    else area = "home";
  }

  if (!roleOwns(role, area)) {
    area = "home";
    tab = "";
  }

  if (area === "guild") {
    if (!GUILD_TAB_IDS.has(tab)) tab = "roster";
  } else if (area === "bank") {
    const allowed = new Set(bankTabsFor(frame).map(([id]) => id));
    if (!allowed.has(tab)) tab = "split";
  } else {
    tab = "";
  }

  return { area, tab, period, sort };
}

export function faceHref(guild, opts = {}) {
  const params = new URLSearchParams();
  if (opts.role) params.set("role", opts.role);
  if (opts.area && opts.area !== "home") params.set("area", opts.area);
  if (opts.tab) params.set("tab", opts.tab);
  if (opts.period) params.set("period", opts.period);
  if (opts.sort) params.set("sort", opts.sort);
  if (opts.sheet) params.set("sheet", opts.sheet);
  if (opts.frame) params.set("frame", opts.frame);
  if (opts.notice) params.set("notice", opts.notice);
  if (opts.loaded) params.set("loaded", opts.loaded);
  if (opts.records) params.set("records", opts.records);
  if (opts.reply) params.set("reply", opts.reply);
  if (opts.event) params.set("event", opts.event);
  // 보상 등록 결과 → 그 기록의 명단 (record_event = events id). `event`는 채팅 줄 이름이라 따로 둔다.
  if (opts.record_event) params.set("record_event", opts.record_event);
  const query = params.toString();
  return query ? `/g/${guild}?${query}` : `/g/${guild}`;
}

export function linkState(role, view, query, patch = {}) {
  return {
    role,
    area: view.area,
    tab: view.tab,
    period: view.period,
    sort: view.sort,
    frame: one(query.frame) === "1" ? "1" : "",
    ...patch,
  };
}
