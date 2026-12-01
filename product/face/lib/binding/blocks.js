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

// D94 (SQL 051): a member gets only their own rows; tables kept from them are counted by screen, never sent.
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
