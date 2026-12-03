// 원본 보기 as one sheet grid per tab (UI redesign 2026-12-03 P0-2, D110). Pure: no I/O, no React.
//
// The confirmed binding reaches the page as blocks (SQL binding_screen_read 058 / product.service.binding_view): one
// block per binding item, each a rectangle of one tab (`cells`, "A1:C5") with its first all-text row as `header` and
// the non-empty rows as `rows`. A sheet table the analysis split into pieces (A1:C1 labels, A2:A5 names, B2:B5 and
// C2:C5 numbers, E1:F1 a total) arrived as separate blocks and was drawn as separate cards, some of them twice. Here
// the blocks of one tab are put back on one grid by their cell addresses. face_read (contract v2) and the SQL are
// unchanged: the read already says where each block sits, so the face merges.
//
// D96: a member's blocks hold only their own rows (and labels), and their `cells` are the addresses of those rows
// (058, "C11:D11, A14:J14"). The grid of a member is built from those blocks alone, so another member's name or value
// can never reach it; the rows between theirs are drawn as row numbers only (folded).
//
// Row numbers are exact when a block's line count equals its range's row count. SQL drops all-empty rows, so a block
// whose range has empty rows inside cannot be placed row by row; it is laid from its first row down and the grid says
// that some row numbers may be off (`approx`). Nothing is guessed silently.

import { screenLabel } from "../../lib/binding/blocks.js";

export const BLOCK_MAX_ROWS = 60; // the SQL/Python read caps one block at 60 rows and 16 columns
export const MAX_GRID_COLS = 52;

const A1_RANGE = /^\$?([A-Z]{1,3})\$?([1-9][0-9]{0,6})(?::\$?([A-Z]{1,3})\$?([1-9][0-9]{0,6}))?$/;

export function colIndex(letters) {
  let n = 0;
  for (const ch of String(letters || "")) n = n * 26 + (ch.charCodeAt(0) - 64);
  return n;
}

export function colLetters(n) {
  let out = "";
  let x = Number(n);
  if (!Number.isInteger(x) || x < 1) return "";
  while (x > 0) {
    const rem = (x - 1) % 26;
    out = String.fromCharCode(65 + rem) + out;
    x = Math.floor((x - 1) / 26);
  }
  return out;
}

// "B2:C5" | "C2" -> {r1, c1, r2, c2} (ordered), else null.
export function parseRange(text) {
  const m = A1_RANGE.exec(String(text ?? "").trim());
  if (!m) return null;
  const a = { r: Number(m[2]), c: colIndex(m[1]) };
  const b = m[3] ? { r: Number(m[4]), c: colIndex(m[3]) } : a;
  return { r1: Math.min(a.r, b.r), c1: Math.min(a.c, b.c), r2: Math.max(a.r, b.r), c2: Math.max(a.c, b.c) };
}

export function rangeText(range) {
  if (!range) return "";
  const first = `${colLetters(range.c1)}${range.r1}`;
  const last = `${colLetters(range.c2)}${range.r2}`;
  return first === last ? first : `${first}:${last}`;
}

// A member's 근거 (058): "C11:D11, A14:J14" or "… 외 3곳". -> {refs: [range], more: 3}. Anything else -> no refs.
export function parseRefs(text) {
  const raw = String(text ?? "").trim();
  const more = /\s외\s([1-9][0-9]*)곳$/.exec(raw);
  const body = more ? raw.slice(0, more.index) : raw;
  const refs = [];
  for (const part of body.split(",")) {
    const range = parseRange(part);
    if (!range) return { refs: [], more: 0 };
    refs.push(range);
  }
  return { refs, more: more ? Number(more[1]) : 0 };
}

function cellText(value) {
  if (value == null) return "";
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (typeof value === "string") return value;
  if (typeof value === "object") {
    if (Object.prototype.hasOwnProperty.call(value, "v")) return cellText(value.v);
    if (Object.prototype.hasOwnProperty.call(value, "cached")) return cellText(value.cached);
  }
  return "";
}

