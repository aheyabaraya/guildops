// P0-5 (UI redesign 2026-12-03 §3.11, min 2026-12-03 incl. Q5 / D110): the closed auction card leads with one result
// sentence and, when B11 skipped someone (D99), who and why; an auction decided without a draw has no draw box at all;
// a drawn auction keeps the D54 proof but folded (first 8 hash characters + copy, full values inside); the correction
// form sits behind 「⋯」; the rules paragraph is folded. Server rules are unchanged: these tests read the shipped view
// over the fixture store's real open → bid → close path. Synthetic fixture guild g-zeus only.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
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
const { resultSentence, skipSentences, shortHash, subjectOf, topicOf } = await import("./result-line.js");
const { createFixtureStore } = await import("../../lib/data/fixture.js");
const { ACTOR } = await import("../../lib/fixture.js");
const { drawVerification } = await import("../../lib/bids/draw-record.js");

const CSS = readFileSync(new URL("../../components/BidArea.module.css", import.meta.url), "utf8");

// What a reader sees before opening anything: tags and text outside every closed <details>, except each closed
// <details>' own <summary>.
function unfolded(html) {
  const stack = [];
  let out = "";
  for (const token of html.split(/(<[^>]+>)/)) {
    if (!token) continue;
    const visible = stack.every((entry) => entry.open || entry.inSummary);
    if (/^<details\b/i.test(token)) {
      if (visible) out += token;
      stack.push({ open: /\sopen(=|\s|>|$)/.test(token.slice(0, -1) + " "), inSummary: false });
      continue;
    }
    if (/^<\/details>/i.test(token)) {
      stack.pop();
      if (stack.every((entry) => entry.open || entry.inSummary)) out += token;
      continue;
    }
    if (/^<summary\b/i.test(token) && stack.length) {
      const top = stack[stack.length - 1];
      const parentsVisible = stack.slice(0, -1).every((entry) => entry.open || entry.inSummary);
      top.inSummary = true;
      if (parentsVisible) out += token;
      continue;
    }
    if (/^<\/summary>/i.test(token) && stack.length) {
      const parentsVisible = stack.slice(0, -1).every((entry) => entry.open || entry.inSummary);
      if (parentsVisible) out += token;
      stack[stack.length - 1].inSummary = false;
      continue;
    }
    if (visible) out += token;
  }
  return out;
}

const textOf = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

function cardOf(html, auctionId) {
  const at = html.indexOf(`id="auction-${auctionId}"`);
  assert.ok(at >= 0, `card ${auctionId} rendered`);
  const start = html.lastIndexOf("<article", at);
  return html.slice(start, html.indexOf("</article>", at) + "</article>".length);
}

async function render(store, { role = "member", userId = ACTOR.member, only } = {}) {
  const packed = await store.listAuctions("g-zeus", userId);
  const auctions = (packed.auctions || []).filter((row) => !only || only.includes(row.id));
  return renderToStaticMarkup(
    h(BidView, {
      guild: "g-zeus",
      role,
      state: { period: "7d" },
      auctions,
      loot: [],
      characterId: packed.characterId || "c-alpha",
      bidEligibility: packed.bidEligibility || "participants",
    }),
  );
}

async function tiedDraw() {
  const store = createFixtureStore();
  const item = await store.openAuction({
    guildId: "g-zeus",
    eventId: "e-open",
    item: "synthetic-p05-draw",
    category: "장신구",
    qty: 1,
    startMinor: 100,
    actorId: ACTOR.operator,
  });
  await store.placeBid({ auctionId: item.id, characterId: "c-alpha", min: 100, max: 200, actorId: ACTOR.member });
  await store.placeBid({ auctionId: item.id, characterId: "c-bravo", min: 100, max: 200, actorId: ACTOR.operator });
  await store.closeAuction({ auctionId: item.id, actorId: ACTOR.operator });
  return { store, auctionId: item.id };
}

