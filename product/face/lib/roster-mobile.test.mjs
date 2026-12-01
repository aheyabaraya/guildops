// 2026-12-01 walkthrough #4: at 375px the 명단 row's power number and sheet reference ("B11") were cut on the right.
// The table cells were nowrap inside an overflow-hidden wrap. At phone width the roster table must lay out in fixed
// columns that wrap (the screenshot check is in the PR; this fails the old stylesheet).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");

function mobileBlock() {
  const at = css.indexOf("@media (max-width: 760px)");
  assert.ok(at >= 0);
  let depth = 0;
  for (let i = css.indexOf("{", at); i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    if (css[i] === "}" && --depth === 0) return css.slice(at, i + 1);
  }
  return "";
}

test("at phone width the roster table wraps inside the screen instead of being cut", () => {
  const block = mobileBlock();
  assert.match(block, /#roster-table\s*\{\s*table-layout:\s*fixed;/);
  const cells = block.match(/#roster-table th,\s*#roster-table td\s*\{([^}]*)\}/g) || [];
  const wrapping = cells.find((rule) => /white-space:\s*normal/.test(rule));
  assert.ok(wrapping, "roster cells must not stay nowrap at 375px");
  assert.match(wrapping, /overflow-wrap:\s*anywhere/);
  assert.match(css, /\.roster-table-wrap\s*\{\s*overflow-x:\s*hidden;/, "still no horizontal scroll");
});
