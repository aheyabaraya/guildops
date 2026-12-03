// P0-4 (D110 §3.1): 내 현황 shows my balance once, one list of this period's lines that open to their calculation,
// the open-bids card only when there is one, whole names, thousands separators, and no other member's name.
// The screen is the shipped HomeArea; the line basis is the shipped loader on the fixture face_read.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { HomeArea, combatLine } = await import("./view.js");
const { homeLedger, balanceNote, shareDetail } = await import("./ledger.js");
const { loadHomeBasis, withHomeBasis } = await import("./basis.js");
const { createFixtureStore } = await import("../../lib/data/fixture.js");
const { faceRead } = await import("../../lib/data/read.js");
const { ROSTER } = await import("../../lib/fixture.js");

const LONG_BOSS = "합성 보스 아주 긴 이름의 주말 연합 침공 2차";

function homeData(overrides = {}) {
  return {
    kind: "home",
    chips: { share_minor: 10500, bank_minor: 10500, attend_count: 2, open_bids: 0 },
    combat: { value: 12000, measured_at: null },
    raids: [
      { event_id: "e-1", date: "2026-12-02", boss: LONG_BOSS, attended: true, state: "posted", share_minor: 7500 },
      { event_id: "e-2", date: "2026-12-01", boss: "합성 보스 B", attended: true, state: "posted", share_minor: 3000 },
      { event_id: "e-3", date: "2026-12-01", boss: "합성 보스 C", attended: true, state: "calculated", share_minor: null },
      { event_id: "e-4", date: "2026-11-30", boss: "합성 보스 D", attended: false, state: "posted", share_minor: null },
    ],
    items: [],
    bank_lines: [
      { date: "2026-12-02", label: "credit", amount_minor: 7500 },
      { date: "2026-12-01", label: "credit", amount_minor: 3000 },
    ],
    line_basis: {
      events: [
        { event_id: "e-1", attendees: 4 },
        { event_id: "e-2", attendees: 3 },
        { event_id: "e-3", attendees: 5 },
      ],
      runs: [
        { id: "r-1", date: "2026-12-02", label: LONG_BOSS, state: "posted", amount_minor: 30002, method: "equal_split" },
        { id: "r-2", date: "2026-12-01", label: "합성 보스 B", state: "posted", amount_minor: 12000, method: "combat_power" },
        { id: "r-3", date: "2026-12-01", label: "합성 보스 C", state: "calculated", amount_minor: null, method: "equal_split" },
      ],
    },
    ...overrides,
  };
}

function render(data, props = {}) {
  return renderToStaticMarkup(
    h(HomeArea, { guild: "g-zeus", role: "member", state: { period: "7d" }, data, emptyFrame: false, ...props }),
  );
}

function visible(html) {
  return html.replace(/<[^>]+>/g, " ");
}

function count(haystack, needle) {
  return haystack.split(needle).length - 1;
}

test("the balance figure is shown once, with a thousands separator", () => {
  const html = render(homeData());
  assert.match(html, /id="home-balance"[^>]*>10,500</);
  assert.equal(count(visible(html), "10,500"), 1, "지금 잔액 and 기간 내 몫 must not show the same number twice");
  assert.doesNotMatch(html, /기간 내 몫/);
  assert.doesNotMatch(visible(html), /10500/);
  assert.match(html, /\+7,500/);
  assert.match(html, /\+3,000/);
  assert.match(html, /전투력 · 12,000/);
});

test("numbers: thousands, a sign on ledger amounts, U+2212 for minus, no sign on 0", async () => {
  const { won, signedWon } = await import("./ledger.js");
  assert.equal(won(10500), "10,500");
  assert.equal(won(-50), "\u221250");
  assert.equal(signedWon(10500), "+10,500");
  assert.equal(signedWon(-1500), "\u22121,500");
  assert.equal(signedWon(0), "0");
});

test("a different period share is said once under the balance", () => {
  assert.equal(balanceNote(10500, 10500), "모두 이 기간에 들어온 몫이에요");
  assert.equal(balanceNote(13500, 10500), "이 기간 +10,500");
  assert.equal(balanceNote(0, 0), "");
  const html = render(homeData({ chips: { share_minor: 10500, bank_minor: 13500, attend_count: 2, open_bids: 0 } }));
  assert.match(html, /id="home-balance"[^>]*>13,500</);
  assert.match(html, /id="home-balance-note"[^>]*>이 기간 \+10,500</);
});

