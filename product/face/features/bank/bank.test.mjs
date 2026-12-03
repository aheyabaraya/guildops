// UI-15 (D110 P1-3): 은행관리 is two tabs (내 은행 / 길드 은행) plus filter chips.
// The shipped screens are BankArea, PersonalBankView, BankTable, MemoArea, resolveView.
// ui-20: BoundSheets cards are gone; this file renders each area view + BoundSheets (GuildFace
// suspends here via async cookies in TodoBadge/BidArea/PersonalBank).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
process.env.GUILDOPS_FACE_BACKEND = "fixture";

const { BankArea } = await import("./view.js");
const { PersonalBankView } = await import("./personal.js");
const { BankTable } = await import("./client/BankTable.js");
const { MemoArea } = await import("../memo/view.js");
const { HomeArea } = await import("../home/view.js");
const { BidView } = await import("../bid/view.js");
const { BoundSheets, sheetCardsShown } = await import("../shell/BoundSheets.js");
const { SourceTabs } = await import("../../components/SourceTabs.js");
const { sheetGrids } = await import("../guild/sheet-grid.js");
const { bankScreenTab, resolveView } = await import("../../lib/query.js");
const { createFixtureStore } = await import("../../lib/data/fixture.js");
const { ROSTER } = await import("../../lib/fixture.js");
const { formatNumber } = await import("../../lib/display.js");
const { cleanBlock, cleanMemberScope } = await import("../../lib/binding/blocks.js");

const GUILD = "g-zeus";
const STATE = { role: "member", area: "bank", period: "7d" };

function row(label, extra = {}) {
  return {
    id: extra.id || label,
    date: extra.date || "2026-11-23",
    label,
    state: extra.state || "posted",
    amount_minor: extra.amount_minor ?? 100,
    method: extra.method ?? null,
    note: extra.note ?? "합성-시트",
  };
}

function bankData(rows) {
  return {
    kind: "bank",
    totals: { guild_bank_minor: 0, remainder_minor: 0, posted_in_range_minor: 0 },
    rows,
  };
}

function renderBank(props = {}) {
  return renderToStaticMarkup(
    h(BankArea, {
      guild: GUILD,
      role: "member",
      game: "zeus",
      state: STATE,
      data: bankData([row("합성-분배-줄")]),
      tab: "split",
      frame: null,
      ...props,
    }),
  );
}

function chunk(html, id) {
  const marker = `id="${id}"`;
  const at = html.indexOf(marker);
  if (at < 0) return "";
  const tagStart = html.lastIndexOf("<", at);
  const tag = html.slice(tagStart + 1).match(/^[a-zA-Z0-9]+/)?.[0];
  if (!tag) return "";
  const openEnd = html.indexOf(">", at) + 1;
  const close = `</${tag}>`;
  const end = html.indexOf(close, openEnd);
  if (end < 0) return html.slice(tagStart);
  return html.slice(tagStart, end + close.length);
}

function linkLabels(html) {
  return [...html.matchAll(/<a\b[^>]*>([^<]*)<\/a>/g)].map((match) => match[1]);
}

function personalBank(overrides = {}) {
  return {
    me: {
      character_id: "c-alpha",
      name: "synthetic-alpha",
      balance_minor: 333,
      open_request_minor: 0,
      entries: [],
    },
    requests: [],
    receivable: [{ character_id: "c-alpha", name: "synthetic-alpha" }],
    members: null,
    ...overrides,
  };
}

function renderPersonal(props = {}) {
  return renderToStaticMarkup(
    h(PersonalBankView, {
      guild: GUILD,
      role: "member",
      state: STATE,
      bank: personalBank(),
      readOnly: false,
      ...props,
    }),
  );
}

