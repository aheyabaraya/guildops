// 2026-12-01 (SQL 053, D97): a sheet name the operator excluded (제외) stays out of later uploads. On 명단 the operator
// sees those names folded under the sheet names (제외한 이름 N) and can put one back (다시 후보로 -> pending again, never
// a character). An approver or member sees no such list or button. Synthetic names only.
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

const PENDING = [{ candidate_id: 7, name: "합성-시트가", source: "sheet", sheet_tab: "길드원", sheet_cell: "A2" }];
const EXCLUDED = [
  { candidate_id: 9, name: "합성-시트다", source: "sheet", sheet_tab: "길드원", sheet_cell: "A4" },
  { candidate_id: 8, name: "합성-시트나", source: "sheet", sheet_tab: "길드원", sheet_cell: "A3" },
];
const STATE = { period: "7d" };
const render = (props) =>
  renderToStaticMarkup(h(Candidates, { guild: "g-fresh", state: STATE, back: "roster", sheet: true, ...props }));

test("the operator sees 제외한 이름 N folded under the sheet names, each with 다시 후보로 back to 명단", () => {
  const html = render({ role: "operator", candidates: PENDING, excluded: EXCLUDED });
  const shown = text(html);
  assert.match(html, /<details class="ui-fold excluded-names" id="excluded-sheet-names">/);
  assert.doesNotMatch(html, /<details class="ui-fold excluded-names"[^>]* open/); // folded
  assert.match(shown, /제외한 이름 2/);
  assert.match(shown, /합성-시트다 시트에서 읽음 · 길드원!A4 다시 후보로/);
  assert.equal((html.match(/value="restore_candidate"/g) || []).length, 2);
  assert.match(html, /name="candidate_id" value="9"/);
  assert.equal((html.match(/name="tab" value="roster"/g) || []).length, 5); // 모두 추가, 추가, 제외, two restores
  // the excluded list comes after the pending sheet names
  assert.ok(shown.indexOf("합성-시트가") < shown.indexOf("제외한 이름 2"));
});

test("only excluded names: the section stays, without 모두 추가", () => {
  const html = render({ role: "operator", candidates: [], excluded: EXCLUDED.slice(0, 1) });
  assert.match(text(html), /시트에서 읽은 이름.*기다리는 후보가 없어요.*제외한 이름 1/);
  assert.doesNotMatch(html, /approve_sheet_all/);
  assert.equal(render({ role: "operator", candidates: [], excluded: [] }), "");
});

test("an approver or member never sees the excluded names or the restore button", () => {
  for (const role of ["approver", "member"]) {
    const html = render({ role, candidates: PENDING, excluded: EXCLUDED });
    assert.doesNotMatch(html, /restore_candidate|제외한 이름|합성-시트다/);
    assert.equal(render({ role, candidates: [], excluded: EXCLUDED }), "");
  }
});

test("명단 기록 (not the sheet list) has no excluded list", () => {
  const html = renderToStaticMarkup(
    h(Candidates, { guild: "g-zeus", role: "operator", state: STATE, candidates: [{ candidate_id: 1, name: "합성-직접", source: "manual" }], excluded: EXCLUDED }),
  );
  assert.doesNotMatch(html, /restore_candidate|제외한 이름/);
});

test("the route lets only the operator restore; the page loads the list for the operator only", () => {
  const route = read("../app/g/[guild]/roster/route.js");
  assert.match(route, /OPERATOR_ACTIONS = new Set\(\[[^\]]*"restore_candidate"/);
  assert.match(route, /store\.restoreCandidate\(\{ guildId: guild, actorId, candidateId: fields\.candidate_id \}\)/);
  assert.match(route, /candidate_already_pending: "candidate-pending"/);
  assert.match(route, /fields\.tab === "roster" \? "candidate-excluded" : "candidate-rejected"/);
  const page = read("../app/g/[guild]/page.js");
  assert.match(page, /payload\.role === "operator" && typeof store\.excludedSheetNames === "function"/);
  const view = read("../features/guild/view.js");
  assert.match(view, /<Candidates[^>]*excluded=\{data\.excluded_sheet_names\}[^>]*sheet/);
  const postgres = read("./data/postgres.js");
  assert.match(postgres, /guildops_v07\.excluded_sheet_names\(/);
  assert.match(postgres, /guildops_v07\.restore_roster_candidate\(/);
});

test("fixture store: an excluded sheet name is listed once and 다시 후보로 makes it pending, never a character", async () => {
  const store = createFixtureStore();
  store.state.rosterCandidates = [
    { id: 1, guildId: "g-zeus", name: "합성-시트가", source: "sheet", status: "rejected" },
    { id: 2, guildId: "g-zeus", name: "합성-시트가", source: "sheet", status: "rejected" },
    { id: 3, guildId: "g-zeus", name: "합성-직접", source: "manual", status: "rejected" },
    { id: 4, guildId: "g-zeus", name: "합성-시트나", source: "sheet", status: "pending" },
  ];
  const before = store.state.characters.length;
  assert.deepEqual((await store.excludedSheetNames({ guildId: "g-zeus" })).map((row) => [row.candidate_id, row.name]), [[2, "합성-시트가"]]);
  await assert.rejects(store.restoreCandidate({ guildId: "g-zeus", candidateId: 3 }), /candidate_not_excluded/);
  await assert.rejects(store.restoreCandidate({ guildId: "g-zeus", candidateId: 4 }), /candidate_not_excluded/);
  await store.restoreCandidate({ guildId: "g-zeus", candidateId: 2 });
  assert.equal(store.state.rosterCandidates[1].status, "pending");
  assert.deepEqual(await store.excludedSheetNames({ guildId: "g-zeus" }), []);
  await assert.rejects(store.restoreCandidate({ guildId: "g-zeus", candidateId: 1 }), /candidate_already_pending/);
  assert.equal(store.state.characters.length, before);
});

// 2026-12-01 walkthrough #6: an excluded name still appeared under "시트의 전투력 열에 있지만 명단에 없는 이름".
test("an excluded name is left out of the power column's unmatched list on 명단", async () => {
  const { withoutExcludedNames } = await import("./roster-power.js");
  const rows = [{ name: "synthetic-week-foxtrot", text: "명단에 없는 이름이에요" }, { name: "synthetic-week-golf", text: "" }];
  const shown = withoutExcludedNames(rows, [{ candidate_id: 7, name: "synthetic-week-foxtrot" }]);
  assert.deepEqual(shown.map((row) => row.name), ["synthetic-week-golf"]);
  assert.equal(withoutExcludedNames(rows, null).length, 2, "an approver (no list) gets 055's answer as it is");
  const view = readFileSync(new URL("../features/guild/view.js", import.meta.url), "utf8");
  assert.match(view, /withoutExcludedNames\(data\.power_unmatched, data\.excluded_sheet_names\)/);
  assert.doesNotMatch(view, /<UnmatchedPower rows=\{data\.power_unmatched\}/);
});
