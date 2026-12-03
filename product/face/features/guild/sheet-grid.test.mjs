// UI redesign 2026-12-03 P0-2 / P0-3 (guild) / P2-1 / P2-2 / P2-3 (D110). The whole guild page is rendered from the
// synthetic fixture guild with a synthetic confirmed binding shaped like the real fragment case (2026-12-03 캡처 2–4):
// one 길드원 table drawn twice, a header-only row, number-only columns, a total off to the side.
// Synthetic names only (synthetic-*); no workbook, no var/.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

process.env.GUILDOPS_FACE_BACKEND = "fixture";

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { GuildFace } = await import("../shell/view.js");
const { faceRead } = await import("../../lib/data/read.js");
const { getStore } = await import("../../lib/data/store.js");
const { resolveView } = await import("../../lib/query.js");
const { cleanBlock, cleanMemberScope } = await import("../../lib/binding/blocks.js");

const GUILD = "g-zeus";
const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const NAMES = ["synthetic-alpha", "synthetic-bravo", "synthetic-charlie", "synthetic-delta"];

// Staff: the 길드원 tab as the analysis split it (A1:C1 labels, A2:A5 names, B2:B5 and C2:C5 numbers, E1:F1 a total),
// plus the whole table once more for 명단 (the same table twice) and a 보스참여 tab for 참여 기록.
const STAFF_BLOCKS = [
  { id: "r-all", screen: "guild/roster", decision: "keep", tab: "합성 길드원", cells: "A1:C5", header: ["닉네임", "직업", "장비 점수"], rows: NAMES.map((n, i) => [n, `직업${i}`, 1000 + i]) },
  { id: "r-all-2", screen: "guild/roster", decision: "combine", tab: "합성 길드원", cells: "A1:C5", header: ["닉네임", "직업", "장비 점수"], rows: NAMES.map((n, i) => [n, `직업${i}`, 1000 + i]) },
  { id: "p-head", screen: "bank/split", decision: "combine", tab: "합성 분배", cells: "A1:C1", header: [], rows: [["닉네임", "참여 횟수", "분배금"]] },
  { id: "p-names", screen: "bank/split", decision: "combine", tab: "합성 분배", cells: "A2:A5", header: [], rows: NAMES.map((n) => [n]) },
  { id: "p-count", screen: "bank/split", decision: "combine", tab: "합성 분배", cells: "B2:B5", header: [], rows: [[2], [1], [2], [1]] },
  { id: "p-share", screen: "bank/split", decision: "combine", tab: "합성 분배", cells: "C2:C5", header: [], rows: [[333], [166], [333], [166]] },
  { id: "p-total", screen: "bank/split", decision: "combine", tab: "합성 분배", cells: "E1:F1", header: [], rows: [["분배 총액", 1000]] },
  { id: "a-1", screen: "guild/raids", decision: "keep", tab: "합성 보스참여", cells: "A1:B3", header: ["날짜", "참여"], rows: [["2026-11-20", 3], ["2026-11-21", 2]] },
].map(cleanBlock);

// A member (D96): the read sent only their own row of each table (058: own, cells = the cells it shows).
const MEMBER_BLOCKS = [
  { id: "r-all", screen: "guild/roster", decision: "keep", tab: "합성 길드원", cells: "A3:C3", header: ["닉네임", "직업", "장비 점수"], rows: [["synthetic-alpha", "직업1", 1001]], own: true },
  { id: "p-own", screen: "bank/split", decision: "combine", tab: "합성 분배", cells: "A3:C3, A6:C6", header: ["닉네임", "참여 횟수", "분배금"], rows: [["synthetic-alpha", 1, 166], ["합계", 6, 998]], own: true },
].map(cleanBlock);

const STAFF_BOUND = { blocks: STAFF_BLOCKS, sourceOnly: ["합성 메모"], unplaced: 0, memberScope: null };
const MEMBER_BOUND = { blocks: MEMBER_BLOCKS, sourceOnly: [], unplaced: 0, memberScope: cleanMemberScope({ character: true, hidden_screens: ["guild/raids"] }) };

async function page(role, tab, bound) {
  const store = getStore();
  const { payload } = await faceRead({ guild: GUILD, area: "guild", tab, period: "7d", roleHint: role, store });
  assert.equal(payload.ok, true, `${role} guild/${tab} read`);
  const query = { role, area: "guild", tab, period: "7d" };
  const view = resolveView(query, payload.role, null);
  return renderToStaticMarkup(h(GuildFace, { payload, query, view, extras: { bound }, frame: null, signedIn: false }));
}

