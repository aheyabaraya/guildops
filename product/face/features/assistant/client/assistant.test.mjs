// AI 대화창(D109, 모든 역할 공통) 시험: 출시 컴포넌트(AssistantChat)를 그대로 그리고,
// 상태 전이·포커스·키보드는 컴포넌트가 쓰는 같은 함수(widget-state.js)로 본다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { AssistantChat } = await import("./AssistantChat.js");
const { OperatorChat } = await import("../../operator-chat/client/OperatorChat.js");
const W = await import("./widget-state.js");

const VIEW_JS = readFileSync(new URL("../../shell/view.js", import.meta.url), "utf8");
const CSS = readFileSync(new URL("./AssistantChat.module.css", import.meta.url), "utf8");

function render(props) {
  return renderToStaticMarkup(h(AssistantChat, { guild: "g-test", guildLabel: "시험 길드", ...props }));
}

function attr(html, id, name) {
  const tag = html.match(new RegExp(`<[^>]*id="${id}"[^>]*>`))?.[0] || "";
  return tag.match(new RegExp(`\\s${name}="([^"]*)"`))?.[1];
}

function run(actions, start = W.INITIAL_WIDGET) {
  return actions.reduce((s, type) => W.widgetReducer(s, { type }), start);
}

// ---- who gets the launcher ----

test("unknown roles get no launcher and no panel", () => {
  for (const role of ["", undefined, "admin"]) {
    assert.equal(render({ role }), "", `role ${role}`);
  }
});

// D109: every role gets the same launcher; the name says the session's scope.
test("operator, approver and member get the round launcher, panel hidden until opened", () => {
  for (const [role, name] of [["operator", "총무 AI"], ["approver", "승인자 AI"], ["member", "내 현황 AI"]]) {
    const html = render({ role });
    assert.match(html, /id="assistant-launcher"/);
    assert.equal(attr(html, "assistant-launcher", "aria-label"), `${name} 열기`);
    assert.match(html, new RegExp(`data-scope="${role}"`));
    assert.equal(attr(html, "assistant-launcher", "aria-expanded"), "false");
    assert.equal(attr(html, "assistant-launcher", "aria-controls"), "assistant-panel");
    assert.equal(attr(html, "assistant-panel", "data-view"), "closed");
    assert.equal(attr(html, "assistant-panel", "aria-hidden"), "true");
    assert.match(html.match(/<section[^>]*id="assistant-panel"[^>]*>/)[0], /\sinert=""/);
    assert.doesNotMatch(html, /data-unread-dot/);
  }
});

// D100 (min 2026-12-02 "승인자라는 건 제외합니다"): only the operator puts a sheet in, so only the operator gets the
// attach control; the approver keeps the chat for questions.
test("the approver gets the same simple thread as the member, with approver suggestions", () => {
  const html = render({ role: "approver", initialView: "open" });
  assert.match(html, /id="assistant-suggestions"/);
  assert.match(html, /승인할 초안이 있나요\?/);
  assert.doesNotMatch(html, /대화 목록/);
  assert.doesNotMatch(html, /type="file"/);
  assert.doesNotMatch(html, /엑셀 첨부/);
});

test("the approver's chat has no sheet attach control; the operator's has it", () => {
  for (const view of ["open", "closed"]) {
    const approver = render({ role: "approver", initialView: view });
    assert.doesNotMatch(approver, /type="file"/, `approver ${view}`);
    assert.doesNotMatch(approver, /엑셀 첨부/, `approver ${view}`);
    assert.doesNotMatch(approver, /시트를 첨부하거나/, `approver ${view}`);
    const operator = render({ role: "operator", initialView: view });
    assert.match(operator, /type="file"/, `operator ${view}`);
    assert.match(operator, /aria-label="엑셀 첨부"/, `operator ${view}`);
  }
  assert.equal(W.attachAllowedFor("operator"), true);
  for (const role of ["approver", "member", "", undefined]) assert.equal(W.attachAllowedFor(role), false, `role ${role}`);
  const page = (canAttach) => renderToStaticMarkup(h(OperatorChat, { guild: "g-test", guildLabel: "시험 길드", roleHint: "", initialConversations: [], canAttach }));
  assert.doesNotMatch(page(false), /type="file"/);
  assert.match(page(false), /시트는 총무가 넣어요/);
  assert.match(page(true), /type="file"/);
});

// ---- open / minimize / expand / close ----

