import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);
const navStub = "data:text/javascript;charset=utf-8," + encodeURIComponent(`
export function useRouter() { return { refresh() {} }; }
`);
register(
  "data:text/javascript;charset=utf-8," +
    encodeURIComponent(`
export async function resolve(specifier, context, nextResolve) {
  if (specifier === "next/navigation") return { url: ${JSON.stringify(navStub)}, shortCircuit: true };
  return nextResolve(specifier, context);
}
`),
);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { BidView } = await import("./view.js");
const { recordEntriesFor, resolveView } = await import("../../lib/query.js");

function closedAuction(id) {
  return {
    id,
    item: `synthetic-${id}`,
    status: "closed",
    closedAt: "2026-11-23T00:00:00Z",
    startMinor: 100,
    results: [],
    bids: [],
  };
}

function openAuction(id) {
  return {
    id,
    item: `synthetic-${id}`,
    status: "open",
    closedAt: null,
    startMinor: 2000,
    results: [],
    bids: [],
  };
}

function render({ role = "operator", tab = "", auctions = [], loot = [] } = {}) {
  return renderToStaticMarkup(
    h(BidView, {
      guild: "g-zeus",
      role,
      state: { period: "7d", tab },
      auctions,
      loot,
      characterId: "c-alpha",
      bidEligibility: "participants",
    }),
  );
}

test("bid list has no empty howto heading and no open form", () => {
  const auctions = [openAuction("a-open"), closedAuction("a-closed")];
  for (const role of ["operator", "member"]) {
    const html = render({ role, tab: "", auctions });
    assert.equal(html.includes('id="bid-howto"'), false, role);
    assert.equal(html.includes("입찰 방법"), false, role);
    assert.equal(html.includes("직접 아이템 적기"), false, role);
    assert.equal(html.includes('id="auction-open"'), false, role);
    assert.equal(html.includes('id="auction-open-manual"'), false, role);
  }
});

test("record menu 입찰 열기 reaches the opening form", () => {
  const bid = recordEntriesFor("operator").find((row) => row[0] === "bid");
  assert.equal(bid[2], "open");
  assert.equal(resolveView({ area: "bid", tab: "open" }, "operator").tab, "open");
  assert.equal(resolveView({ area: "bid", tab: "open" }, "member").tab, "");
  assert.equal(resolveView({ area: "bid", tab: "open" }, "approver").tab, "");
  const html = render({ role: "operator", tab: "open", auctions: [openAuction("a-open"), closedAuction("a-closed")] });
  assert.match(html, /id="auction-open"/);
  assert.match(html, /입찰을 열어요/);
  assert.equal(html.includes("auction-open-manual"), false);
  const openAt = html.indexOf('id="auction-open"');
  const formHead = html.slice(html.lastIndexOf("<form", openAt), openAt);
  assert.equal(formHead.includes("<details"), false);
  assert.equal(html.includes("data-bid-state"), false);
});

test("member with tab open still sees the list", () => {
  const html = render({ role: "member", tab: "open", auctions: [openAuction("a-open")] });
  assert.equal(html.includes('id="auction-open"'), false);
  assert.match(html, /data-bid-state="open"/);
});

test("open auctions come before closed results", () => {
  const html = render({
    role: "member",
    auctions: [closedAuction("a-closed"), openAuction("a-open")],
  });
  const openAt = html.indexOf('data-bid-state="open"');
  const closedAt = html.indexOf('data-bid-state="closed"');
  assert.ok(openAt >= 0 && closedAt >= 0);
  assert.ok(openAt < closedAt);
});

test("rules sit inside each open card", () => {
  const html = render({
    role: "member",
    auctions: [openAuction("a-open"), closedAuction("a-closed")],
  });
  const openCard = html.slice(html.indexOf('id="auction-a-open"'), html.indexOf("</article>", html.indexOf('id="auction-a-open"')) + 10);
  const closedCard = html.slice(html.indexOf('id="auction-a-closed"'), html.indexOf("</article>", html.indexOf('id="auction-a-closed"')) + 10);
  assert.match(openCard, /data-bid-rules/);
  assert.match(openCard, /마감 전에는 남의 입찰이 안 보여요/);
  assert.equal(closedCard.includes("data-bid-rules"), false);
  assert.equal(closedCard.includes("마감 전에는 남의 입찰이 안 보여요"), false);
});

test("closed results fold after five", () => {
  const html = render({
    role: "member",
    auctions: Array.from({ length: 7 }, (_, index) => closedAuction(`c${index}`)),
  });
  assert.match(html, /더 보기 \(2\)/);
});

test("listed hint for the operator only", () => {
  const loot = [{ id: 99, itemName: "synthetic-wait-ore", grade: "희귀" }];
  const operator = render({ role: "operator", loot });
  assert.match(operator, /id="listed-hint"/);
  assert.match(operator, /tab=open/);
  const member = render({ role: "member", loot });
  assert.equal(member.includes('id="listed-hint"'), false);
});
