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
