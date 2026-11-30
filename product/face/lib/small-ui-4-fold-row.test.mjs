// QA 2026-11-30 (6차) item 4: "펼치기" broke into "펼치 / 기" in the approver card at 375px.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const CSS = read("../app/globals.css");

// ---- 4. the fold row keeps "펼치기" on one line ----

test("phone: 펼치기·접기 stays one word, the description goes under the title", () => {
  assert.match(CSS, /\.ui-fold > summary::after,\s*\.ratio-fold > summary::after\s*\{[^}]*white-space:\s*nowrap/);
  assert.match(CSS, /\.ui-fold > summary,\s*\.ratio-fold > summary\s*\{[^}]*flex-wrap:\s*wrap/);
  assert.match(CSS, /\.ui-fold-meta,\s*\.ratio-fold-meta\s*\{[^}]*flex:\s*1 0 100%/);
});

