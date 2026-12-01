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
  };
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
// else the empty line ("열린 시트가 아직 없어요").
export function sourceListMode(intakeTabs, bindingTabs) {
  if (Array.isArray(intakeTabs) && intakeTabs.length) return "intake";
  if (Array.isArray(bindingTabs) && bindingTabs.length) return "binding";
  return "empty";
}