test("bank shows exactly two tabs", () => {
  const split = renderBank({ tab: "split" });
  const tabs = chunk(split, "tab-nav");
  const labels = linkLabels(tabs);
  assert.equal(labels.length, 2);
  assert.deepEqual(labels, ["내 은행", "길드 은행"]);
  assert.doesNotMatch(tabs, /정산 내역/);
  assert.doesNotMatch(tabs, /개인 은행/);
  assert.doesNotMatch(tabs, /검산/);
  const ledger = renderBank({ tab: "ledger", data: bankData([row("합성-입출금-줄")]) });
  const ledgerTabs = chunk(ledger, "tab-nav");
  assert.match(ledgerTabs, /aria-current="page"[^>]*>길드 은행</);
});

test("each chip filters", () => {
  const chips = [
    ["split", "분배", "bank-table", "합성-분배-줄"],
    ["sales", "판매", "sales-table", "합성-판매-줄"],
    ["ledger", "입출금", "ledger-table", "합성-입출금-줄"],
    ["support", "지원", "support-table", "합성-지원-줄"],
    ["warehouse", "창고", "warehouse-table", "합성-창고-줄"],
  ];
  for (const [id, label, tableId, line] of chips) {
    const html = renderBank({ tab: id, data: bankData([row(line)]) });
    const nav = chunk(html, "bank-chips");
    const current = [...nav.matchAll(/<a\b([^>]*)>([^<]*)<\/a>/g)].filter((match) =>
      /\saria-current="page"/.test(match[1]),
    );
    assert.equal(current.length, 1, id);
    assert.equal(current[0][2], label);
    assert.match(current[0][1], new RegExp(`tab=${id}`));
    assert.match(html, new RegExp(`id="${tableId}"`));
    assert.match(html, new RegExp(line));
  }
  const hit = renderBank({ tab: "split", frame: { game: "hit2" } });
  assert.doesNotMatch(chunk(hit, "bank-chips"), /지원/);
});

test("old tab urls land on tab and chip", () => {
  const guildChips = ["split", "sales", "ledger", "support", "warehouse"];
  for (const role of ["member", "operator", "approver"]) {
    for (const tab of guildChips) {
      const view = resolveView({ area: "bank", tab }, role, null);
      assert.equal(view.area, "bank");
      assert.equal(view.tab, tab);
      assert.equal(bankScreenTab(tab), "split");
    }
    const personal = resolveView({ area: "bank", tab: "personal" }, role, null);
    assert.equal(personal.area, "bank");
    assert.equal(personal.tab, "personal");
    assert.equal(bankScreenTab("personal"), "personal");
    const checks = resolveView({ area: "bank", tab: "checks" }, role, null);
    assert.equal(checks.area, "memo");
    const bare = resolveView({ tab: "checks" }, role, null);
    assert.equal(bare.area, "memo");
  }
  const unknown = resolveView({ area: "bank", tab: "합성-없는-탭" }, "member", null);
  assert.equal(unknown.area, "bank");
  assert.equal(unknown.tab, "split");
  const hitSupport = resolveView({ area: "bank", tab: "support" }, "member", { game: "hit2" });
  assert.equal(hitSupport.area, "bank");
  assert.equal(hitSupport.tab, "split");
});

test("checks moved to memo review for staff only", () => {
  for (const tab of ["split", "sales", "ledger", "support", "warehouse"]) {
    const html = renderBank({
      tab,
      data: bankData([row(`합성-${tab}-줄`)]),
      role: "operator",
    });
    assert.doesNotMatch(html, /검산/);
  }
  const checks = [
    row("합성-검산-갑", { amount_minor: 8888, note: "합성-근거-갑" }),
    row("합성-검산-을", { amount_minor: 7777, note: "합성-근거-을" }),
  ];
  const data = { kind: "memo", notes: [], reviews: [], checks };
  for (const role of ["operator", "approver"]) {
    const html = renderToStaticMarkup(h(MemoArea, { role, data }));
    const review = chunk(html, "review");
    assert.match(review, /id="checks"/);
    assert.match(review, /검산은 원장이 아니에요/);
    assert.match(review, /합성-검산-갑/);
    assert.match(review, /합성-검산-을/);
    assert.doesNotMatch(review, /8888/);
    assert.doesNotMatch(review, /7777/);
  }
  const member = renderToStaticMarkup(h(MemoArea, { role: "member", data }));
  assert.doesNotMatch(member, /검산/);
  assert.doesNotMatch(member, /id="checks"/);
  assert.doesNotMatch(member, /합성-검산-갑/);
  assert.doesNotMatch(member, /합성-검산-을/);
});

