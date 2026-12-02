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
