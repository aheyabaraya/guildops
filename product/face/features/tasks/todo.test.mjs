import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { TodoList } = await import("./view.js");
const { createFixtureStore } = await import("../../lib/data/fixture.js");
const { ACTOR } = await import("../../lib/fixture.js");

function render(props) {
  return renderToStaticMarkup(
    h(TodoList, {
      guild: "g-test",
      state: { period: "7d" },
      inbox: {},
      pendingRuns: [],
      candidates: [],
      runLines: [],
      roster: [],
      ...props,
    }),
  );
}

function groupsOf(html) {
  return [...html.matchAll(/data-todo-group="([^"]+)"/g)].map((row) => row[1]);
}

test("operator to-do puts withdrawals, deliveries, candidates and waiting drafts in one list", () => {
  const html = render({
    role: "operator",
    inbox: {
      withdrawals_open: [{ id: 1, name: "synthetic-alpha", receive_name: "synthetic-bravo", amount_minor: 1000 }],
      deliveries_open: [{ auction_id: "a-syn", item: "synthetic-ring", winner: "synthetic-alpha" }],
      auctions_to_close: [],
      deliveries_done: [],
      withdrawals_unconfirmed: [],
      opening_batches: [],
    },
    candidates: [{ name: "synthetic-cand-a" }, { name: "synthetic-cand-b" }],
    pendingRuns: [
      {
        id: "r-wait",
        status: "draft",
        createdByMe: true,
        boss: "합성 보스",
        totalMinor: 100,
        remainderMinor: 0,
        rosterStatus: "confirmed",
      },
    ],
  });
  assert.match(html, /id="tasks-area"/);
  assert.equal((html.match(/<h1>할 일<\/h1>/g) || []).length, 1);
  assert.deepEqual(groupsOf(html), ["withdrawals", "deliveries", "candidates", "waiting"]);
  assert.equal(html.includes('data-todo-group="auctions"'), false);
  assert.equal(html.includes("approve-desk"), false);
});

test("empty groups are not drawn and an empty list says 할 일이 없어요", () => {
  const html = render({ role: "operator" });
  assert.equal(groupsOf(html).length, 0);
  assert.equal((html.match(/<h1>할 일<\/h1>/g) || []).length, 1);
  assert.equal((html.match(/할 일이 없어요/g) || []).length, 1);
  assert.equal(html.includes("기다리는 출금 요청이 없어요"), false);
  assert.equal(html.includes("미확인 0건"), false);
  assert.equal(html.includes("전달할 아이템이 없어요"), false);
});

test("approval card shows author, total, per-person split and two buttons", () => {
  const html = render({
    role: "approver",
    pendingRuns: [
      {
        id: "r-other",
        status: "draft",
        createdByMe: false,
        boss: "합성 침공",
        date: "2026-11-23",
        totalMinor: 30000,
        remainderMinor: 0,
        method: "equal_split",
        rosterStatus: "confirmed",
      },
    ],
    runLines: [
      {
        runId: "r-other",
        lines: [
          { characterId: "c-alpha", amount: 7500, kind: "credit" },
          { characterId: "c-bravo", amount: 7500, kind: "credit" },
          { characterId: "c-charlie", amount: 7500, kind: "credit" },
          { characterId: "c-delta", amount: 7500, kind: "credit" },
          { characterId: null, amount: 0, kind: "remainder" },
        ],
      },
    ],
    roster: [
      { id: "c-alpha", name: "synthetic-alpha" },
      { id: "c-bravo", name: "synthetic-bravo" },
      { id: "c-charlie", name: "synthetic-charlie" },
      { id: "c-delta", name: "synthetic-delta" },
    ],
  });
  assert.equal((html.match(/<h1>할 일<\/h1>/g) || []).length, 1);
  assert.match(html, /총무가 만듦/);
  assert.match(html, /30,000 → 4명 각 7,500/);
  assert.match(html, /길드 잔여 0/);
  assert.match(html, /synthetic-alpha/);
  assert.match(html, /synthetic-bravo/);
  assert.match(html, /synthetic-charlie/);
  assert.match(html, /synthetic-delta/);
  assert.equal((html.match(/7,500/g) || []).length >= 5, true);
  assert.match(html, /은행에 반영해요/);
  assert.match(html, /돌려보내요/);
  assert.match(html, /name="run_id"/);
  assert.match(html, /action="\/g\/g-test\/reject"/);
  assert.match(html, /required/);
});

