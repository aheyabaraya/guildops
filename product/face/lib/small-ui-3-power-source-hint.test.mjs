// QA 2026-11-30 (6차) item 3: 전투력 is the sheet's 장비 점수.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const { powerCaption, powerSourceHint, withRosterPower } = await import("./roster-power.js");
const { RosterTable } = await import("../features/guild/client/RosterSort.js");

// ---- 3. 전투력 = 시트의 장비 점수 ----

const POWER = { characters: [{ character_id: "c1", value: 1000, source: "sheet", sheet_tab: "길드원", sheet_cell: "C2", sheet_column: "장비 점수", gap: null }] };

test("전투력 from the sheet says it is the sheet's 장비 점수, and keeps the source text", () => {
  const rows = withRosterPower([{ character_id: "c1", name: "synthetic-a", power: 1000, attend_n: 1, attend_of: 2 }], POWER);
  assert.equal(rows[0].power_source, "시트 · 길드원!C2 (장비 점수)");
  assert.equal(powerSourceHint(rows[0].power_source), "시트의 장비 점수예요");
  assert.equal(powerCaption(rows), "전투력은 시트의 장비 점수예요");
  const html = renderToStaticMarkup(h(RosterTable, { rows }));
  assert.match(text(html), /전투력은 시트의 장비 점수예요/);
  assert.match(text(html), /시트 · 길드원!C2 \(장비 점수\)/);
  // no recorded source -> nothing is claimed
  assert.equal(powerCaption([{ name: "x", power: 1 }]), "");
  assert.equal(powerSourceHint(""), "");
});

