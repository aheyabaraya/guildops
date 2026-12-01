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
