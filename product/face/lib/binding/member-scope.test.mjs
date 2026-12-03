// D96 (SQL 051, min 2026-12-01): a member gets only their own character's rows of the confirmed sheet tables. The
// database already filters; the face draws what came and says so. A member with no character linked gets only a short
// note, and the page still opens (the sheet is confirmed). Staff see no note. Synthetic names only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { BoundSheets, sheetCardsShown } = await import("../../features/shell/BoundSheets.js");
const { cleanMemberScope, memberNote } = await import("./blocks.js");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

const OWN_BLOCK = {
  id: "split",
  screen: "bank/split",
  decision: "keep",
  tab: "분배",
  cells: "A1:B4",
  header: ["이름", "몫"],
  rows: [["합성-알파", 5], ["합계", 14]],
  truncated: false,
};

test("a member with a character reads that only their own rows are shown", () => {
  const scope = cleanMemberScope({ character: true, hidden_screens: [] });
  const html = renderToStaticMarkup(h(BoundSheets, { blocks: [OWN_BLOCK], screen: "bank/split", memberScope: scope }));
  const shown = text(html);
  assert.match(shown, /시트 표는 내 캐릭터 줄만 보여요\./);
  assert.doesNotMatch(html, /<table/);
  assert.doesNotMatch(html, /id="bound-sheets"/);
  assert.doesNotMatch(html, /합성-알파/);
  assert.doesNotMatch(shown, /운영진만 봐요/);
});

test("a member whose tables here were kept back reads why, with no table drawn", () => {
  const scope = cleanMemberScope({ character: true, hidden_screens: ["bank/split"] });
  const html = renderToStaticMarkup(h(BoundSheets, { blocks: [], screen: "bank/split", memberScope: scope }));
  assert.match(text(html), /다른 길드원 줄만 있거나 잠정 계산인 표는 운영진만 봐요/);
  assert.doesNotMatch(html, /<table/);
});

test("a member without a character gets only the note, on every screen that had a table", () => {
  const scope = cleanMemberScope({ character: false, hidden_screens: ["bank/split", "bank/ledger"] });
  for (const screen of ["bank/split", "bank/ledger"]) {
    const html = renderToStaticMarkup(h(BoundSheets, { blocks: [], screen, memberScope: scope }));
    assert.match(text(html), /내 캐릭터가 아직 연결되지 않아 시트 표를 보여 주지 않아요/);
    assert.doesNotMatch(html, /<table/);
  }
  // 길드관리 screens draw no sheet cards at all (UI redesign P0-3); 원본 보기 says it (components/SourceTabs.js)
  assert.equal(renderToStaticMarkup(h(BoundSheets, { blocks: [], screen: "guild/source", memberScope: scope })), "");
  // a screen that had no table stays quiet
  assert.equal(renderToStaticMarkup(h(BoundSheets, { blocks: [], screen: "memo", memberScope: scope })), "");
});

test("staff see no BoundSheets card and no member note", () => {
  const staffBlock = { ...OWN_BLOCK, rows: [["합성-알파", 5], ["합성-브라보", 9], ["합계", 14]] };
  const html = renderToStaticMarkup(h(BoundSheets, { blocks: [staffBlock], screen: "bank/split", memberScope: cleanMemberScope(null) }));
  assert.equal(html, "");
  assert.equal(sheetCardsShown("bank/split"), false);
  assert.equal(sheetCardsShown("home"), false);
});

test("a malformed scope reads as no character; staff (null) gets no note", () => {
  assert.deepEqual(cleanMemberScope({ character: "yes", hidden_screens: "x" }), { character: false, hiddenScreens: [] });
  assert.equal(cleanMemberScope(undefined), null);
  assert.equal(memberNote(null, "bank/split", 3), "");
});

test("the page gate counts kept-back tables as a confirmed sheet, and the database read passes member_scope", () => {
  const view = readFileSync(new URL("../../features/shell/view.js", import.meta.url), "utf8");
  assert.match(view, /memberScope\?\.hiddenScreens\?\.length/);
  const page = readFileSync(new URL("../../app/g/[guild]/page.js", import.meta.url), "utf8");
  assert.match(page, /memberScope: cleanMemberScope\(out\.member_scope\)/);
});