const POWER_CELL = /^[A-Z]{1,3}[1-9][0-9]*$/;

// 046: the sheet's power column is stored as rm_character_power with its cell address, not as a calc input (D91), so
// binding_cell_value returns "" there. rosterPower → [{tab, cell, value}] (sheet source only).
export function powerCellsOf(power) {
  const out = [];
  for (const row of power?.characters || []) {
    if (row?.source !== "sheet") continue;
    const tab = typeof row.sheet_tab === "string" ? row.sheet_tab.trim() : "";
    const cell = String(row.sheet_cell || "").trim();
    if (!tab || !POWER_CELL.test(cell) || row.value == null) continue;
    out.push({ tab, cell, value: row.value });
  }
  return out;
}

function fillPowerCells(tabs, bound, { member }) {
  for (const item of Array.isArray(bound?.powerCells) ? bound.powerCells : []) {
    const tab = typeof item?.tab === "string" ? item.tab.trim() : "";
    const range = parseRange(item?.cell);
    if (!tab || !range) continue;
    const grid = tabs.get(tab);
    if (!grid || grid.approx) continue;
    const r = range.r1;
    const c = range.c1;
    if (member && !grid.ownRows.has(r)) continue;
    if (grid.cells.has(`${r}:${c}`)) continue;
    put(grid, r, c, String(item.value), "guild/roster");
  }
}

function lineCount(range) {
  return Math.min(range.r2, range.r1 + BLOCK_MAX_ROWS - 1) - range.r1 + 1;
}

function newTab(tab) {
  return { tab, screens: [], cells: new Map(), headerRows: new Set(), labels: new Map(), ownRows: new Set(), approx: false, truncated: false, unplaced: 0 };
}

function put(grid, r, c, value, screen) {
  const text = cellText(value);
  if (text === "") return;
  const key = `${r}:${c}`;
  const cell = grid.cells.get(key);
  if (!cell) {
    grid.cells.set(key, { r, c, v: text, screens: screen ? [screen] : [] });
    return;
  }
  // The same cell from two blocks (a table drawn on two screens): one value; it keeps every screen that uses it.
  if (screen && !cell.screens.includes(screen)) cell.screens.push(screen);
}

function shownScreen(screen) {
  return screen && screen !== "guild/source" && screenLabel(screen) ? screen : "";
}

function placeStaff(grid, block, screen) {
  const header = Array.isArray(block.header) ? block.header : [];
  const rows = Array.isArray(block.rows) ? block.rows : [];
  const lines = header.length ? [header, ...rows] : rows;
  let range = parseRange(block.cells);
  if (!range) {
    // A whole-tab item has no A1 text: its used range starts at A1 and its empty rows were dropped.
    range = { r1: 1, c1: 1, r2: 1 + lines.length - 1, c2: 1 };
    grid.approx = grid.approx || lines.length > 1;
  } else if (lineCount(range) !== lines.length) {
    grid.approx = true;
  }
  if (header.length) grid.headerRows.add(range.r1);
  lines.forEach((line, i) => {
    (Array.isArray(line) ? line : []).forEach((value, j) => put(grid, range.r1 + i, range.c1 + j, value, screen));
  });
}

function placeOwn(grid, block, screen) {
  const header = Array.isArray(block.header) ? block.header : [];
  const rows = Array.isArray(block.rows) ? block.rows : [];
  const { refs } = parseRefs(block.cells);
  if (header.length && refs[0]) {
    header.forEach((label, j) => {
      const text = cellText(label);
      const c = refs[0].c1 + j;
      if (text && !grid.labels.has(c)) grid.labels.set(c, text);
    });
  }
  rows.forEach((line, i) => {
    const ref = refs[i];
    if (!ref) {
      grid.unplaced += 1; // past the ten addresses the read names: not drawn rather than drawn on a guessed row
      return;
    }
    const values = Array.isArray(line) ? line : [];
    if (ref.c2 - ref.c1 + 1 !== values.length) grid.approx = true;
    grid.ownRows.add(ref.r1);
    values.forEach((value, j) => put(grid, ref.r1, ref.c1 + j, value, screen));
  });
}