test("approval card names the author, own drafts, and the role fallback", () => {
  const named = render({
    role: "approver",
    pendingRuns: [
      {
        id: "r-named",
        status: "draft",
        createdByMe: false,
        author_name: "synthetic-zeus-bravo",
        boss: "합성 침공",
        date: "2026-11-23",
        totalMinor: 100,
        remainderMinor: 0,
        rosterStatus: "confirmed",
      },
    ],
  });
  assert.match(named, /synthetic-zeus-bravo가 만듦/);
  assert.equal(named.includes("총무가 만듦"), false);

  const hangul = render({
    role: "approver",
    pendingRuns: [
      {
        id: "r-hangul",
        status: "draft",
        createdByMe: false,
        authorName: "합성길드원",
        boss: "합성 침공",
        rosterStatus: "confirmed",
      },
    ],
  });
  assert.match(hangul, /합성길드원이 만듦/);

  const mine = render({
    role: "approver",
    pendingRuns: [
      {
        id: "r-mine",
        status: "draft",
        createdByMe: true,
        author_name: "synthetic-zeus-bravo",
        boss: "합성 보스",
        rosterStatus: "confirmed",
      },
    ],
  });
  assert.match(mine, /내가 만든 초안/);
  assert.equal(mine.includes("synthetic-zeus-bravo가 만듦"), false);

  const fallback = render({
    role: "approver",
    pendingRuns: [
      {
        id: "r-role",
        status: "draft",
        createdByMe: false,
        boss: "합성 침공",
        date: "2026-11-23",
        rosterStatus: "confirmed",
      },
    ],
  });
  assert.match(fallback, /총무가 만듦/);
});

test("author sees the D16 sentence instead of buttons, and only when a draft exists", () => {
  const own = render({
    role: "approver",
    pendingRuns: [
      {
        id: "r-mine",
        status: "draft",
        createdByMe: true,
        boss: "합성 보스",
        totalMinor: 100,
        remainderMinor: 0,
        rosterStatus: "confirmed",
      },
    ],
  });
  assert.match(own, /직접 만든 초안은 다른 승인자가 반영해요/);
  assert.equal(own.includes("은행에 반영해요"), false);
  const empty = render({ role: "approver" });
  assert.equal(empty.includes("직접 만든 초안은 다른 승인자가 반영해요"), false);
  assert.equal(empty.includes("초안을 만든 사람은 승인할 수 없어요"), false);
});

test("roster draft has no approve button", () => {
  const html = render({
    role: "approver",
    pendingRuns: [
      {
        id: "r-draft",
        status: "draft",
        createdByMe: false,
        boss: "합성 보스",
        totalMinor: 100,
        remainderMinor: 0,
        rosterStatus: "draft",
      },
    ],
  });
  assert.match(html, /명단 확정 전이라 아직 반영할 수 없어요/);
  assert.equal(html.includes('action="/g/g-test/approve"'), false);
});

test("member gets no to-do markup", () => {
  assert.equal(render({ role: "member" }), "");
});

test("opening batch line puts a dot between the count and the amount", () => {
  const html = render({
    role: "approver",
    inbox: {
      opening_batches: [{ id: 1, source: "sheet", lines: 1, total_minor: 150, created_by_me: false }],
    },
  });
  assert.match(html, /1명 · 150/);
});

test("long groups fold after five rows", () => {
  const html = render({
    role: "operator",
    inbox: {
      withdrawals_open: Array.from({ length: 7 }, (_, index) => ({
        id: index + 1,
        name: `synthetic-w-${index}`,
        receive_name: "synthetic-bravo",
        amount_minor: 100,
      })),
    },
  });
  const groupAt = html.indexOf('data-todo-group="withdrawals"');
  const moreAt = html.indexOf("data-more", groupAt);
  assert.ok(moreAt > groupAt);
  const visible = html.slice(groupAt, moreAt);
  assert.equal((visible.match(/data-withdrawal=/g) || []).length, 5);
  assert.match(html, /더 보기 \(2\)/);
  assert.match(html, /접기/);
});

test("runLinesRead returns lines for staff only", async () => {
  const store = createFixtureStore();
  const staff = await store.runLinesRead({ guildId: "g-zeus", userId: ACTOR.approver, runIds: ["run-seed-draft"] });
  assert.equal(staff.length, 1);
  assert.equal(staff[0].runId, "run-seed-draft");
  assert.equal(staff[0].lines.length, 3);
  assert.equal(staff[0].lines.filter((line) => line.kind === "credit").length, 2);
  const member = await store.runLinesRead({ guildId: "g-zeus", userId: ACTOR.member, runIds: ["run-seed-draft"] });
  assert.deepEqual(member, []);
});