test("member 내 은행 has no other member name", async () => {
  const store = createFixtureStore();
  const memberSession = await store.sessionForRole("g-zeus", "member");
  const memberBank = await store.bankPersonal("g-zeus", memberSession.userId);
  const memberHtml = renderPersonal({ role: "member", bank: memberBank });
  const mine = memberBank.me.name;
  for (const other of ROSTER.map((row) => row.name).filter((name) => name !== mine)) {
    assert.ok(!memberHtml.includes(other), other);
  }
  assert.doesNotMatch(memberHtml, /id="bank-members"/);
  const operatorSession = await store.sessionForRole("g-zeus", "operator");
  const operatorBank = await store.bankPersonal("g-zeus", operatorSession.userId);
  const operatorHtml = renderPersonal({ role: "operator", bank: operatorBank });
  assert.match(operatorHtml, /id="bank-members"/);
});

test("more than five rows fold", () => {
  const seven = Array.from({ length: 7 }, (_, index) => row(`합성-표-${index + 1}`, { id: `r-${index + 1}` }));
  const folded = renderToStaticMarkup(h(BankTable, { id: "bank-table", rows: seven, empty: "없음" }));
  assert.match(folded, /합성-표-1/);
  assert.match(folded, /합성-표-5/);
  assert.match(folded, /합성-표-6/);
  assert.match(folded, /합성-표-7/);
  assert.match(folded, /data-folded="true"/);
  assert.match(folded, /더 보기 \(2\)/);
  const five = seven.slice(0, 5);
  const exact = renderToStaticMarkup(h(BankTable, { id: "bank-table", rows: five, empty: "없음" }));
  assert.doesNotMatch(exact, /더 보기/);
  const entries = Array.from({ length: 7 }, (_, index) => ({
    id: `e-${index + 1}`,
    date: "2026-11-23",
    kind: "credit",
    amount_minor: 1000 + index + 1,
    confirmed: true,
  }));
  const personal = renderPersonal({
    bank: personalBank({ me: { ...personalBank().me, entries } }),
  });
  assert.match(personal, /더 보기 \(2\)/);
  assert.match(personal, /data-folded="true"/);
  assert.match(personal, /1,001/);
  assert.match(personal, /1,007/);
  assert.doesNotMatch(personal, /1001/);
  assert.doesNotMatch(personal, /1007/);
});

test("withdraw form opens as a sheet", () => {
  const html = renderPersonal({ readOnly: false });
  assert.match(html, />출금 요청</);
  assert.match(html, /<dialog id="withdraw-sheet"/);
  const sheet = chunk(html, "withdraw-sheet");
  assert.match(sheet, /id="withdraw-form"/);
  assert.match(sheet, /action="\/g\/g-zeus\/withdrawals"/);
  assert.match(sheet, /name="amount_minor"/);
  assert.match(sheet, /name="receive_character"/);
  const locked = renderPersonal({ readOnly: true });
  assert.doesNotMatch(locked, />출금 요청</);
  assert.doesNotMatch(locked, /id="withdraw-sheet"/);
  assert.doesNotMatch(locked, /id="withdraw-form"/);
});

test("week note is an info popover", () => {
  const split = renderBank({
    tab: "split",
    data: bankData([row("합성-미확인-줄", { date: "2026-11-23" })]),
  });
  const note = chunk(split, "week-unverified");
  assert.match(note, /^<details\b/);
  assert.match(note, /<summary>ⓘ<\/summary>/);
  const sales = renderBank({
    tab: "sales",
    data: bankData([row("합성-미확인-줄", { date: "2026-11-23" })]),
  });
  assert.equal(chunk(sales, "week-unverified"), "");
});