function chunk(html, id) {
  const at = html.indexOf(`id="${id}"`);
  if (at < 0) return "";
  const start = html.lastIndexOf("<", at);
  const tag = /^<([a-z0-9]+)/i.exec(html.slice(start))[1];
  let depth = 0;
  const re = new RegExp(`<${tag}\\b|</${tag}>`, "gi");
  re.lastIndex = start;
  for (let m = re.exec(html); m; m = re.exec(html)) {
    depth += m[0].startsWith("</") ? -1 : 1;
    if (depth === 0) return html.slice(start, m.index + m[0].length);
  }
  return html.slice(start);
}

const cell = (html, address) => {
  const m = new RegExp(`data-cell="${address}"[^>]*>([^<]*)<`).exec(html);
  return m ? m[1] : null;
};

// ---- P0-2: 원본 보기 is one sheet grid per tab ----

test("원본 보기 draws one grid for a tab, not a card per fragment or per screen", async () => {
  for (const role of ["operator", "approver"]) {
    const html = await page(role, "source", STAFF_BOUND);
    const source = chunk(html, "source-sheets");
    assert.ok(source, `${role}: 원본 보기`);
    assert.equal((source.match(/<table/g) || []).length, 1, `${role}: one grid on screen`);
    assert.doesNotMatch(html, /class="card bound-sheet"/, `${role}: no sheet-result cards`);
    assert.doesNotMatch(html, /시트 결과/, `${role}: no 시트 결과 badge`);
    // the first tab (합성 길드원) once, with column letters and row numbers
    assert.equal((source.match(/synthetic-alpha/g) || []).length, 1, `${role}: the table drawn twice is shown once`);
    assert.equal(cell(source, "A2"), "synthetic-alpha");
    assert.equal(cell(source, "C5"), "1003");
    assert.match(source, /<th scope="col"[^>]*>A<\/th><th scope="col"[^>]*>B<\/th><th scope="col"[^>]*>C<\/th>/);
    assert.match(source, /<th scope="row"[^>]*>1<\/th>/);
    // every tab is in the tab list, with the screens that use it; the source-only tab too (staff)
    for (const tab of ["합성 길드원", "합성 분배", "합성 보스참여", "합성 메모"]) assert.match(source, new RegExp(`data-sheet="${tab}"`), `${role}: ${tab}`);
    assert.match(text(source), /→ 명단에 쓰임/);
    assert.match(text(source), /원본 보기만/);
  }
});

test("fragments of one tab are put back on one grid by their cell addresses (no headless number-only table)", async () => {
  const { sheetGrids } = await import("./sheet-grid.js");
  const grids = sheetGrids(STAFF_BOUND, { staff: true });
  assert.deepEqual(grids.map((g) => g.tab), ["합성 길드원", "합성 분배", "합성 보스참여", "합성 메모"]);
  const split = grids.find((g) => g.tab === "합성 분배");
  assert.deepEqual(split.cols, ["A", "B", "C", "D", "E", "F"]);
  const row = (n) => split.lines.find((line) => line.kind === "row" && line.n === n).cells.map((c) => c?.v ?? "");
  // the number-only columns sit beside their names, under the header-only row; the total stays at E1:F1
  assert.deepEqual(row(1), ["닉네임", "참여 횟수", "분배금", "", "분배 총액", "1000"]);
  assert.deepEqual(row(3), ["synthetic-bravo", "1", "166", "", "", ""]);
  assert.equal(split.approx, false, "every fragment placed exactly");
  // the SSR grid of that tab (the page opens on it through #sheet=) has no row of numbers without a name
  const { SheetGrid } = await import("../../components/SheetGrid.js");
  const html = renderToStaticMarkup(h(SheetGrid, { grid: split, target: "B3" }));
  for (const line of html.match(/<tr data-row="[2-5]"[^>]*>.*?<\/tr>/g)) assert.match(line, /synthetic-/);
  assert.match(html, /data-cell="B3" data-target="true"/);
});

test("a member's grid holds only their own rows; the rows between are numbers only (D96)", async () => {
  const html = await page("member", "source", MEMBER_BOUND);
  const source = chunk(html, "source-sheets");
  assert.match(source, /synthetic-alpha/);
  for (const other of ["synthetic-bravo", "synthetic-charlie", "synthetic-delta"]) {
    assert.equal(html.includes(other), false, `${other} never in the member's HTML`);
  }
  assert.equal(cell(source, "A3"), "synthetic-alpha");
  assert.match(text(source), /1–2 다른 길드원 줄은 운영진만 봐요/);
  assert.match(text(source), /내 줄만/);
  // what the client component receives (the RSC props) is built from the member's blocks alone
  const { sheetGrids } = await import("./sheet-grid.js");
  const props = JSON.stringify(sheetGrids({ ...MEMBER_BOUND, blocks: [...MEMBER_BLOCKS, cleanBlock({ ...STAFF_BLOCKS[0] })] }, { staff: false }));
  for (const other of ["synthetic-bravo", "synthetic-charlie", "synthetic-delta"]) assert.equal(props.includes(other), false, other);
});