test("a closed auction decided without a draw shows no auction number, hash or seed anywhere on the card", async () => {
  const store = createFixtureStore();
  const raw = store.state.auctions.find((row) => row.id === "a-closed");
  const seedHex = Buffer.from(raw.seed).toString("hex");
  const hashHex = Buffer.from(raw.seedHash).toString("hex");
  for (const [role, userId] of [["member", ACTOR.member], ["operator", ACTOR.operator]]) {
    const card = cardOf(await render(store, { role, userId, only: ["a-closed"] }), "a-closed");
    const text = textOf(card);
    assert.equal(drawVerification((await store.listAuctions("g-zeus", userId)).auctions.find((r) => r.id === "a-closed")).drawn, false);
    assert.doesNotMatch(card, /data-draw-block|draw-block/, "no draw box for an auction without a draw");
    assert.equal(card.includes(hashHex), false, "full hash leaked");
    assert.equal(card.includes(hashHex.slice(0, 8)), false, "hash prefix leaked");
    assert.equal(card.includes(seedHex), false, "seed leaked");
    assert.doesNotMatch(text, /시드|경매 번호|SHA-256|추첨 기록/);
    assert.equal(text.includes("a-closed"), false, "auction id is not printed as text");
  }
});

test("a closed card has exactly one result sentence, naming the winner and price", async () => {
  const store = createFixtureStore();
  const card = cardOf(await render(store, { only: ["a-closed"] }), "a-closed");
  const sentences = card.match(/data-result-sentence[^>]*>([^<]*)</g) || [];
  assert.equal(sentences.length, 1);
  const shown = textOf(unfolded(card));
  assert.match(shown, /synthetic-alpha가 3100에 낙찰/);
  // The revealed bids are still in the page (closedSummary, tested), folded under 「입찰 내역」.
  assert.match(card, /입찰 공개/);
  assert.equal(shown.includes("입찰 공개"), false, "the bid list starts folded");
});

test("the winner sentence says what left the winner's guild bank (D99)", () => {
  const auction = {
    id: "a-1",
    startMinor: 10,
    rule: "none",
    bids: [{ characterId: "c-b", name: "synthetic-zeus-bravo", min: 10, max: 60, withdrawn: false }],
    results: [{ id: 1, rank: 1, characterId: "c-b", price: 50, decidedBy: "single", cancelled: false, paidFromBank: true }],
    excluded: [],
  };
  assert.equal(resultSentence(auction), "synthetic-zeus-bravo가 50에 낙찰 · 길드 은행에서 −50");
  assert.equal(subjectOf("합성곰"), "합성곰이");
  assert.equal(subjectOf("합성새"), "합성새가");
  assert.equal(topicOf("합성곰"), "합성곰은");
  assert.equal(topicOf("bravo"), "bravo는");
  const cancelled = { ...auction, results: [{ ...auction.results[0], cancelled: true }] };
  assert.equal(resultSentence(cancelled), "낙찰을 취소했어요 · synthetic-zeus-bravo의 길드 은행에 +50 돌려줬어요");
});

test("when B11 skipped a bidder the card says who and why, outside any fold", async () => {
  const store = createFixtureStore();
  const item = await store.openAuction({
    guildId: "g-zeus",
    eventId: "e-open",
    item: "synthetic-p05-short",
    category: "장신구",
    qty: 1,
    startMinor: 2000,
    actorId: ACTOR.operator,
  });
  await store.placeBid({ auctionId: item.id, characterId: "c-alpha", min: 2100, max: 2500, actorId: ACTOR.member });
  await store.closeAuction({ auctionId: item.id, actorId: ACTOR.operator });
  const card = cardOf(await render(store, { only: [item.id] }), item.id);
  const shown = textOf(unfolded(card));
  assert.match(card, /data-skip-sentence="balance_short"/);
  assert.match(shown, /synthetic-alpha는 은행 잔액이 낙찰가보다 적어 입찰 순서에서 건너뛰었어요\./);
  assert.match(shown, /입찰은 있었지만 은행 잔액이 낙찰가보다 적어 미거래예요/);
  assert.equal((card.match(/data-result-sentence/g) || []).length, 1);
  assert.deepEqual(skipSentences({ excluded: [] }), []);
});

