// 입찰 자격 거절이 이유를 말하고, 카드가 입찰 전에 규칙을 보여 준다(2026-12-02 미리보기: 보상에 참석하지 않은
// 구성원이 「이 경매에 입찰할 자격이 없어요」만 받았다). 합성 길드 g-zeus만 쓴다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { createFixtureStore } from "../data/fixture.js";
import { ACTOR } from "../fixture.js";
import { bidNotEligibleText, bidRuleText } from "./eligibility.js";
import { refusalFor } from "./refusal.js";

const coded = (code) => Object.assign(new Error(code), { code });

test("bid_not_eligible says the guild's rule: only those who attended that reward", () => {
  const text = refusalFor(coded("bid_not_eligible"), "기본", { bidEligibility: "participants", hasCharacter: true });
  assert.match(text, /^이 입찰은 할 수 없어요\./);
  assert.match(text, /이 경매는 그 보상에 참석한 사람만 입찰할 수 있어요\./);
  assert.match(text, /내 캐릭터가 그 보상의 참석 기록에 없어요\./);
  assert.doesNotMatch(text, /자격이 없어요/);
});

test("the members policy gives its own sentence, not the attendance one", () => {
  const text = refusalFor(coded("bid_not_eligible"), "기본", { bidEligibility: "members" });
  assert.match(text, /길드에 내 캐릭터가 있는 구성원이면 누구나 입찰할 수 있어요/);
  assert.doesNotMatch(text, /참석/);
});

test("no linked character says so instead of blaming attendance", () => {
  const text = refusalFor(coded("bid_not_eligible"), "기본", { bidEligibility: "participants", hasCharacter: false });
  assert.match(text, /그 보상에 참석한 사람만/);
  assert.match(text, /내 캐릭터가 아직 연결되지 않았어요/);
  assert.doesNotMatch(text, /참석 기록에 없어요/);
});

test("an unknown or missing policy falls back to the database default (participants)", () => {
  assert.equal(bidRuleText(undefined), bidRuleText("participants"));
  assert.equal(bidRuleText("anything"), bidRuleText("participants"));
  assert.equal(refusalFor(coded("bid_not_eligible"), "기본"), bidNotEligibleText("participants"));
});

test("store: a member who was not present at the auction's event is refused with the attendance reason", async () => {
  const store = createFixtureStore();
  const listed = await store.listAuctions("g-zeus", ACTOR.member);
  assert.equal(listed.bidEligibility, "participants");
  // c-alpha (member) was present at e-open but not at e-sealed.
  let caught = null;
  try {
    await store.placeBid({ auctionId: "a-sealed", characterId: "c-alpha", min: 2000, max: 2100, actorId: ACTOR.member });
  } catch (err) {
    caught = err;
  }
  assert.ok(caught, "placeBid should refuse");
  assert.equal(caught.code, "bid_not_eligible");
  const policy = await store.bidEligibility("g-zeus", ACTOR.member);
  const text = refusalFor(caught, "기본", { bidEligibility: policy, hasCharacter: true });
  assert.match(text, /그 보상에 참석한 사람만 입찰할 수 있어요/);
});

test("store: the members policy is what listAuctions and bidEligibility report, and the bid then goes through", async () => {
  const store = createFixtureStore();
  await store.listAuctions("g-zeus", ACTOR.member);
  store.state.policies["g-zeus"].bidEligibility = "members";
  assert.equal((await store.listAuctions("g-zeus", ACTOR.member)).bidEligibility, "members");
  assert.equal(await store.bidEligibility("g-zeus", ACTOR.member), "members");
  await store.placeBid({ auctionId: "a-sealed", characterId: "c-alpha", min: 2000, max: 2100, actorId: ACTOR.member });
});

test("the open bid card shows the rule before the bid form, and the route passes the policy to the refusal", () => {
  const view = readFileSync(new URL("../../features/bid/view.js", import.meta.url), "utf8");
  const rule = view.indexOf("data-bid-rule");
  const form = view.indexOf('name="max_minor"');
  assert.ok(rule > 0 && form > rule, "rule line sits before the bid inputs");
  assert.match(view, /bidRuleText\(eligibility\)/);
  const server = readFileSync(new URL("../../features/bid/server.js", import.meta.url), "utf8");
  assert.match(server, /bidEligibility=\{packed\.bidEligibility/);
  const route = readFileSync(new URL("../../app/g/[guild]/bids/route.js", import.meta.url), "utf8");
  assert.match(route, /refusalFor\(err, "이 입찰은 할 수 없어요\.", context\)/);
});
