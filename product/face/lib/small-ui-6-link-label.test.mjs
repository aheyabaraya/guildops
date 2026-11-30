// QA 2026-11-30 (6차) item 6: "참여 기록 열기" opened the "명단 기록" tab.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const { SCREEN_TAB, jobItems, screenTarget } = await import("./jobs/actions.js");
const { BANK_TABS_ALL, guildTabsFor } = await import("./query.js");
const ISSUE = (kind, apply, extra = {}) => ({ kind, severity: "info", guild_apply: apply, retry: false, message: "m", code: "c", tab_index: 1, cells: [], count: 1, ...extra });
const JOB = (status, issues, extra = {}) => ({ job_id: "11111111-2222-4333-8444-555555555555", status, issues, unfinished: false, guide: null, gates: {}, steps: [], ...extra });

// ---- 6. the link says the tab's own name ----

test("a link label names the tab it opens, for every screen the guide can name", () => {
  const visible = { guild: new Map(guildTabsFor("operator")), bank: new Map(BANK_TABS_ALL) };
  for (const [written, tab] of Object.entries(SCREEN_TAB)) {
    for (const [area, id] of [["길드관리", "guild"], ["은행관리", "bank"]]) {
      const name = visible[id].get(tab);
      if (!name) continue; // that tab does not live in this area
      const target = screenTarget(`${area} › ${written}`);
      assert.equal(target.area, id);
      assert.equal(target.tab, tab);
      assert.equal(target.label, `${area} › ${name}`, `${written} -> ${name}`);
    }
  }
});

test("길드관리 › 참여 기록 opens the 명단 기록 tab and says 명단 기록", () => {
  const target = screenTarget("길드관리 › 참여 기록");
  assert.equal(target.tab, "raids");
  assert.equal(target.label, "길드관리 › 명단 기록");
  const [item] = jobItems(
    JOB("confirmed", [ISSUE("reupload_changed_tab", "pending")], { guide: { headline: "h", next_steps: [], issues: [], tabs: [{ tab_index: 1, area: "길드관리", screens: ["길드관리 › 참여 기록"] }] } }),
    { guild: "g-test", role: "operator" },
  );
  assert.equal(item.action.label, "길드관리 › 명단 기록 열기");
  assert.match(item.action.href, /tab=raids/);
  // a suffix after the tab name stays
  assert.equal(screenTarget("길드관리 › 기여 · 총무 ‘전투력 올리기’").label, "길드관리 › 기여 · 총무 ‘전투력 올리기’");
});