test("a drawn auction shows only the first 8 hash characters until the fold opens, and the full seed still verifies", async () => {
  const { store, auctionId } = await tiedDraw();
  const packed = (await store.listAuctions("g-zeus", ACTOR.member)).auctions.find((row) => row.id === auctionId);
  const record = drawVerification(packed);
  assert.equal(record.drawn, true);
  const card = cardOf(await render(store, { only: [auctionId] }), auctionId);
  const block = card.match(/<details[^>]*data-draw-block[^>]*>/);
  assert.ok(block, "draw proof is a fold");
  assert.doesNotMatch(block[0], /\sopen/, "draw proof starts folded");
  const shown = unfolded(card);
  assert.ok(shown.includes(shortHash(record.seedHash)), "first 8 hash characters are on the card");
  assert.equal(shown.includes(record.seedHash), false, "full hash only inside the fold");
  assert.equal(shown.includes(record.seed), false, "seed only inside the fold");
  assert.equal(textOf(shown).includes(auctionId), false, "auction id only inside the fold");
  assert.match(textOf(shown), /✓ 일치/);
  // Inside the fold: full values that a member can check by hand, and a copy button carrying the full hash.
  const fullHash = card.match(/data-full-hash="?[^>]*>([0-9a-f]+)</)[1];
  const fullSeed = card.match(/data-full-seed="?[^>]*>([0-9a-f]+)</)[1];
  assert.equal(fullHash, record.seedHash);
  assert.equal(createHash("sha256").update(Buffer.from(fullSeed, "hex")).digest("hex"), fullHash);
  assert.match(card, new RegExp(`data-copy="${record.seedHash}"`));
  assert.match(card, /전체 복사/);
  assert.match(textOf(unfolded(card)), /공개 추첨/);
});

test("the correction form is not on the closed card until 「⋯」 is opened", async () => {
  const store = createFixtureStore();
  const html = await render(store, { role: "operator", userId: ACTOR.operator, only: ["a-closed"] });
  const card = cardOf(html, "a-closed");
  assert.match(card, /name="result_id"/, "the form is still in the page");
  const menu = card.match(/<details[^>]*data-more-menu[^>]*>/);
  assert.ok(menu);
  assert.doesNotMatch(menu[0], /\sopen/);
  assert.match(card, /<summary[^>]*>⋯<\/summary>/);
  const shown = unfolded(card);
  assert.doesNotMatch(shown, /name="result_id"|낙찰을 정정해요|사유 \(선택\)/);
  const member = cardOf(await render(store, { only: ["a-closed"] }), "a-closed");
  assert.doesNotMatch(member, /data-more-menu|name="result_id"/, "members never get the menu");
});

test("the rules paragraph starts folded", async () => {
  const html = await render(createFixtureStore(), { only: ["a-open"] });
  const block = html.match(/<details[^>]*data-bid-rules[^>]*>/);
  assert.ok(block, "rules sit in the open card");
  assert.doesNotMatch(block[0], /\sopen/);
  assert.equal(textOf(unfolded(html)).includes("마감 전에는 남의 입찰이 안 보여요"), false);
});

test("375px: long draw values wrap inside the card instead of widening it (D63)", () => {
  const rule = (name) => {
    const at = CSS.indexOf(`${name} {`);
    assert.ok(at >= 0, name);
    return CSS.slice(at, CSS.indexOf("}", at));
  };
  assert.match(rule(".drawValue code"), /overflow-wrap:\s*anywhere/);
  assert.match(rule(".drawValue code"), /min-width:\s*0/);
  assert.match(rule(".drawValue"), /minmax\(0, 1fr\)/);
  assert.match(rule(".result"), /overflow-wrap:\s*anywhere/);
  assert.match(rule(".skip"), /overflow-wrap:\s*anywhere/);
  assert.match(rule(".moreBody input[type=\"text\"]"), /min-width:\s*0/);
});
