// 2026-12-01 hosted walkthrough: on the empty guild, clicking the sentence "…에서 시작해요" did nothing; only the two
// words "시트 넣기" were a link. Item 3.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { FreshBanner } = await import("../features/shell/FreshBanner.js");
const text = (html) => html.replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim();

const HREF = "/g/g-test?role=operator&area=intake";

test("the whole banner line is one link to 시트 넣기, not just the two words", () => {
  const html = renderToStaticMarkup(h(FreshBanner, { href: HREF }));
  const links = [...html.matchAll(/<a\b[^>]*>([\s\S]*?)<\/a>/g)];
  assert.equal(links.length, 1, "one link, not a link inside a sentence");
  assert.match(links[0][0], new RegExp(`href="${HREF.replace(/[?&]/g, (c) => (c === "&" ? "&amp;" : "\\?"))}"`));
  assert.equal(text(links[0][1]), "아직 넣은 시트가 없어요. 시트 넣기에서 시작해요.");
  assert.equal(text(html), text(links[0][1]), "nothing of the sentence sits outside the link");
});

test("the banner keeps its id, and the link is a plain anchor (keyboard reachable, no tabindex trap)", () => {
  const html = renderToStaticMarkup(h(FreshBanner, { href: HREF }));
  assert.match(html, /<p id="fresh-guild" class="notice">/);
  assert.doesNotMatch(html, /tabindex|role="button"|onclick/i);
});

// D100 (min 2026-12-02 "승인자라는 건 제외합니다"): the approver does not put sheets in, so no 시트 넣기 link for them.
test("without a link (the approver) the banner says the operator puts the sheet in, and has no link", () => {
  const html = renderToStaticMarkup(h(FreshBanner, { href: null }));
  assert.doesNotMatch(html, /<a\b/);
  assert.doesNotMatch(html, /area=intake/);
  assert.equal(text(html), "아직 넣은 시트가 없어요. 시트는 총무가 넣어요.");
  assert.match(html, /<p id="fresh-guild" class="notice">/);
});
