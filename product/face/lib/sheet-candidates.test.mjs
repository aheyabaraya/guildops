// 2026-12-01 (SQL 048): names read from a confirmed sheet wait on 명단 until the operator adds them. The AI never
// creates a character (D93). The operator sees 모두 추가 and per-row 추가/제외; an approver sees the names but cannot
// decide; the route lets only the operator add them all. Synthetic names only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { Candidates } = await import("../features/guild/participation.js");
const { createFixtureStore } = await import("./data/fixture.js");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");

const ROWS = [
  { candidate_id: 7, name: "합성-시트가", source: "sheet", sheet_tab: "길드원", sheet_cell: "A2" },
  { candidate_id: 8, name: "합성-시트나", source: "sheet", sheet_tab: "길드원", sheet_cell: "A3" },
];
const STATE = { period: "7d" };

test("the operator gets 모두 추가 and 추가/제외 for each sheet name, back on 명단", () => {
  const html = renderToStaticMarkup(h(Candidates, { guild: "g-fresh", role: "operator", state: STATE, candidates: ROWS, back: "roster", sheet: true }));
  const shown = text(html);
  assert.match(shown, /시트에서 읽은 이름/);
  assert.match(shown, /모두 추가 \(2명\)/);
  assert.match(shown, /시트에서 읽음 · 길드원!A2/);
  assert.equal((html.match(/value="approve_sheet_all"/g) || []).length, 1);
  assert.equal((html.match(/value="approve_candidate"/g) || []).length, 2);
  assert.equal((html.match(/value="reject_candidate"/g) || []).length, 2);
  assert.match(shown, / 추가 .* 제외 /);
  assert.equal((html.match(/name="tab" value="roster"/g) || []).length, 5); // every decision returns to 명단
  assert.doesNotMatch(html, /candidate_name/); // no manual add form on 명단
});

test("an approver sees the names but no button; no sheet names shows nothing", () => {
  const html = renderToStaticMarkup(h(Candidates, { guild: "g-fresh", role: "approver", state: STATE, candidates: ROWS, back: "roster", sheet: true }));
  assert.doesNotMatch(html, /approve_sheet_all|approve_candidate|reject_candidate/);
  assert.match(text(html), /총무 승인 대기/);
  assert.equal(renderToStaticMarkup(h(Candidates, { guild: "g-fresh", role: "operator", state: STATE, candidates: [], back: "roster", sheet: true })), "");
});

test("명단 기록 keeps its own list, labels and manual form", () => {
  const html = renderToStaticMarkup(h(Candidates, { guild: "g-zeus", role: "operator", state: STATE, candidates: [{ candidate_id: 1, name: "합성-직접", source: "manual" }] }));
  assert.match(text(html), /신규 인원 후보.*직접 올림.*명단에 넣기.*빼기/);
  assert.match(html, /name="candidate_name"/);
  assert.doesNotMatch(html, /approve_sheet_all/);
});

test("only the operator may add all; the route and the page wire the 명단 tab", () => {
  const route = read("../app/g/[guild]/roster/route.js");
  assert.match(route, /OPERATOR_ACTIONS = new Set\(\[[^\]]*"approve_sheet_all"/);
  assert.match(route, /approveSheetCandidates\(\{ guildId: guild, actorId \}\)/);
  const page = read("../app/g/[guild]/page.js");
  assert.match(page, /store\.sheetCandidates\(/);
  const view = read("../features/guild/view.js");
  assert.match(view, /<Candidates[^>]*candidates=\{data\.sheet_candidates\}[^>]*back="roster"[^>]*sheet/);
});

test("fixture store: 모두 추가 makes characters only from pending sheet names", async () => {
  const store = createFixtureStore();
  store.state.rosterCandidates = [
    { id: 1, guildId: "g-zeus", name: "합성-시트가", source: "sheet", status: "pending" },
    { id: 2, guildId: "g-zeus", name: "합성-직접", source: "manual", status: "pending" },
  ];
  assert.deepEqual((await store.sheetCandidates({ guildId: "g-zeus" })).map((row) => row.name), ["합성-시트가"]);
  const out = await store.approveSheetCandidates({ guildId: "g-zeus", actorId: "u-zeus-op" });
  assert.equal(out.approved, 1);
  assert.ok(store.state.characters.some((row) => row.guildId === "g-zeus" && row.name === "합성-시트가"));
  assert.ok(!store.state.characters.some((row) => row.name === "합성-직접"));
  assert.equal(store.state.rosterCandidates[1].status, "pending");
});
