import assert from "node:assert/strict";
import { test } from "node:test";

import { badRequestResponse, deniedResponse } from "./http.js";
import { isRefusalStatus, refusalMessage } from "./refusal.js";
import { refusalFor } from "./bids/refusal.js";

test("refusalMessage reads the sentence from a 403 denied page", async () => {
  const res = deniedResponse("이 입찰은 할 수 없어요. 자격이 없어요.");
  assert.equal(res.status, 403);
  assert.equal(refusalMessage(await res.text()), "이 입찰은 할 수 없어요. 자격이 없어요.");
});

test("refusalMessage reads a 400 bad-request page and decodes escaped text", async () => {
  const res = badRequestResponse("거절 <이유> & 적기");
  assert.equal(res.status, 400);
  assert.equal(refusalMessage(await res.text()), "거절 <이유> & 적기");
});

test("a page without a refusal gives null, so the modal does not open", () => {
  assert.equal(refusalMessage("<main><p>hello</p></main>"), null);
});

test("refusal statuses open the modal; a redirect or an unexpected server error does not", () => {
  for (const status of [400, 403, 404, 409, 503]) assert.equal(isRefusalStatus(status), true, String(status));
  assert.equal(isRefusalStatus(303), false);
  assert.equal(isRefusalStatus(500), false);
});

test("the no-JS back link stays on the same-origin path and the message is still first", async () => {
  const html = await deniedResponse("이 입찰은 할 수 없어요.", "/g/g-zeus?area=bid").text();
  assert.match(html, /href="\/g\/g-zeus\?area=bid"/);
  assert.equal(refusalMessage(html), "이 입찰은 할 수 없어요.");
  assert.equal(html.includes("://"), false);
});

test("bid rule codes map to a reason the member can act on, unknown codes keep the fallback", () => {
  const coded = (code) => Object.assign(new Error(code), { code });
  assert.match(refusalFor(coded("bid_min_over_max"), "기본"), /최소 금액이 최대 금액보다 커요/);
  assert.match(refusalFor(coded("bid_below_start"), "기본"), /시작가보다 낮게/);
  assert.match(refusalFor(coded("bid_not_eligible"), "기본"), /이 입찰은 할 수 없어요/);
  assert.match(refusalFor(coded("auction_closed"), "기본"), /마감/);
  assert.equal(refusalFor(new Error("something_else"), "기본"), "기본");
});