function finish(grid, { member }) {
  const all = [...grid.cells.values()];
  const cols = [...all.map((cell) => cell.c), ...grid.labels.keys()];
  if (!cols.length) {
    return { tab: grid.tab, screens: grid.screens, member, sourceOnly: false, empty: true, cols: [], lines: [], labels: null, approx: false, truncated: grid.truncated, unplaced: grid.unplaced };
  }
  const c1 = Math.min(...cols);
  const c2 = Math.min(Math.max(...cols), c1 + MAX_GRID_COLS - 1);
  const colList = [];
  for (let c = c1; c <= c2; c += 1) colList.push({ n: c, letter: colLetters(c) });
  const byRow = new Map();
  for (const cell of all) {
    if (cell.c > c2) continue;
    if (!byRow.has(cell.r)) byRow.set(cell.r, new Map());
    byRow.get(cell.r).set(cell.c, cell);
  }
  const rowNumbers = [...byRow.keys()].sort((a, b) => a - b);
  const lines = [];
  let prev = 0;
  for (const n of rowNumbers) {
    if (n - prev > 1) {
      // A member: the rows between theirs belong to other members (or are empty); only their numbers are shown.
      lines.push({ kind: "gap", from: prev + 1, to: n - 1 });
    }
    const row = byRow.get(n);
    lines.push({
      kind: "row",
      n,
      header: grid.headerRows.has(n),
      own: member && grid.ownRows.has(n),
      cells: colList.map(({ n: c }) => {
        const cell = row.get(c);
        return cell ? { v: cell.v, screens: cell.screens } : null;
      }),
    });
    prev = n;
  }
  const labels = grid.labels.size ? colList.map(({ n: c }) => grid.labels.get(c) || "") : null;
  return {
    tab: grid.tab,
    screens: grid.screens,
    member,
    sourceOnly: false,
    empty: false,
    cols: colList.map((col) => col.letter),
    lines,
    labels,
    approx: grid.approx,
    truncated: grid.truncated,
    unplaced: grid.unplaced,
  };
}

// bound ({blocks, sourceOnly, memberScope}) -> one grid per tab, in the order the sheet gave the tabs.
// staff: every block of the tab; a member (memberScope set): their own blocks only, as the read sent them.
export function sheetGrids(bound, { staff = false } = {}) {
  const member = !staff && Boolean(bound?.memberScope);
  const order = [];
  const tabs = new Map();
  const seen = new Set();
  for (const block of Array.isArray(bound?.blocks) ? bound.blocks : []) {
    const tab = typeof block?.tab === "string" ? block.tab.trim() : "";
    if (!tab) continue;
    if (member && block.own !== true) continue; // D96: a member's grid holds only blocks the read marked as theirs
    // The same table sent twice (one item per screen, the 길드원 table on 명단 twice): drawn once.
    const key = JSON.stringify([tab, block.cells, block.header, block.rows]);
    let grid = tabs.get(tab);
    if (!grid) {
      grid = newTab(tab);
      tabs.set(tab, grid);
      order.push(tab);
    }
    const screen = shownScreen(block.screen);
    if (screen && !grid.screens.includes(screen)) grid.screens.push(screen);
    if (block.truncated) grid.truncated = true;
    if (seen.has(key)) {
      if (screen) markScreen(grid, block, screen, member); // drawn once; its cells are used by this screen too
      continue;
    }
    seen.add(key);
    if (member) placeOwn(grid, block, screen);
    else placeStaff(grid, block, screen);
  }
  fillPowerCells(tabs, bound, { member });
  const out = order.map((tab) => finish(tabs.get(tab), { member }));
  if (staff) {
    for (const raw of Array.isArray(bound?.sourceOnly) ? bound.sourceOnly : []) {
      const tab = typeof raw === "string" ? raw.trim() : "";
      if (!tab || tabs.has(tab)) continue;
      tabs.set(tab, null);
      out.push({ tab, screens: [], member: false, sourceOnly: true, empty: true, cols: [], lines: [], labels: null, approx: false, truncated: false, unplaced: 0 });
    }
  }
  return out;
}

