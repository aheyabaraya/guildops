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