test("no 「왜 이 숫자예요」 hint and no 「이 줄로 물어요」 button", () => {
  const html = render(homeData());
  assert.doesNotMatch(html, /왜 이 숫자예요/);
  assert.doesNotMatch(html, /이 줄로 물어요/);
  assert.doesNotMatch(html, /줄을 눌러요/);
});

test("one ledger list: a posted share is not listed again as its ledger credit; other lines stay", () => {
  const lines = homeLedger(
    homeData({
      bank_lines: [
        { date: "2026-12-02", label: "credit", amount_minor: 7500 },
        { date: "2026-12-01", label: "credit", amount_minor: 3000 },
        { date: "2026-12-01", label: "withdrawal", amount_minor: -500 },
        { date: "2026-11-29", label: "credit", amount_minor: 200 },
      ],
    }),
  );
  assert.deepEqual(
    lines.map((line) => [line.title, line.amount]),
    [
      [LONG_BOSS, 7500],
      ["합성 보스 B", 3000],
      ["합성 보스 C", null],
      ["출금", -500],
      ["분배", 200],
    ],
  );
  const html = render(homeData());
  assert.equal(count(html, 'id="my-ledger"'), 1);
  assert.doesNotMatch(html, /id="my-bank"|id="my-raids"|role="tablist"/);
  assert.doesNotMatch(html, /합성 보스 D/, "an event I did not attend is not my money line");
});

test("a line opens to its calculation: budget ÷ head count = my share, the remainder, and the approval", () => {
  const html = render(homeData());
  const first = html.slice(html.indexOf('data-line="event-e-1"'), html.indexOf('data-line="event-e-2"'));
  assert.match(first, /<details/);
  assert.match(first, /<summary/);
  assert.match(first, /30,002 ÷ 4명 = 7,500/);
  assert.match(first, /참여 4명/);
  assert.match(first, /나누고 남은 금액\(2\)은 길드 잔여로 갔어요/);
  assert.match(first, /승인자가 승인한 뒤 은행에 반영됐어요/);
});

test("a non-even split lists its parts and never claims a division", () => {
  const html = render(homeData());
  const second = html.slice(html.indexOf('data-line="event-e-2"'), html.indexOf('data-line="event-e-3"'));
  assert.doesNotMatch(second, /÷/);
  assert.match(second, /보상 12,000 · 방식 전투력 · 내 몫 3,000/);
  assert.match(second, /참여 3명/);
  // 엔빵 whose posted share does not equal budget ÷ head count: no formula either.
  const off = shareDetail({ share: 33, budget: 33, attendees: 3, method: "엔빵", posted: true });
  assert.equal(off.formula, "");
  assert.deepEqual(off.parts, ["보상 33", "방식 엔빵", "내 몫 33"]);
});

test("a line waiting on approval shows no amount", () => {
  const html = render(homeData());
  const third = html.slice(html.indexOf('data-line="event-e-3"'));
  assert.match(third, /계산됨 · 승인 대기/);
  assert.match(third, /승인 전 금액은 보이지 않아요/);
  assert.doesNotMatch(third.slice(0, third.indexOf("</li>")), /\d,\d{3}/);
});

