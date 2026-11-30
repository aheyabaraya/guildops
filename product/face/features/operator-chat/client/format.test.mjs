import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

import { inlineSpans, markdownBlocks } from "./format.js";

register("./test-support/jsx-loader.mjs", import.meta.url);
const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { FormattedText } = await import("./OperatorChat.js");

test("model markdown splits into heading, paragraph, lists and rule blocks", () => {
  const blocks = markdownBlocks("## 기타\n세 묶음에 맞지 않는 탭\n둘째 줄\n\n- T01 보탐\n- T02 참여\n---\n1. 첫째\n2) 둘째\n끝");
  assert.deepEqual(blocks, [
    { type: "h", text: "기타" },
    { type: "p", text: "세 묶음에 맞지 않는 탭\n둘째 줄" },
    { type: "ul", items: ["T01 보탐", "T02 참여"], start: undefined },
    { type: "hr" },
    { type: "ol", items: ["첫째", "둘째"], start: 1 },
    { type: "p", text: "끝" },
  ]);
  assert.deepEqual(markdownBlocks(""), []);
});

test("bold pairs become strong spans; an unpaired marker mid-stream stays text", () => {
  assert.deepEqual(inlineSpans("**돈 표시**: 분배금"), [
    { text: "돈 표시", strong: true },
    { text: ": 분배금", strong: false },
  ]);
  assert.deepEqual(inlineSpans("**아직 오는 중"), [{ text: "**아직 오는 중", strong: false }]);
});

test("formatted text renders elements only (no HTML injection) and keeps tab names", () => {
  const html = renderToStaticMarkup(
    h(FormattedText, { text: "## 요약\n- **T01** 은 <script>x</script> 공동 콘텐츠\n---", tabs: [{ id: "T01", name: "보탐 분배" }] }),
  );
  assert.match(html, /<p class="mdHeading">/);
  assert.match(html, /<ul class="mdList"><li><strong><span class="tabRef" title="T01">보탐 분배<\/span><\/strong>/);
  assert.match(html, /<hr class="mdRule"\/>/);
  assert.doesNotMatch(html, /<script>/);
  assert.match(html, /&lt;script&gt;/);
});
