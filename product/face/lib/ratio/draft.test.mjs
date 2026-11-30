import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { draftStart, methodLabel, readDraftFields, sheetRowWhy } from "./draft.js";

const FACE = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const form = (entries) => new Map(Object.entries(entries));

// The QA walkthrough (2026-11-30): no approved version, the work server's policy had no ratio rows.
const NO_RATIOS = { approved: null, draft: null, sheet_default: { version: null, ratios: [], from: "work_server" }, sheetSource: "work_server", split_default: { method: "equal_split", params: {} } };

test("bad case: a guild without sheet ratios gets a draft control from its default method", () => {
  for (const ratio of [NO_RATIOS, { approved: null, sheet_default: null, sheetSource: "none", sheetSourceReason: "off" }, { approved: null, sheet_default: null, sheetSource: "none", sheetSourceReason: "no_policy" }]) {
    const start = draftStart(ratio);
    assert.equal(start.canDraft, true, `a draft can start (${ratio.sheetSourceReason || ratio.sheetSource})`);
    assert.equal(start.basis, "template");
    assert.equal(start.method, "equal_split");
    assert.deepEqual(start.methods.map((m) => m.key), ["equal_split", "combat_power", "sheet_formula"]);
    assert.deepEqual(start.rows.map((r) => [r.key, r.start, r.editable]), [["w1", 50, true], ["w2", 50, true]]);
    assert.match(start.reason, /기본 방식/);
    assert.ok(start.rows.every((r) => r.why), "every field says why it can move");
  }
  assert.match(draftStart(NO_RATIOS).reason, /비율 칸이 없어요/);
});

test("the template starts from the approved template method and weights", () => {
  const start = draftStart({ approved: { origin: "template", method: "sheet_formula", params: { w_participation: 0.7, w_power: 0.3 }, ratios: [] } });
  assert.equal(start.method, "sheet_formula");
  assert.deepEqual(start.rows.map((r) => r.start), [70, 30]);
  assert.equal(methodLabel("sheet_formula", "template"), "참여·전투력 비율");
  assert.equal(methodLabel("sheet_formula", "sheet", { sheet_formula: "시트 공식" }), "시트 공식");
});

test("a server that cannot be reached does not let a template quietly replace possible sheet ratios", () => {
  const start = draftStart({ approved: null, sheet_default: null, sheetSource: "none", sheetSourceReason: "unavailable" });
  assert.equal(start.canDraft, false);
  assert.match(start.reason, /연결하지 못해/);
  assert.equal(readDraftFields(start, form({})).ok, false);
});

test("a sheet guild starts from the sheet default values; a fixed row says why it cannot move", () => {
  const sheet = {
    approved: null,
    sheetSource: "work_server",
    sheet_default: {
      from: "work_server",
      ratios: [
        { key: "w1", label: "합성 전투력 비율", group: "weights", pct: 50, adjustable: true, source: { tab_index: 1, cell: "B2" } },
        { key: "w2", label: "합성 참여 비율", group: "weights", pct: 50, adjustable: true },
        { key: "c1", label: "", group: "factors", pct: null, adjustable: false, source: { kind: "formula_literal" } },
        { key: "r1", label: "뗄 비율", group: "cut", pct: 20, adjustable: true },
        { key: "f2", label: "합성 배율", group: "factors", pct: 160, adjustable: true, derived_by: "r1" },
      ],
    },
    sheet_doc: { method: "sheet_formula" },
  };
  const start = draftStart(sheet);
  assert.equal(start.basis, "sheet_server");
  assert.deepEqual(start.rows.filter((r) => r.editable).map((r) => [r.key, r.start]), [["w1", 50], ["w2", 50]]);
  assert.match(start.rows.find((r) => r.key === "c1").why, /lift/);
  assert.match(start.rows.find((r) => r.key === "r1").why, /정책 값/);
  assert.match(start.rows.find((r) => r.key === "f2").why, /판매 합계/);
  assert.match(start.rows.find((r) => r.key === "w1").why, /탭 1 · B2/);
  // The approved sheet version is adjusted from the sheet default, not from the last approved value.
  const adjusted = draftStart({
    approved: { origin: "sheet", method: "sheet_formula", ratios: [{ key: "w1", pct: 70, adjustable: true }, { key: "w2", pct: 30, adjustable: true }] },
    sheet_default: { version: 1, ratios: [{ key: "w1", pct: 50 }, { key: "w2", pct: 50 }] },
  });
  assert.equal(adjusted.basis, "sheet_approved");
  assert.deepEqual(adjusted.rows.map((r) => r.start), [50, 50]);
});