test("names are whole: no ellipsis in the markup and no truncating style on the home screen", () => {
  const html = render(homeData());
  assert.ok(html.includes(LONG_BOSS));
  assert.doesNotMatch(html, /…/);
  const style = readFileSync(new URL("./Home.module.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.doesNotMatch(style, /ellipsis/);
  assert.doesNotMatch(style, /white-space:\s*nowrap/);
  assert.doesNotMatch(html, /class="main"/, "the global .row .main rule truncates; the home lines do not use it");
});

test("the open-bids card is hidden at 0 and shown with its link when there is one", () => {
  const none = render(homeData());
  assert.doesNotMatch(none, /id="home-bids"/);
  assert.doesNotMatch(none, /입찰해요/);
  assert.doesNotMatch(none, /0건/);
  const one = render(
    homeData({
      chips: { share_minor: 10500, bank_minor: 10500, attend_count: 2, open_bids: 1 },
      items: [{ auction_id: "a-1", item: "합성 반지", status: "open", grade: null, price_minor: null }],
    }),
  );
  assert.match(one, /id="home-bids"/);
  assert.match(one, /열린 입찰 1건/);
  assert.match(one, /합성 반지/);
  assert.match(one, /href="[^"]*area=bid[^"]*"[^>]*>입찰해요</);
});

test("375px: the board is one column and nothing has a fixed width wider than the phone", () => {
  const style = readFileSync(new URL("./Home.module.css", import.meta.url), "utf8");
  const phone = style.slice(style.indexOf("@media (max-width: 760px)"));
  assert.match(phone, /\.board\s*{\s*grid-template-columns:\s*minmax\(0, 1fr\);/);
  for (const match of style.matchAll(/(?:^|[;{\s])(?:min-)?width:\s*(\d+)px/g)) {
    assert.ok(Number(match[1]) <= 375, `fixed width ${match[1]}px`);
  }
  assert.match(style, /\.title\s*{[^}]*overflow-wrap:\s*anywhere/);
});

test("member: the shipped loader on the fixture face_read gives head counts, and no other member's name", async () => {
  const store = createFixtureStore();
  const read = async (area, tab) =>
    (await faceRead({ store, guild: "g-zeus", area, tab, period: "7d", roleHint: "member" })).payload;
  const home = await read("home", null);
  assert.equal(home.role, "member");
  const basis = await loadHomeBasis({ read, bases: null });
  assert.ok(basis.events.length > 0);
  assert.ok(basis.events.every((row) => typeof row.attendees === "number"));
  const shown = withHomeBasis(home, basis);
  assert.equal(home.data.line_basis, undefined, "the cached payload is not changed");
  const html = render(shown.data, { role: "member" });
  for (const other of ROSTER.filter((row) => row.id !== "c-alpha").map((row) => row.name)) {
    assert.ok(!html.includes(other), `member home shows ${other}`);
  }
  assert.match(html, /참여 \d+명/);
});

test("a failed basis read leaves the lines without a formula; the screen still draws", async () => {
  const basis = await loadHomeBasis({
    read: async () => {
      throw new Error("down");
    },
  });
  assert.equal(basis, null);
  const html = render(homeData({ line_basis: undefined }));
  assert.doesNotMatch(html, /÷/);
  assert.match(html, /id="home-balance"/);
});

test("combat line keeps its 기준 time and shows thousands", () => {
  assert.equal(combatLine({ value: 1000, measured_at: "2026-11-30" }), "전투력 · 1,000 · 2026-11-30 기준");
  assert.equal(combatLine({ value: null, measured_at: null }), "전투력 · 아직 연결 전");
});

test("fixture flow: operator drafts 엔빵, roster confirmed, approver posts; every role's lines add up to its balance", async () => {
  const store = createFixtureStore();
  const made = await store.recordAttendance({
    guildId: "g-zeus",
    actorId: "u-zeus-op",
    boss: LONG_BOSS,
    contentKind: "boss",
    participants: ["c-alpha", "c-bravo", "c-charlie"],
    saleMinor: 30002,
    splitMethod: "equal_split",
  });
  await store.confirmRoster({ guildId: "g-zeus", actorId: "u-zeus-op", eventId: made.eventId });
  await store.approveAndPost({ guildId: "g-zeus", actorId: "u-zeus-ap", runId: made.runId, idemKey: "p04" });
  for (const role of ["member", "operator", "approver"]) {
    const read = async (area, tab) => (await faceRead({ store, guild: "g-zeus", area, tab, period: "7d", roleHint: role })).payload;
    const home = await read("home", null);
    const lines = homeLedger(withHomeBasis(home, await loadHomeBasis({ read, bases: null })).data);
    const sum = lines.reduce((total, line) => total + (line.amount || 0), 0);
    assert.equal(sum, home.data.chips.bank_minor, `${role}: lines ${sum} vs balance ${home.data.chips.bank_minor}`);
    const html = render(withHomeBasis(home, await loadHomeBasis({ read, bases: null })).data, { role });
    if (home.data.raids.some((row) => row.event_id === made.eventId && row.attended)) {
      assert.match(html, /30,002 ÷ 3명 = 10,000/, role);
      assert.match(html, /나누고 남은 금액\(2\)은 길드 잔여로 갔어요/, role);
    }
  }
  const memberRead = async (area, tab) =>
    (await faceRead({ store, guild: "g-zeus", area, tab, period: "7d", roleHint: "member" })).payload;
  const memberHome = await memberRead("home", null);
  const html = render(withHomeBasis(memberHome, await loadHomeBasis({ read: memberRead, bases: null })).data);
  assert.match(html, /30,002 ÷ 3명 = 10,000/);
  for (const other of ROSTER.filter((row) => row.id !== "c-alpha").map((row) => row.name)) assert.ok(!html.includes(other));
});

function manyRaids(n) {
  const raids = [];
  const events = [];
  const runs = [];
  const bank_lines = [];
  for (let i = 1; i <= n; i += 1) {
    const id = `e-row-${i}`;
    const date = `2026-12-${String(10 + i).padStart(2, "0")}`;
    const share = 1000 * i;
    raids.push({
      event_id: id,
      date,
      boss: `합성 보스 ${i}`,
      attended: true,
      state: "posted",
      share_minor: share,
    });
    events.push({ event_id: id, attendees: 2 });
    runs.push({
      id: `r-row-${i}`,
      date,
      label: `합성 보스 ${i}`,
      state: "posted",
      amount_minor: share * 2,
      method: "equal_split",
    });
    bank_lines.push({ date, label: "credit", amount_minor: share });
  }
  return { raids, bank_lines, line_basis: { events, runs } };
}

function wonItems(n) {
  return Array.from({ length: n }, (_, i) => ({
    auction_id: `a-won-${i + 1}`,
    item: `합성 아이템 ${i + 1}`,
    status: "won",
    grade: null,
    price_minor: null,
  }));
}

function cardHtml(html, id) {
  const start = html.indexOf(`id="${id}"`);
  assert.ok(start >= 0, `missing ${id}`);
  const from = html.lastIndexOf("<article", start);
  const close = html.indexOf("</article>", start);
  return html.slice(from, close + "</article>".length);
}

function firstUl(chunk) {
  const start = chunk.indexOf("<ul");
  const end = chunk.indexOf("</ul>", start);
  assert.ok(start >= 0 && end >= 0, "missing list");
  return chunk.slice(start, end + 5);
}

function moreDetails(chunk) {
  const mark = chunk.indexOf("더 보기");
  assert.ok(mark >= 0, "missing 더 보기");
  const start = chunk.lastIndexOf("<details", mark);
  let depth = 0;
  const re = /<(\/)?details\b/g;
  re.lastIndex = start;
  let m;
  while ((m = re.exec(chunk))) {
    if (m[1]) {
      depth -= 1;
      if (depth === 0) return chunk.slice(start, m.index + "</details>".length);
    } else {
      depth += 1;
    }
  }
  return chunk.slice(start);
}

const CARD_IDS = ["home-metric-bank", "home-ledger", "home-bids", "home-character", "my-items"];
const VOID = new Set(["br", "img", "input", "meta", "link", "hr", "area", "source"]);

function ancestors(html, id) {
  const at = html.indexOf(`id="${id}"`);
  const before = html.slice(0, at);
  const stack = [];
  const re = /<(\/)?([a-zA-Z][a-zA-Z0-9]*)([^>]*)>/g;
  let m;
  while ((m = re.exec(before))) {
    const name = m[2].toLowerCase();
    if (VOID.has(name) || (m[3] && m[3].trim().endsWith("/"))) continue;
    if (m[1]) {
      for (let i = stack.length - 1; i >= 0; i -= 1) {
        if (stack[i].name === name) {
          stack.length = i;
          break;
        }
      }
      continue;
    }
    const idMatch = m[3].match(/\sid="([^"]*)"/);
    const classMatch = m[3].match(/\sclass="([^"]*)"/);
    stack.push({ name, id: idMatch ? idMatch[1] : "", className: classMatch ? classMatch[1] : "" });
  }
  return stack;
}

test("ledger shows five lines then a more button", () => {
  const html = render(homeData(manyRaids(7)));
  const card = cardHtml(html, "home-ledger");
  assert.equal(count(firstUl(card), "data-line="), 5);
  assert.match(card, /더 보기 \(2\)/);
  const folded = moreDetails(card);
  assert.equal(count(folded, "data-line="), 2);
  assert.match(folded, /접기/);
});

test("items show five then more", () => {
  const html = render(homeData({ items: wonItems(6) }));
  const card = cardHtml(html, "my-items");
  assert.equal(count(firstUl(card), "<li"), 5);
  assert.match(card, /더 보기 \(1\)/);
  const folded = moreDetails(card);
  assert.equal(count(folded, "<li"), 1);
  assert.match(folded, /접기/);
});

test("items card is always present", () => {
  const html = render(homeData({ items: [] }));
  assert.match(html, /id="my-items"/);
  assert.match(cardHtml(html, "my-items"), /아직 낙찰한 아이템이 없어요/);
});

test("cards sit in one grid in reading order", () => {
  const none = render(homeData());
  const noneIds = [...none.matchAll(/id="(home-metric-bank|home-ledger|home-bids|home-character|my-items)"/g)].map(
    (m) => m[1],
  );
  assert.deepEqual(noneIds, ["home-metric-bank", "home-ledger", "home-character", "my-items"]);
  const one = render(
    homeData({
      chips: { share_minor: 10500, bank_minor: 10500, attend_count: 2, open_bids: 1 },
      items: [{ auction_id: "a-1", item: "합성 반지", status: "open", grade: null, price_minor: null }],
    }),
  );
  const ids = [...one.matchAll(/id="(home-metric-bank|home-ledger|home-bids|home-character|my-items)"/g)].map((m) => m[1]);
  assert.deepEqual(ids, CARD_IDS);
  assert.doesNotMatch(one, /class="primary"|class="side"/);
  for (const id of ids) {
    const stack = ancestors(one, id);
    const boardAt = stack.findIndex((node) => node.id === "my-home");
    assert.ok(boardAt >= 0, `${id} is inside my-home`);
    const wrappers = stack.slice(boardAt + 1);
    assert.ok(wrappers.length <= 1, `${id} sits in at most one cell group`);
    for (const wrap of wrappers) {
      assert.ok(!CARD_IDS.includes(wrap.id), `${id} is not nested in ${wrap.id}`);
    }
  }
});

test("css: desktop grid stretches and footers stick to the bottom", () => {
  const style = readFileSync(new URL("./Home.module.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const board = style.slice(style.indexOf(".board {"), style.indexOf(".board.withBids"));
  assert.match(board, /repeat\(3,\s*minmax\(0,\s*1fr\)\)/);
  assert.match(board, /align-items:\s*stretch/);
  assert.match(style, /\.card\s*{[^}]*flex-direction:\s*column/);
  assert.match(style, /margin-top:\s*auto/);
  const mid = style.slice(style.indexOf("@media (max-width: 1023px)"));
  assert.match(mid, /repeat\(2,\s*minmax\(0,\s*1fr\)\)/);
  const phone = style.slice(style.indexOf("@media (max-width: 760px)"));
  assert.match(phone, /\.board\s*{\s*grid-template-columns:\s*minmax\(0, 1fr\);/);
});

function cssRuleBody(style, selector) {
  const bodies = [];
  const re = /([^{}]+)\{([^}]+)\}/g;
  let m;
  while ((m = re.exec(style))) {
    const sel = m[1].replace(/\s+/g, " ").trim();
    if (sel === selector) bodies.push(m[2]);
  }
  return bodies.join("\n");
}

test("more opens rows right under the fifth", () => {
  const style = readFileSync(new URL("./Home.module.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const closed = cssRuleBody(style, ".more:not([open])");
  assert.match(closed, /margin-top:\s*auto/, "closed .more sticks the bar to the card foot");
  const opened = cssRuleBody(style, ".more[open]");
  assert.ok(opened, "missing .more[open]");
  assert.doesNotMatch(opened, /margin-top:\s*auto/, "open .more must not push extra rows to the foot");
  assert.match(opened, /padding-top:\s*0/, "open .more has no extra gap above extra rows");
  const summary = cssRuleBody(style, ".more[open] > summary");
  assert.match(summary, /margin-top:\s*auto/, "open .more summary (접기) sticks to the card foot");
  const moreFirst = cssRuleBody(style, ".more[open] .line:first-child");
  assert.match(moreFirst, /border-top:\s*1px\s+solid\s+var\(--line\)/, "expanded first row keeps the divider");
});