test("open panel is a labelled modal dialog with minimize, expand and close buttons", () => {
  const html = render({ role: "operator", initialView: "open" });
  assert.equal(attr(html, "assistant-panel", "role"), "dialog");
  assert.equal(attr(html, "assistant-panel", "aria-modal"), "true");
  assert.equal(attr(html, "assistant-panel", "aria-labelledby"), "assistant-title");
  assert.equal(attr(html, "assistant-panel", "aria-hidden"), undefined);
  assert.doesNotMatch(html.match(/<section[^>]*id="assistant-panel"[^>]*>/)[0], /\sinert/);
  for (const label of ["대화 목록", "크게 보기", "접기 (대화 유지)", "닫기", "메시지", "엑셀 첨부", "보내기"]) {
    assert.match(html, new RegExp(`aria-label="${label.replace(/[()]/g, "\\$&")}"`), label);
  }
  // Launcher steps aside while the panel is up, but stays the focus return target.
  assert.equal(attr(html, "assistant-launcher", "aria-expanded"), "true");
  assert.equal(attr(html, "assistant-launcher", "tabindex"), "-1");
  // Compact Claude-like thread with the empty state. The guard line under the composer is gone (D109 filler copy).
  assert.match(html, /data-compact="true"/);
  assert.match(html, /길드 시트를 넣어 시작해요/);
  assert.doesNotMatch(html, /금액 계산·승인은 하지 않아요/);
});

test("expanded panel is the larger centered size with a scrim and a shrink button", () => {
  const html = render({ role: "approver", initialView: "expanded" });
  assert.equal(attr(html, "assistant-panel", "data-view"), "expanded");
  assert.match(html, /aria-label="작게 보기"/);
  assert.match(html, /class="scrim"/);
  assert.match(CSS, /\.panel\[data-view="expanded"\][^}]*left: 50%[^}]*top: 50%/s);
});

test("reducer: open, expand, minimize keeps size, reopen restores it, close resets", () => {
  let s = run(["open"]);
  assert.equal(s.view, "open");
  s = run(["toggle_expand"], s);
  assert.equal(s.view, "expanded");
  s = run(["minimize"], s);
  assert.equal(s.view, "minimized");
  assert.equal(W.isPanelShown(s.view), false);
  s = run(["open"], s);
  assert.equal(s.view, "expanded", "reopen restores the expanded size");
  s = run(["toggle_expand", "close"], s);
  assert.equal(s.view, "closed");
  assert.equal(run(["open"], s).view, "open", "after close it opens at the normal size");
  // Hidden panel ignores expand/minimize/list.
  assert.deepEqual(run(["toggle_expand", "minimize", "toggle_list"]), W.INITIAL_WIDGET);
});

test("reducer: minimize hides the conversation list view", () => {
  const s = run(["open", "toggle_list"]);
  assert.equal(s.list, true);
  assert.equal(run(["minimize"], s).list, false);
});

// ---- unread dot ----

test("unread dot: an answer while minimized marks unread, opening clears it", () => {
  let s = run(["open", "answer"]);
  assert.equal(s.unread, false, "visible panel never shows unread");
  s = run(["minimize", "answer"], s);
  assert.equal(s.unread, true);
  const html = render({ role: "operator", initialView: s.view, initialUnread: s.unread });
  assert.match(html, /data-unread-dot/);
  assert.equal(attr(html, "assistant-launcher", "aria-label"), "총무 AI 열기 (새 답 있음)");
  s = run(["open"], s);
  assert.equal(s.unread, false);
  assert.equal(run(["minimize", "answer", "close"], s).unread, false, "close clears unread");
});

test("only assistant text counts as an answer event", () => {
  assert.equal(W.isAnswerEvent("delta", { id: "m1", text: "안" }), true);
  assert.equal(W.isAnswerEvent("delta", { id: "m1", text: "" }), false);
  assert.equal(W.isAnswerEvent("message", { role: "assistant", text: "끝났어요" }), true);
  assert.equal(W.isAnswerEvent("message", { role: "user", text: "질문" }), false);
  assert.equal(W.isAnswerEvent("message_update", { role: "assistant", text: "" }), false);
  assert.equal(W.isAnswerEvent("state", { messages: [] }), false);
});

// ---- keyboard and focus ----

test("Esc minimizes the open or expanded panel; composing Esc and hidden panel do nothing", () => {
  assert.deepEqual(W.keyAction({ key: "Escape" }, "open"), { type: "minimize" });
  assert.deepEqual(W.keyAction({ key: "Escape" }, "expanded"), { type: "minimize" });
  assert.equal(W.keyAction({ key: "Escape", isComposing: true }, "open"), null);
  assert.equal(W.keyAction({ key: "Escape" }, "minimized"), null);
  assert.equal(W.keyAction({ key: "Enter" }, "open"), null);
});

test("focus goes to the composer on open and returns to the launcher on minimize/close", () => {
  assert.equal(W.focusTargetAfter("closed", "open"), "composer");
  assert.equal(W.focusTargetAfter("minimized", "expanded"), "composer");
  assert.equal(W.focusTargetAfter("open", "minimized"), "launcher");
  assert.equal(W.focusTargetAfter("expanded", "closed"), "launcher");
  assert.equal(W.focusTargetAfter("open", "expanded"), null, "resizing keeps focus where it is");
  assert.equal(W.focusTargetAfter("open", "open"), null);
});

