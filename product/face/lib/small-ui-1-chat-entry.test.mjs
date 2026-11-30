// QA 2026-11-30 (6차) item 1: the two chat entries cover tabs and inputs at 375px.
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
const WIDGET_CSS = read("../features/operator-chat/client/OperatorChatWidget.module.css");
const SHELL = read("../features/shell/view.js");
function ruleBody(css, selector) {
  const at = css.indexOf(`${selector} {`);
  return at < 0 ? "" : css.slice(at, css.indexOf("}", at));
}

// ---- 1. one helper row, nothing floats over content ----

test("chat entries: both buttons sit in one in-flow row, not fixed over the page", () => {
  assert.doesNotMatch(ruleBody(CSS, ".chat-launcher"), /position:\s*fixed/);
  assert.doesNotMatch(ruleBody(WIDGET_CSS, ".launcher"), /position:\s*fixed/);
  assert.match(ruleBody(CSS, ".helper-row"), /display:\s*flex/);
  // the row holds the 총무 AI widget and the 왜 이 숫자예요? chip, in the shell
  const row = SHELL.slice(SHELL.indexOf('className="helper-row"'), SHELL.indexOf("<main>"));
  assert.match(row, /<OperatorChatWidget/);
  assert.match(row, /<ChatLauncher/);
  assert.equal(SHELL.includes("</main>\n      </div>\n      <ChatLauncher"), false, "the chip is not a floating sibling of the page");
});

test("chat entries: the panels still open as dialogs (the fixed part is only the open panel)", () => {
  assert.match(ruleBody(WIDGET_CSS, ".panel"), /position:\s*fixed/);
  assert.match(CSS, /\.chat-panel\[open\]/);
});

