// UI-15 (D110 P1-3): 은행관리 is two tabs (내 은행 / 길드 은행) plus filter chips.
// The shipped screens are BankArea, PersonalBankView, BankTable, MemoArea, resolveView.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { BankArea } = await import("./view.js");
const { PersonalBankView } = await import("./personal.js");
const { BankTable } = await import("./client/BankTable.js");
const { MemoArea } = await import("../memo/view.js");
const { bankScreenTab, resolveView } = await import("../../lib/query.js");
const { createFixtureStore } = await import("../../lib/data/fixture.js");
const { ROSTER } = await import("../../lib/fixture.js");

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
  assert.match(personal, /1001/);
  assert.match(personal, /1007/);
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