test("Tab is trapped inside the open panel (wraps both ways)", () => {
  assert.equal(W.trapFocusIndex(5, 4, false), 0, "Tab on last wraps to first");
  assert.equal(W.trapFocusIndex(5, 0, true), 4, "Shift+Tab on first wraps to last");
  assert.equal(W.trapFocusIndex(5, -1, false), 0, "focus outside comes back in");
  assert.equal(W.trapFocusIndex(5, -1, true), 4);
  assert.equal(W.trapFocusIndex(5, 2, false), -1, "middle: browser moves focus");
  assert.equal(W.trapFocusIndex(0, -1, false), -1);
});

// ---- mount, page, layout ----

test("platform shell mounts the one modal with the resolved role, not on the demo guild", () => {
  assert.match(VIEW_JS, /import \{ AssistantChat \} from "\.\.\/assistant\/client\/AssistantChat"/);
  assert.match(VIEW_JS, /guild !== DEMO \? \(\s*<AssistantChat\s+guild=\{guild\}\s+guildLabel=\{gameLabel\}\s+role=\{role\}/);
});

test("full page /operator-chat still renders the sidebar layout with the shared thread", () => {
  const html = renderToStaticMarkup(h(OperatorChat, { guild: "g-test", guildLabel: "시험 길드", roleHint: "", initialConversations: [{ id: "c1", title: "대화 1" }] }));
  assert.match(html, /aria-label="대화 목록"/);
  assert.match(html, /대화 1/);
  assert.match(html, /새 시트 작업/);
  assert.match(html, /aria-label="메시지"/);
  assert.doesNotMatch(html, /data-compact/);
});

test("375px bottom sheet, safe areas and reduced motion are in the stylesheet", () => {
  assert.match(CSS, /@media \(max-width: 760px\)[\s\S]*border-radius: 22px 22px 0 0/);
  assert.match(CSS, /height: calc\(var\(--go-vvh, 100dvh\) - 12px\)/);
  assert.match(CSS, /bottom: var\(--go-kb, 0px\)/);
  assert.match(CSS, /@media \(prefers-reduced-motion: reduce\)[\s\S]*transition: none/);
  assert.match(CSS, /env\(safe-area-inset-bottom/);
});

// D109 (min 2026-12-03): one round launcher fixed at the bottom-right; it names its scope (no 「왜 이 숫자예요?」 chip).
test("the launcher is one round icon button fixed at the bottom-right, above the 760px bottom tab bar", () => {
  const html = render({ role: "operator" });
  const launcher = html.match(/<button[^>]*id="assistant-launcher"[\s\S]*?<\/button>/)?.[0] || "";
  assert.match(launcher, /title="총무 AI"/);
  assert.match(launcher, /<svg/);
  assert.doesNotMatch(html, /왜 이 숫자예요/);
  const rule = CSS.slice(CSS.indexOf(".launcher {"), CSS.indexOf("}", CSS.indexOf(".launcher {")));
  assert.match(rule, /position: fixed/);
  assert.match(rule, /right: calc\(var\(--go-gap\) \+ env\(safe-area-inset-right/);
  assert.match(rule, /bottom: calc\(var\(--go-gap\) \+ env\(safe-area-inset-bottom/);
  assert.match(rule, /border-radius: 50%/);
  assert.match(CSS, /@media \(max-width: 760px\) \{\s*\.launcher \{\s*bottom: calc\(var\(--touch\) \+ 12px \+ env\(safe-area-inset-bottom/);
});

// ---- empty state when the guild already has a confirmed sheet ----
// 2026-12-01 preview re-test: with a confirmed sheet the empty chat still said 「길드 시트를 넣어 시작해요」.

test("empty state: with a confirmed sheet it says the sheet is in and suggests questions, not 'put a sheet in'", () => {
  const html = render({ role: "operator", initialView: "open", hasSheet: true });
  assert.doesNotMatch(html, /길드 시트를 넣어 시작해요/);
  assert.doesNotMatch(html, /엑셀\(\.xlsx\)을 첨부하면/);
  assert.match(html, /시트가 들어와 있어요/);
  assert.match(html, /「구성원 몫은 어디서 보나요\?」/);
  assert.match(html, /id="operator-chat-suggestions"/);
  assert.doesNotMatch(html, /금액 계산·승인은 하지 않아요/, "D109: the guard line under the composer is gone");
});

test("empty state: without a sheet the first-sheet text is unchanged", () => {
  for (const props of [{}, { hasSheet: false }]) {
    const html = render({ role: "operator", initialView: "open", ...props });
    assert.match(html, /길드 시트를 넣어 시작해요/);
    assert.doesNotMatch(html, /시트가 들어와 있어요|operator-chat-suggestions/);
  }
});

test("empty state: the full-screen chat says the same, and the shell passes whether a confirmed sheet exists", () => {
  const full = renderToStaticMarkup(h(OperatorChat, { guild: "g-test", guildLabel: "시험 길드", roleHint: "", initialConversations: [], hasSheet: true }));
  assert.match(full, /시트가 들어와 있어요/);
  assert.doesNotMatch(full, /길드 시트를 넣어 시작해요/);
  assert.match(VIEW_JS, /<AssistantChat[^>]*hasSheet=\{hasBound\}/);
});