// ---- P0-3: 명단 / 참여 기록 / 기여 show service numbers and a link, never the sheet cards ----

test("명단, 참여 기록 and 기여 draw no sheet-result cards and link to the grid at the cell", async () => {
  const bound = { ...STAFF_BOUND, blocks: [...STAFF_BLOCKS, cleanBlock({ id: "pt", screen: "guild/contribution", decision: "combine", tab: "합성 포인트", cells: "A1:B5", header: ["닉네임", "포인트"], rows: NAMES.map((n, i) => [n, i * 10]) })] };
  for (const role of ["operator", "approver", "member"]) {
    for (const tab of ["roster", "raids", "contribution"]) {
      const shown = role === "member" ? MEMBER_BOUND : bound;
      const html = await page(role, tab, shown);
      assert.doesNotMatch(html, /bound-sheet/, `${role} ${tab}: no sheet card`);
      assert.doesNotMatch(html, /시트 결과/, `${role} ${tab}: no 시트 결과 badge`);
      assert.doesNotMatch(html, /직업0|직업1/, `${role} ${tab}: no sheet column values on the screen`);
    }
  }
  const roster = await page("operator", "roster", bound);
  assert.match(roster, /href="\/g\/g-zeus\?role=operator&amp;area=guild&amp;tab=source&amp;period=7d#sheet=%ED%95%A9%EC%84%B1%20%EA%B8%B8%EB%93%9C%EC%9B%90&amp;range=A1:C5"/);
  const raids = await page("approver", "raids", bound);
  assert.match(text(chunk(raids, "raids-source-links")), /원본에서 보기 합성 보스참여 A1:B3/);
  const memberRoster = await page("member", "roster", MEMBER_BOUND);
  assert.match(memberRoster, /#sheet=%ED%95%A9%EC%84%B1%20%EA%B8%B8%EB%93%9C%EC%9B%90&amp;range=A3:C3"/, "a member's link opens their own row");
});

// ---- P2-3: 기여 only when the sheet has the column ----

test("기여 is a tab only when the confirmed sheet has a contribution column", async () => {
  const without = chunk(await page("operator", "roster", STAFF_BOUND), "tab-nav");
  assert.doesNotMatch(text(without), /기여/);
  const withCol = { ...STAFF_BOUND, blocks: [...STAFF_BLOCKS, cleanBlock({ id: "pt", screen: "guild/contribution", decision: "combine", tab: "합성 포인트", cells: "A1:B2", header: ["닉네임", "포인트"], rows: [["synthetic-alpha", 10]] })] };
  assert.match(text(chunk(await page("operator", "roster", withCol), "tab-nav")), /기여/);
  // a member whose contribution rows were kept back still sees the tab (the sheet has the column)
  const kept = { ...MEMBER_BOUND, memberScope: cleanMemberScope({ character: true, hidden_screens: ["guild/contribution"] }) };
  assert.match(text(chunk(await page("member", "roster", kept), "tab-nav")), /기여/);
  // without a sheet at all there is no 기여 tab, and the address says why instead of a 「포인트」 column of balances
  const none = await page("member", "contribution", null);
  assert.doesNotMatch(text(chunk(none, "tab-nav")), /기여/);
  assert.match(text(none), /이 길드 시트에는 기여·포인트 열이 없어요/);
  assert.doesNotMatch(none, /id="contribution-table"/);
});

// ---- P2-1: 명단 ----

test("명단: empty columns are hidden, the power source is behind the number, the search has no sentence", async () => {
  const { RosterTable } = await import("./client/RosterSort.js");
  const rows = [
    { character_id: "c1", name: "synthetic-alpha", power: 1000, power_source: "시트 · 합성 길드원!C2 (장비 점수)", attend_n: 2, attend_of: 2 },
    { character_id: "c2", name: "synthetic-bravo", power: null, power_gap: "시트 칸이 비어 있어요 · 합성 길드원!C3", attend_n: 1, attend_of: 2 },
  ];
  const html = renderToStaticMarkup(h(RosterTable, { rows, sourceHref: "/g/g-zeus?area=guild&tab=source" }));
  assert.doesNotMatch(html, /클래스·역할/, "every class/role is empty: no column");
  assert.match(text(html), /명단 2명/);
  assert.doesNotMatch(html, /class="roster-power-source"/, "no source line under each row");
  assert.match(html, /popovertarget="power-src-c1"/i);
  assert.match(html, /<div popover="auto" id="power-src-c1"/);
  assert.match(html, /href="\/g\/g-zeus\?area=guild&amp;tab=source#sheet=%ED%95%A9%EC%84%B1%20%EA%B8%B8%EB%93%9C%EC%9B%90&amp;range=C3"/);
  assert.match(html, /placeholder="이름 찾기"/);
  assert.doesNotMatch(html, /지금 이 화면에 있는 이름만 찾아요/);
  const withClass = renderToStaticMarkup(h(RosterTable, { rows: [{ ...rows[0], class: "궁수" }] }));
  assert.match(withClass, /클래스·역할/);
});

// ---- P2-2: 참여 기록 ----

test("참여 기록: the list first, no input form on top, the 나 chip for a member", async () => {
  const operator = await page("operator", "raids", null);
  const log = chunk(operator, "roster-log");
  const list = log.indexOf('id="raid-log"');
  assert.ok(list > 0);
  assert.equal(log.slice(0, list).includes("<form"), false, "no form above the list");
  assert.match(log.slice(0, list), /＋ 보상 등록/);
  assert.doesNotMatch(log, /class="chips" id="participation-summary"/, "counts are one line, not cards");
  const member = await page("member", "raids", null);
  const mine = chunk(member, "my-participation");
  assert.match(mine, /data-me="true"[^>]*>나</);
  assert.doesNotMatch(mine, /<form/);
});

// ---- 375px: nothing on these screens is wider than the screen ----

test("numeric cells, including cached formula values, are drawn", async () => {
  const { sheetGrids } = await import("./sheet-grid.js");
  const bound = {
    blocks: [
      cleanBlock({
        id: "n",
        screen: "guild/roster",
        tab: "합성 숫자",
        cells: "A1:C2",
        header: ["영", "캐시", "빈칸"],
        rows: [[0, { v: 42, f: "A1+1" }, ""]],
      }),
    ],
  };
  const grid = sheetGrids(bound, { staff: true })[0];
  const row = grid.lines.find((line) => line.kind === "row" && line.n === 2);
  assert.equal(row.cells[0].v, "0");
  assert.equal(row.cells[1].v, "42");
  assert.equal(row.cells[2], null);
});

test("the sheet power fills the empty 장비 점수 cells at their address", async () => {
  const { colLetters, parseRange, sheetGrids } = await import("./sheet-grid.js");
  const bound = {
    blocks: [
      cleanBlock({
        id: "r",
        screen: "guild/roster",
        tab: "길드원",
        cells: "A1:C5",
        header: ["닉네임", "직업", "장비 점수"],
        rows: NAMES.map((n, i) => [n, `직업${i}`, ""]),
      }),
    ],
    powerCells: [
      { tab: "길드원", cell: "C2", value: 1000 },
      { tab: "길드원", cell: "C3", value: 3000 },
      { tab: "길드원", cell: "C4", value: 6000 },
      { tab: "길드원", cell: "C5", value: 2000 },
    ],
  };
  const grid = sheetGrids(bound, { staff: true })[0];
  const valueAt = (addr) => {
    const range = parseRange(addr);
    const line = grid.lines.find((row) => row.kind === "row" && row.n === range.r1);
    const i = grid.cols.indexOf(colLetters(range.c1));
    return line?.cells[i]?.v ?? "";
  };
  assert.equal(valueAt("C1"), "장비 점수");
  assert.equal(valueAt("C2"), "1000");
  assert.equal(valueAt("C3"), "3000");
  assert.equal(valueAt("C4"), "6000");
  assert.equal(valueAt("C5"), "2000");
});

test("powerCells never fill another member's row or a new tab", async () => {
  const { colLetters, parseRange, sheetGrids } = await import("./sheet-grid.js");
  const memberBound = {
    blocks: [
      cleanBlock({
        id: "r",
        screen: "guild/roster",
        tab: "길드원",
        cells: "A3:C3",
        header: ["닉네임", "직업", "장비 점수"],
        rows: [["synthetic-alpha", "직업1", ""]],
        own: true,
      }),
    ],
    memberScope: { character: true, hiddenScreens: [] },
    powerCells: [
      { tab: "길드원", cell: "C2", value: 1000 },
      { tab: "길드원", cell: "C3", value: 3000 },
      { tab: "없는탭", cell: "C2", value: 9 },
    ],
  };
  const grids = sheetGrids(memberBound, { staff: false });
  assert.equal(grids.length, 1);
  assert.equal(grids[0].tab, "길드원");
  const valueAt = (grid, addr) => {
    const range = parseRange(addr);
    const line = grid.lines.find((row) => row.kind === "row" && row.n === range.r1);
    if (!line) return "";
    const i = grid.cols.indexOf(colLetters(range.c1));
    return line.cells[i]?.v ?? "";
  };
  assert.equal(valueAt(grids[0], "C3"), "3000");
  assert.equal(valueAt(grids[0], "C2"), "");
  const props = JSON.stringify(grids);
  assert.equal(props.includes("synthetic-bravo"), false);
  assert.equal(grids.some((grid) => grid.tab === "없는탭"), false);

  const approxBound = {
    blocks: [
      cleanBlock({
        id: "a",
        screen: "guild/roster",
        tab: "길드원",
        cells: "A1:C5",
        header: ["닉네임", "직업", "장비 점수"],
        rows: [["synthetic-alpha", "직업", ""]],
      }),
    ],
    powerCells: [{ tab: "길드원", cell: "C2", value: 1000 }],
  };
  const approx = sheetGrids(approxBound, { staff: true })[0];
  assert.equal(approx.approx, true);
  const approxLine = approx.lines.find((row) => row.kind === "row" && row.n === 2);
  const c = approx.cols.indexOf("C");
  assert.equal(approxLine?.cells[c]?.v ?? "", "");

  const keptBound = {
    blocks: [
      cleanBlock({
        id: "k",
        screen: "guild/roster",
        tab: "길드원",
        cells: "A1:C2",
        header: ["닉네임", "직업", "장비 점수"],
        rows: [["synthetic-alpha", "직업", 999]],
      }),
    ],
    powerCells: [{ tab: "길드원", cell: "C2", value: 1000 }],
  };
  const kept = sheetGrids(keptBound, { staff: true })[0];
  const keptLine = kept.lines.find((row) => row.kind === "row" && row.n === 2);
  const keptC = kept.cols.indexOf("C");
  assert.equal(keptLine.cells[keptC].v, "999");
});

test("powerCellsOf keeps sheet sources only", async () => {
  const { powerCellsOf } = await import("./sheet-grid.js");
  assert.deepEqual(
    powerCellsOf({
      characters: [
        { source: "sheet", sheet_tab: "길드원", sheet_cell: "C2", value: 1000 },
        { source: "screenshot_read", sheet_tab: "길드원", sheet_cell: "C3", value: 2000 },
        { source: "sheet", sheet_tab: "길드원", sheet_cell: "not-a-cell", value: 3 },
        { source: "sheet", sheet_tab: "", sheet_cell: "C4", value: 4 },
        { source: "sheet", sheet_tab: "길드원", sheet_cell: "C5", value: null },
        { source: "manual", sheet_tab: "길드원", sheet_cell: "C6", value: 6 },
      ],
    }),
    [{ tab: "길드원", cell: "C2", value: 1000 }],
  );
});

test("375px: the grid and the tab chips scroll inside their own box; the roster turns into row cards", () => {
  const grid = read("../../components/SheetGrid.module.css");
  assert.match(grid, /\.sheet \{[^}]*max-width: 100%;[^}]*overflow-x: auto;/s);
  const tabs = read("../../components/SourceTabs.module.css");
  const narrow = tabs.slice(tabs.indexOf("@media (max-width: 760px)"));
  assert.match(narrow, /\.split \{[^}]*grid-template-columns: minmax\(0, 1fr\);/s);
  assert.match(narrow, /\.tabs \{[^}]*flex-direction: row;[^}]*overflow-x: auto;/s);
  assert.match(tabs, /\.pane \{[^}]*min-width: 0;/s);
  const roster = read("./client/RosterSort.module.css");
  const cards = roster.slice(roster.indexOf("@media (max-width: 760px)"));
  assert.match(cards, /:global\(#roster-table tr\) \{[^}]*display: grid;[^}]*grid-template-columns: minmax\(0, 1fr\) auto;/s);
  assert.match(cards, /:global\(#roster-table td\) \{[^}]*white-space: normal;[^}]*overflow-wrap: anywhere;/s);
  // the card's display:block must not bring back the column hidden on phones (클래스·역할 took the power's place)
  assert.match(cards, /:global\(#roster-table td\.ui-hide-mobile\) \{\s*display: none;/);
  const links = read("./guild.module.css");
  assert.match(links, /\.sourceLinks \{[^}]*flex-wrap: wrap;/s);
});