function markScreen(grid, block, screen, member) {
  const ranges = member ? parseRefs(block.cells).refs : [parseRange(block.cells)].filter(Boolean);
  for (const cell of grid.cells.values()) {
    if (cell.screens.includes(screen)) continue;
    if (ranges.some((r) => cell.r >= r.r1 && cell.r <= r.r2 && cell.c >= r.c1 && cell.c <= r.c2)) cell.screens.push(screen);
  }
}

// The old intake tab (011, `?view=tab`): a 2-D array of {v, f} from A1. Same grid shape, every row exact.
export function gridFromIntakeCells(tabName, cells) {
  const grid = newTab(String(tabName || ""));
  (Array.isArray(cells) ? cells : []).slice(0, 200).forEach((row, i) => {
    (Array.isArray(row) ? row : []).slice(0, MAX_GRID_COLS).forEach((cell, j) => {
      const value = cell && typeof cell === "object" ? (cell.f ? `=${String(cell.f).replace(/^=/, "")}` : cell.v) : cell;
      put(grid, i + 1, j + 1, value, "");
    });
  });
  return finish(grid, { member: false });
}

// 「원본에서 보기」: the Google Sheets range-link pattern, on this page's own hash (no server round trip, no new route).
export function sourceHash(tab, range = "") {
  const parts = [`sheet=${encodeURIComponent(String(tab || ""))}`];
  const r = parseRange(range) ? String(range).trim() : "";
  if (r) parts.push(`range=${r}`);
  return `#${parts.join("&")}`;
}

export function parseSourceHash(hash) {
  const params = new URLSearchParams(String(hash || "").replace(/^#/, ""));
  const sheet = params.get("sheet") || "";
  const range = params.get("range") || "";
  return { sheet, range: parseRange(range) ? range : "" };
}

// The links a screen shows instead of its sheet cards: one per tab the screen draws, at the block's own range
// (a member: their own first row). At most three; the grid shows the rest.
export function screenSourceLinks(bound, screen) {
  const out = [];
  const tabs = new Set();
  const member = Boolean(bound?.memberScope);
  for (const block of Array.isArray(bound?.blocks) ? bound.blocks : []) {
    if (!block || block.screen !== screen) continue;
    if (member && block.own !== true) continue;
    const tab = typeof block.tab === "string" ? block.tab.trim() : "";
    if (!tab || tabs.has(tab)) continue;
    tabs.add(tab);
    const range = member ? parseRefs(block.cells).refs[0] || null : parseRange(block.cells);
    const label = Array.isArray(block.header) ? block.header.map(cellText).filter(Boolean).slice(0, 3).join(" · ") : "";
    out.push({ tab, range: range ? rangeText(range) : "", label });
    if (out.length >= 3) break;
  }
  return out;
}

// Whether the confirmed sheet has anything for a screen: a block for it, or (a member) one kept from them (D96).
export function sheetHasScreen(bound, screen) {
  if ((Array.isArray(bound?.blocks) ? bound.blocks : []).some((block) => block?.screen === screen)) return true;
  return Boolean(bound?.memberScope?.hiddenScreens?.includes(screen));
}

// "길드원!C2 (장비 점수)" (lib/roster-power.js sheetRef, inside a power_source text) -> {tab, range} or null.
export function sheetRefTarget(text) {
  const m = /([^·]+)!(\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}(?::\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?)/.exec(String(text || ""));
  if (!m) return null;
  const tab = m[1].replace(/^\s*(시트|사진|직접 입력)\s*·\s*/, "").trim();
  return tab ? { tab, range: m[2] } : null;
}
