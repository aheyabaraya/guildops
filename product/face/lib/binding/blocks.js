// Screen keys and block selection for the sheet-result tables (B3). Pure: no I/O.
// A block's screen comes from the Python side (product/service/binding_view.py + screen-map.json).

export function screenKey(view) {
  if (!view || !view.area) return "home";
  return view.tab ? `${view.area}/${view.tab}` : view.area;
}

export function blocksForScreen(blocks, key) {
  return (Array.isArray(blocks) ? blocks : []).filter((block) => block && block.screen === key);
}

// Keep the shape the screen draws; anything else is dropped rather than shown.
// own (058, D96): a member's block; its cells are the cells it shows, written by the database from geometry.
export function cleanBlock(block) {
  return {
    id: String(block.id || ""),
    screen: String(block.screen || ""),
    decision: block.decision === "keep" ? "keep" : "combine",
    tab: String(block.tab || ""),
    cells: String(block.cells || ""),
    header: Array.isArray(block.header) ? block.header : [],
    rows: Array.isArray(block.rows) ? block.rows : [],
    truncated: Boolean(block.truncated),
    own: block.own === true,
  };
}

// The 근거 shows cell references only ("C11:D11, A14:J14", "외 N곳"): any other text is dropped, so a name can never
// reach it even if a stored item carried one (058, D96).
const CELL_REFS = /^\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}(:\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?(, \$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}(:\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?)*( 외 [1-9][0-9]*곳)?$/;

export function evidenceCells(cells) {
  const text = typeof cells === "string" ? cells.trim() : "";
  return CELL_REFS.test(text) ? text : "";
}

// 원본 보기 header (QA 2026-12-01): a web-upload guild has no intake tabs (011); its confirmed sheet is the binding
// (028/048). The tab list comes from the binding the page already read, so the header and the tables below agree.
// Members get the tabs of the blocks they can see; staff also get the source-only tabs (never drawn as a result).
const SCREEN_LABELS = {
  home: "내 현황",
  "guild/roster": "길드관리 › 명단",
  "guild/raids": "길드관리 › 참여 기록",
  "guild/contribution": "길드관리 › 기여",
  "guild/source": "원본 보기",
  "bank/split": "은행관리 › 정산 내역",
  "bank/personal": "은행관리 › 개인 은행",
  "bank/ledger": "은행관리 › 입출금",
  "bank/support": "은행관리 › 지원",
  "bank/checks": "은행관리 › 검산",
  "bank/warehouse": "은행관리 › 길드창고",
  memo: "기타메모",
  bid: "입찰",
  tasks: "처리함",
};

export function screenLabel(screen) {
  return SCREEN_LABELS[screen] || "";
}

// {blocks, sourceOnly} -> [{tab, kind: "result" | "source_only", screens: [screen keys]}], in the order the sheet gave.
export function bindingSourceTabs(bound, { staff = false } = {}) {
  const rows = [];
  const byTab = new Map();
  for (const block of Array.isArray(bound?.blocks) ? bound.blocks : []) {
    const tab = typeof block?.tab === "string" ? block.tab.trim() : "";
    if (!tab) continue;
    let row = byTab.get(tab);
    if (!row) {
      row = { tab, kind: "result", screens: [] };
      byTab.set(tab, row);
      rows.push(row);
    }
    if (block.screen && screenLabel(block.screen) && !row.screens.includes(block.screen)) row.screens.push(block.screen);
  }
  if (staff) {
    for (const raw of Array.isArray(bound?.sourceOnly) ? bound.sourceOnly : []) {
      const tab = typeof raw === "string" ? raw.trim() : "";
      if (!tab || byTab.has(tab)) continue;
      const row = { tab, kind: "source_only", screens: [] };
      byTab.set(tab, row);
      rows.push(row);
    }
  }
  return rows;
}

// Which list the 원본 보기 header shows: the old intake tabs when there are any, else the confirmed binding's tabs,
// else the empty line ("열린 시트가 아직 없어요"). A member (memberScope, D96) never gets the empty line: they get the
// tabs that hold their own rows ("member") or the short D96 note alone ("member_note"), QA 2026-12-01 #2.
export function sourceListMode(intakeTabs, bindingTabs, memberScope = null) {
  if (Array.isArray(intakeTabs) && intakeTabs.length) return "intake";
  const hasBinding = Array.isArray(bindingTabs) && bindingTabs.length > 0;
  if (memberScope) return hasBinding ? "member" : "member_note";
  if (hasBinding) return "binding";
  return "empty";
}

// The D96 note on a member's 원본 보기 (shownTabs: how many tabs hold their own rows).
export function memberSourceNote(scope, shownTabs) {
  if (!scope) return "";
  if (!scope.character) {
    return "내 캐릭터가 아직 연결되지 않아 시트 표를 보여 주지 않아요. 운영진에게 캐릭터 연결을 요청해 주세요.";
  }
  const kept = scope.hiddenScreens.length ? " 다른 길드원 줄만 있거나 잠정 계산인 표는 운영진만 봐요." : "";
  return shownTabs
    ? `시트 표는 내 캐릭터 줄만 보여요. 아래는 내 줄이 있는 탭이에요.${kept}`
    : `시트 표는 내 캐릭터 줄만 보여요. 확정한 시트에서 내 캐릭터 줄을 아직 찾지 못했어요.${kept}`;
}

// A member's 원본 보기 draws every table that reached them (only their own rows), whatever screen it belongs to.
export function memberSourceBlocks(blocks) {
  const seen = new Set();
  const out = [];
  for (const block of Array.isArray(blocks) ? blocks : []) {
    if (!block || seen.has(block.id)) continue;
    seen.add(block.id);
    out.push({ ...block, screen: "guild/source" });
  }
  return out;
}

// D96 (SQL 051): a member gets only their own rows; tables kept from them are counted by screen, never sent.
// Null for staff. Anything malformed reads as "no character", the side that shows nothing.
export function cleanMemberScope(scope) {
  if (!scope || typeof scope !== "object") return null;
  const hidden = Array.isArray(scope.hidden_screens) ? scope.hidden_screens.map(String) : [];
  return { character: scope.character === true, hiddenScreens: hidden };
}

// The short note a member reads above the sheet tables of one screen ("" when there is nothing to say).
export function memberNote(scope, key, shownCount) {
  if (!scope) return "";
  const hiddenHere = scope.hiddenScreens.includes(key);
  if (!hiddenHere && !shownCount) return "";
  if (!scope.character) {
    return "내 캐릭터가 아직 연결되지 않아 시트 표를 보여 주지 않아요. 운영진에게 캐릭터 연결을 요청해 주세요.";
  }
  return hiddenHere
    ? "시트 표는 내 캐릭터 줄만 보여요. 다른 길드원 줄만 있거나 잠정 계산인 표는 운영진만 봐요."
    : "시트 표는 내 캐릭터 줄만 보여요.";
}