test("bad case: weights that do not sum to 100 are refused before the store", () => {
  const template = draftStart(NO_RATIOS);
  assert.deepEqual(readDraftFields(template, form({ ratio_method: "sheet_formula", pct_w1: "60", pct_w2: "30" })), { ok: false, code: "pct_not_100", total: 90 });
  assert.equal(readDraftFields(template, form({ ratio_method: "sheet_formula", pct_w1: "150", pct_w2: "-50" })).code, "bad_percent");
  assert.equal(readDraftFields(template, form({ ratio_method: "custom" })).code, "method_unknown");
  assert.deepEqual(readDraftFields(template, form({ ratio_method: "sheet_formula", pct_w1: "70", pct_w2: "30" })), {
    ok: true, method: "sheet_formula", ratios: [{ key: "w1", pct: 70 }, { key: "w2", pct: 30 }],
  });
  // 엔빵·전투력 have no ratio: the weight fields on the same form are not sent.
  assert.deepEqual(readDraftFields(template, form({ ratio_method: "combat_power", pct_w1: "60", pct_w2: "30" })), { ok: true, method: "combat_power", ratios: [] });
  const sheet = draftStart({ approved: { origin: "sheet", method: "sheet_formula", ratios: [{ key: "w1", pct: 50, adjustable: true }, { key: "w2", pct: 50, adjustable: true }, { key: "c1", pct: null, adjustable: false }] } });
  assert.deepEqual(readDraftFields(sheet, form({ pct_w1: "49", pct_w2: "50" })), { ok: false, code: "pct_not_100", total: 99 });
  // A fixed row in the request is never sent on (the store refuses it too).
  assert.deepEqual(readDraftFields(sheet, form({ pct_w1: "60", pct_w2: "40", pct_c1: "10" })).ratios, [{ key: "w1", pct: 60 }, { key: "w2", pct: 40 }]);
});

test("sheetRowWhy: only adjustable, non-derived, non-cut rows are editable", () => {
  assert.equal(sheetRowWhy({ adjustable: true, group: "weights", pct: 50 }).editable, true);
  assert.equal(sheetRowWhy({ adjustable: true, group: "factors", pct: 160 }).editable, true);
  assert.equal(sheetRowWhy({ adjustable: true, group: "factors", pct: 160, derived_by: "r1" }).editable, false);
  assert.equal(sheetRowWhy({ adjustable: true, group: "cut", pct: 20 }).editable, false);
  assert.equal(sheetRowWhy({ adjustable: false, pct: 30 }).editable, false);
});

test("bad case: the preview amount never goes into the address", () => {
  const page = readFileSync(join(FACE, "app/g/[guild]/page.js"), "utf8");
  assert.equal(/query\.budget/.test(page), false, "the page does not read ?budget");
  const panel = readFileSync(join(FACE, "features/guild/RatioPanel.js"), "utf8");
  assert.equal(/method="get"/.test(panel), false, "no GET form on the ratio tab");
  assert.equal(/name="budget"/.test(panel), false);
  const preview = readFileSync(join(FACE, "features/guild/client/RatioPreview.js"), "utf8");
  assert.match(preview, /preventDefault/, "the preview form is never submitted");
  assert.equal(/action=|method=|router|location/.test(preview), false, "the preview neither navigates nor posts");
  // The panel's draft control comes from draftStart, not from an approved version existing.
  assert.match(panel, /draftStart\(ratio\)/);
  assert.equal(/role === "operator" && approved \?/.test(panel), false);
});
