// QA 2026-11-30 (6차) item 2: a raw ISO timestamp on 내 현황 and the roster.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const RAW_ISO = /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}|\+00:00|\.\d{6}/;
const { formatMeasuredAt } = await import("./display.js");
const { powerDisplay } = await import("./roster-filter.js");
const { combatLine } = await import("../features/home/view.js");
const { RosterTable } = await import("../features/guild/client/RosterSort.js");

// ---- 2. no raw timestamp ----

test("a raw ISO timestamp never reaches a screen: 내 현황 전투력 줄", () => {
  const line = combatLine({ value: 1000, measured_at: "2026-11-30T09:45:26.666563+00:00" });
  assert.doesNotMatch(line, RAW_ISO);
  assert.equal(line, "전투력 · 1,000 · 2026-11-30 18:45 기준");
  // date-only values stay; unreadable ones are dropped, never printed
  assert.equal(combatLine({ value: 1000, measured_at: "2026-11-30" }), "전투력 · 1,000 · 2026-11-30 기준");
  assert.equal(combatLine({ value: 1000, measured_at: "not a time" }), "전투력 · 1,000");
  assert.equal(combatLine({ value: null, measured_at: "2026-11-30T09:45:26+00:00" }), "전투력 · 아직 연결 전");
});

test("formatMeasuredAt reads UTC and offsets as KST, and a day boundary moves the date", () => {
  assert.equal(formatMeasuredAt("2026-11-30T15:30:00+00:00"), "2026-12-01 00:30");
  assert.equal(formatMeasuredAt("2026-11-30T18:45:00+09:00"), "2026-11-30 18:45");
  assert.equal(formatMeasuredAt("2026-11-30T09:45:26.666563Z"), "2026-11-30 18:45");
  assert.equal(formatMeasuredAt(""), "");
  assert.equal(formatMeasuredAt(null), "");
});

test("the roster shows the same readable time, in the cell and in the detail", () => {
  assert.equal(powerDisplay({ power: 1000, measured_at: "2026-11-30T09:45:26.666563+00:00" }), "1000 · 2026-11-30 18:45");
  const html = renderToStaticMarkup(
    h(RosterTable, { rows: [{ character_id: "c1", name: "synthetic-a", power: 1000, measured_at: "2026-11-30T09:45:26.666563+00:00", attend_n: 1, attend_of: 2 }] }),
  );
  assert.doesNotMatch(html, RAW_ISO);
});