test("375px one column and desktop footers at the bottom", () => {
  const style = readFileSync(new URL("./Bank.module.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const media = [...style.matchAll(/@media\s*\(\s*max-width:\s*(\d+)px\s*\)/g)];
  assert.ok(media.length >= 1);
  for (const match of media) {
    assert.ok(Number(match[1]) <= 760, match[1]);
    const start = match.index;
    const block = style.slice(start, style.indexOf("}", style.indexOf("{", start) + 1) + 1);
    const phone = style.slice(start);
    assert.match(phone, /grid-template-columns:\s*(minmax\(0,\s*1fr\)|1fr)/);
    void block;
  }
  for (const match of style.matchAll(/(?:^|[;{\s])(?:min-)?width:\s*(\d+)px/g)) {
    assert.ok(Number(match[1]) <= 375, `fixed width ${match[1]}px`);
  }
  assert.match(style, /\.board\s*\{[^}]*align-items:\s*stretch/);
  assert.match(style, /\.card\s*\{[^}]*display:\s*flex;\s*flex-direction:\s*column/);
  assert.match(style, /\.more[\s\S]*?margin-top:\s*auto/);
  assert.match(style, /\.withdraw[\s\S]*?margin-top:\s*auto/);
});

const SPLIT_BLOCK = cleanBlock({
  id: "split",
  screen: "bank/split",
  decision: "keep",
  tab: "합성 분배",
  cells: "A1:C4",
  header: ["이름", "몫"],
  rows: [["synthetic-alpha", 41950], ["합계", 41950]],
  own: true,
});
const SALES_BLOCK = cleanBlock({
  id: "sales",
  screen: "bank/sales",
  decision: "keep",
  tab: "합성 판매",
  cells: "A1:B2",
  header: ["아이템", "금액"],
  rows: [["합성-아이템", 30000]],
  own: true,
});
const MEMBER_BOUND = {
  blocks: [SPLIT_BLOCK, SALES_BLOCK],
  sourceOnly: [],
  memberScope: cleanMemberScope({ character: true, hidden_screens: [] }),
};
const STAFF_BOUND = { blocks: [SPLIT_BLOCK, SALES_BLOCK], sourceOnly: [], memberScope: null };
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

function boundNote(screen, bound) {
  return renderToStaticMarkup(
    h(BoundSheets, { blocks: bound.blocks, sourceOnly: bound.sourceOnly, memberScope: bound.memberScope, screen }),
  );
}

function areaHtml(area, bound, role = "operator") {
  const screen = area === "bank" ? "bank/split" : area;
  const sheets = boundNote(screen, bound);
  if (area === "bank") {
    return (
      renderBank({
        tab: "split",
        role,
        bound,
        data: bankData([row("합성-분배-줄", { amount_minor: 12000 })]),
      }) + sheets
    );
  }
  if (area === "home") {
    return (
      renderToStaticMarkup(
        h(HomeArea, {
          guild: GUILD,
          role,
          state: { ...STATE, area: "home", tab: "" },
          data: { chips: { bank_minor: 0 }, items: [] },
          emptyFrame: false,
        }),
      ) + sheets
    );
  }
  if (area === "memo") {
    return renderToStaticMarkup(h(MemoArea, { role, data: { kind: "memo", notes: [], reviews: [], checks: [] } })) + sheets;
  }
  if (area === "bid") {
    return (
      renderToStaticMarkup(
        h(BidView, {
          guild: GUILD,
          role,
          state: { ...STATE, area: "bid", tab: "" },
          auctions: [],
          loot: [],
          characterId: "",
          bidEligibility: "participants",
        }),
      ) + sheets
    );
  }
  return sheets;
}

test("guild bank amounts use thousands commas", () => {
  const html = renderBank({
    tab: "split",
    data: {
      kind: "bank",
      totals: { guild_bank_minor: 41950, remainder_minor: -50, posted_in_range_minor: 42000 },
      rows: [row("합성-분배-줄", { amount_minor: 12000 }), row("합성-분배-줄2", { id: "r-2", amount_minor: 30000 })],
    },
  });
  for (const [bare, grouped] of [
    [41950, "41,950"],
    [42000, "42,000"],
    [12000, "12,000"],
    [30000, "30,000"],
  ]) {
    assert.equal(html.includes(grouped), true, grouped);
    assert.equal(html.includes(String(bare)), false, `bare ${bare}`);
  }
  assert.match(html, /−50/);
  assert.equal(formatNumber(41950), "41,950");
});

test("split and sales card heads link to 원본 보기 when a block is bound", () => {
  const split = renderBank({ tab: "split", bound: STAFF_BOUND, data: bankData([row("합성-분배-줄", { amount_minor: 12000 })]) });
  const splitLinks = chunk(split, "bank-split-source-links");
  assert.match(text(splitLinks), /원본에서 보기 합성 분배 A1:C4/);
  assert.match(splitLinks, /#sheet=%ED%95%A9%EC%84%B1%20%EB%B6%84%EB%B0%B0/);
  const sales = renderBank({ tab: "sales", bound: STAFF_BOUND, data: bankData([row("합성-판매-줄", { amount_minor: 30000 })]) });
  assert.match(text(chunk(sales, "bank-sales-source-links")), /원본에서 보기 합성 판매 A1:B2/);
  const ledger = renderBank({ tab: "ledger", bound: STAFF_BOUND, data: bankData([row("합성-입출금-줄")]) });
  assert.equal(chunk(ledger, "bank-split-source-links"), "");
  assert.equal(chunk(ledger, "bank-sales-source-links"), "");
  const empty = renderBank({ tab: "split" });
  assert.equal(chunk(empty, "bank-split-source-links"), "");
});

test("no screen draws BoundSheets cards; 원본 보기 keeps the grid; member bank keeps the D96 note", () => {
  assert.equal(sheetCardsShown("bank/split"), false);
  assert.equal(sheetCardsShown("home"), false);
  assert.equal(sheetCardsShown("guild/roster"), false);
  for (const area of ["bank", "home", "memo", "bid"]) {
    const html = areaHtml(area, STAFF_BOUND);
    assert.doesNotMatch(html, /id="bound-sheets"/, `${area}: no bound-sheets`);
    assert.doesNotMatch(html, /class="card bound-sheet"/, `${area}: no bound-sheet card`);
    assert.doesNotMatch(html, /시트 결과/, `${area}: no 시트 결과 badge`);
  }
  const source =
    renderToStaticMarkup(
      h(SourceTabs, { guild: GUILD, tabs: [], grids: sheetGrids(STAFF_BOUND, { staff: true }), memberScope: null }),
    ) + boundNote("guild/source", STAFF_BOUND);
  assert.match(source, /id="source-sheets"/);
  assert.match(source, /<table/);
  assert.match(source, /synthetic-alpha/);
  assert.doesNotMatch(source, /id="bound-sheets"/);
  const memberBank = areaHtml("bank", MEMBER_BOUND, "member");
  assert.match(text(memberBank), /시트 표는 내 캐릭터 줄만 보여요/);
  assert.match(memberBank, /id="bound-member-note"/);
  assert.doesNotMatch(memberBank, /id="bound-sheets"/);
  assert.doesNotMatch(memberBank, /class="card bound-sheet"/);
  for (const other of ["synthetic-bravo", "synthetic-charlie", "synthetic-delta"]) {
    assert.equal(memberBank.includes(other), false, other);
  }
  const noteOnly = renderToStaticMarkup(
    h(BoundSheets, { blocks: [SPLIT_BLOCK], screen: "bank/split", memberScope: MEMBER_BOUND.memberScope }),
  );
  assert.match(text(noteOnly), /시트 표는 내 캐릭터 줄만 보여요/);
  assert.doesNotMatch(noteOnly, /<table/);
  assert.doesNotMatch(noteOnly, /synthetic-alpha/);
});

