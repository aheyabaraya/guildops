// QA 2026-11-30 (H2): phone layout and copy rules that a screenshot alone would not keep.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const CSS = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");

function phoneBlock(selector) {
  // The rule body for `selector` inside a (max-width: 760px) media block.
  const blocks = CSS.split("@media (max-width: 760px)").slice(1);
  return blocks.map((block) => {
    const at = block.indexOf(selector);
    return at < 0 ? "" : block.slice(at, block.indexOf("}", at));
  }).find(Boolean) || "";
}

test("phone: the tab row wraps instead of cutting a tab in half (은행관리 검산)", () => {
  const rule = phoneBlock(".tabs {");
  assert.match(rule, /flex-wrap:\s*wrap/);
  assert.match(rule, /overflow-x:\s*visible/);
});

test("phone: the approval card keeps its title and body off the card border", () => {
  assert.match(CSS, /\.approve-desk > \.ui-page-header\s*\{[^}]*padding:\s*12px 14px/);
  assert.match(CSS, /\.approve-desk > p\.sub\s*\{[^}]*padding:[^;]*14px/);
});

test("landing: Korean wraps by word and balances lines, so one syllable never stands alone", () => {
  const h1 = CSS.slice(CSS.indexOf(".landing h1 {"), CSS.indexOf("}", CSS.indexOf(".landing h1 {")));
  assert.match(h1, /word-break:\s*keep-all/);
  assert.match(h1, /text-wrap:\s*balance/);
  const lead = CSS.slice(CSS.indexOf(".landing-lead {"), CSS.indexOf("}", CSS.indexOf(".landing-lead {")));
  assert.match(lead, /word-break:\s*keep-all/);
});

test("roster sort buttons are spelled 전투력순 and 참여율순", () => {
  const source = readFileSync(new URL("../features/guild/client/RosterSort.js", import.meta.url), "utf8");
  assert.match(source, />\s*전투력순\s*</);
  assert.equal(/>\s*투력순\s*</.test(source), false);
  assert.match(source, />\s*참여율순\s*</);
});

test("the same-origin refusal (403) says what to do next and links back", async () => {
  const { csrfRejected } = await import("./http.js");
  const response = csrfRejected();
  assert.equal(response.status, 403);
  const html = await response.text();
  const first = /<p>([^<]*)<\/p>/.exec(html)?.[1] || "";
  // The refusal modal shows the first <p>, so the next step lives there, not only on the full page.
  assert.match(first, /같은 화면에서만/);
  assert.match(first, /새로고침/);
  assert.match(first, /초대 링크/);
  assert.match(first, /총무에게 새 링크/);
  assert.match(html, /<a class="btn" href="\/">/);
});

// ---- item 10: reward entry offers photo and direct entry as two equal choices ----
import { register } from "node:module";
register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);
const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");

async function raidHtml(extras = {}) {
  const { RaidArea } = await import("../features/staff/view.js");
  const people = [{ id: "c1", name: "합성알파" }];
  const element = await RaidArea({ guild: "g-test", role: "operator", people, extras: { period: "7d", ...extras } });
  return renderToStaticMarkup(element);
}

test("보상 등록: 사진 올리기와 직접 적기가 같은 크기의 선택지로 맨 위에 있다", async () => {
  const html = await raidHtml();
  const choice = /<fieldset class="reward-entry-choice">([\s\S]*?)<\/fieldset>/.exec(html)?.[1] || "";
  assert.match(choice, /value="photo"/);
  assert.match(choice, /value="manual"/);
  assert.match(choice, /사진으로 올리기/);
  assert.match(choice, /직접 적기/);
  assert.equal((choice.match(/class="reward-entry-option"/g) || []).length, 2);
  // The choice comes before both panels, and the manual form is not folded away behind a small link.
  assert.ok(html.indexOf("reward-entry-choice") < html.indexOf('id="raid-wizard"'));
  assert.ok(html.indexOf("reward-entry-choice") < html.indexOf('id="tonight-manual"'));
  assert.equal(/<details[^>]*id="tonight-manual"/.test(html), false);
  assert.equal(/<summary>사진 없이 직접 적기<\/summary>/.test(html), false);
  assert.match(html, /name="boss_name"/);
  assert.match(html, /name="sale_minor"/);
});

test("보상 등록: 한쪽 방법을 고르면 다른 쪽이 접히는 규칙이 CSS에 있다 (JS 없이)", () => {
  assert.match(CSS, /\.reward-entry:has\(input\[value="manual"\]:checked\) \.reward-entry-photo/);
  assert.match(CSS, /\.reward-entry:not\(:has\(input\[value="manual"\]:checked\)\) \.reward-entry-manual/);
  assert.match(CSS, /\.reward-entry-choice\s*\{[^}]*grid-template-columns:\s*repeat\(2/);
  const phone = CSS.split("@media (max-width: 760px)").slice(1).join("");
  assert.match(phone, /\.raid-wizard-dropzone\s*\{\s*min-height:\s*96px/);
  assert.equal(/\.raid-wizard-dropzone\s*\{\s*min-height:\s*30vh/.test(phone), false);
});
