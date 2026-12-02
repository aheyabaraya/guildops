// QA 2026-12-01 #2 (D96): a member's 원본 보기 showed "열린 시트가 아직 없어요" with no own row and no note. A member
// with a character sees the tabs that hold their own rows (their rows only, drawn below) and the D96 note; a member
// without a character (or with no own row yet) gets the note, never the empty line. Synthetic names only.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { SourceTabs } = await import("../../components/SourceTabs.js");
const { BoundSheets } = await import("../../features/shell/BoundSheets.js");
const { bindingSourceTabs, cleanMemberScope, memberSourceBlocks, sourceListMode } = await import("./blocks.js");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

const OWN = {
  id: "split",
  screen: "bank/split",
  decision: "keep",
  tab: "합성 1주차",
  cells: "A10:J18",
  header: ["닉네임", "분배 비율"],
  rows: [["synthetic-week-delta", 0.2]],
  truncated: false,
};

const { sheetGrids } = await import("../../features/guild/sheet-grid.js");

function source(memberScope, blocks) {
  const grids = sheetGrids({ blocks, memberScope }, { staff: !memberScope });
  return text(renderToStaticMarkup(h(SourceTabs, { guild: "g-syn", tabs: [], grids, memberScope })));
}

test("a member with own rows sees the tab as a grid with their own row, once (P0-2, D96)", () => {
  const scope = cleanMemberScope({ character: true, hidden_screens: [] });
  const own = { ...OWN, cells: "A11:B11", own: true };
  const head = source(scope, [own, own]);
  assert.doesNotMatch(head, /아직 넣은 시트가 없어요/);
  assert.match(head, /검사 통과 칸만 보여요 · 원본 칸은 바꾸지 않아요 · 내 줄만/);
  assert.match(head, /합성 1주차/);
  assert.equal(head.match(/synthetic-week-delta/g).length, 1, "one grid per tab, the same block drawn once");
  assert.match(head, /1–10 다른 길드원 줄은 운영진만 봐요/);
  // the cards below are gone on 원본 보기
  assert.equal(renderToStaticMarkup(h(BoundSheets, { blocks: memberSourceBlocks([own]), screen: "guild/source" })), "");
});

test("a member with no own row, or without a character, gets the note instead of the empty line", () => {
  const kept = source(cleanMemberScope({ character: true, hidden_screens: ["bank/split"] }), []);
  assert.doesNotMatch(kept, /아직 넣은 시트가 없어요/);
  assert.match(kept, /내 캐릭터 줄을 아직 찾지 못했어요\. 다른 길드원 줄만 있거나 잠정 계산인 표는 운영진만 봐요\./);
  const none = source(cleanMemberScope({ character: false, hidden_screens: ["bank/split"] }), []);
  assert.doesNotMatch(none, /아직 넣은 시트가 없어요/);
  assert.match(none, /내 캐릭터가 아직 연결되지 않아 시트 표를 보여 주지 않아요/);
  assert.equal(sourceListMode([], [], cleanMemberScope({ character: false })), "member_note");
});

test("staff get the empty line, and the operator the 시트 넣기 link, when nothing is confirmed", () => {
  assert.equal(sourceListMode([], [{ tab: "x" }], null), "binding");
  const empty = renderToStaticMarkup(h(SourceTabs, { guild: "g-syn", tabs: [], grids: [], memberScope: null, intakeHref: "/g/g-syn?area=intake" }));
  assert.match(text(empty), /아직 넣은 시트가 없어요/);
  assert.match(empty, /href="\/g\/g-syn\?area=intake"/);
  assert.doesNotMatch(renderToStaticMarkup(h(SourceTabs, { guild: "g-syn", tabs: [], grids: [], memberScope: null })), /<a /);
});

test("the synthetic fixture binding gives a member the 051 shape (own rows and member_scope)", async () => {
  const { syntheticBinding } = await import("./synthetic.js");
  const own = syntheticBinding("member", "own");
  assert.equal(own.member_scope.character, true);
  assert.deepEqual(own.blocks[0].rows.map((r) => r[0]), ["synthetic-alpha", "합계"]);
  assert.equal(syntheticBinding("member", "none").member_scope.character, false);
  assert.equal(syntheticBinding("operator").member_scope, undefined);
});

// 058 (D96, hosted preview 2026-12-01): a side-by-side party table's 근거 listed other members to a member. The database
// now sends a member's block with own: true and cells = the cells it shows; the face says "내 칸" and drops any text
// that is not cell references.
const PARTY = {
  id: "party",
  screen: "guild/roster",
  decision: "keep",
  tab: "합성 공명방 편성",
  cells: "C11:D11",
  header: ["캐릭터명", "스펙(공명방)"],
  rows: [["synthetic-party1-f", 392]],
  truncated: false,
  own: true,
};

test("a member's grid shows only their own cells and no other member (058)", async () => {
  const { cleanBlock } = await import("./blocks.js");
  const grid = source(cleanMemberScope({ character: true, hidden_screens: [] }), [cleanBlock(PARTY)]);
  assert.match(grid, /synthetic-party1-f/);
  assert.match(grid, /머리 캐릭터명 스펙\(공명방\)/);
  assert.doesNotMatch(grid, /synthetic-party[234]/);
  // a block the read did not mark as the member's own never reaches their grid
  const notOwn = source(cleanMemberScope({ character: true, hidden_screens: [] }), [cleanBlock({ ...PARTY, own: false, rows: [["synthetic-party2-a", 1]] })]);
  assert.doesNotMatch(notOwn, /synthetic-party2-a/);
  // a stored item that carried names never reaches the 근거 of a bank card, for members or staff
  const named = cleanBlock({ ...PARTY, screen: "bank/split", cells: "synthetic-party2-a, synthetic-party3-f" });
  const leak = text(renderToStaticMarkup(h(BoundSheets, { blocks: [named], screen: "bank/split" })));
  assert.doesNotMatch(leak, /synthetic-party[234]/);
  assert.match(leak, /원본 탭 합성 공명방 편성 \. 내 캐릭터 칸만 보여요/);
  const staffNamed = text(renderToStaticMarkup(h(BoundSheets, { blocks: [cleanBlock({ ...PARTY, screen: "bank/split", own: false, cells: "synthetic-party2-a" })], screen: "bank/split" })));
  assert.doesNotMatch(staffNamed, /synthetic-party2-a/);
});

test("staff keep the item's cells in the 근거; own is true only when the database says so", async () => {
  const { cleanBlock, evidenceCells } = await import("./blocks.js");
  const staff = cleanBlock({ ...OWN });
  assert.equal(staff.own, false);
  assert.equal(cleanBlock({ ...OWN, own: "true" }).own, false);
  const html = text(renderToStaticMarkup(h(BoundSheets, { blocks: [staff], screen: "bank/split" })));
  assert.match(html, /원본 탭 합성 1주차 , 칸 A10:J18 \. 검사 통과 칸만 보여요\./);
  assert.equal(evidenceCells("A7:D7, A13:D13 외 3곳"), "A7:D7, A13:D13 외 3곳");
  assert.equal(evidenceCells("G8"), "G8");
  assert.equal(evidenceCells("C11 synthetic-party2-f"), "");
  assert.equal(evidenceCells(""), "");
});
