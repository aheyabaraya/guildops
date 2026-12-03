// UI redesign 2026-12-03 P1-4 (D110). RatioPanel render: operator cards + apply, approver/member read-only,
// repeated sentences gone, member preview has no roster names, 더 보기 at the card bottom, 375px CSS.
// Synthetic ratio objects and names only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

import { splitWeightedPools } from "../../lib/data/splits.js";
import { NO_ADJUSTABLE_RATIO_CELLS } from "../../lib/ratio/sheet-fact.js";
import { moneyText } from "./ratio-preview.js";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { RatioPanel } = await import("./RatioPanel.js");

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const NAMES = ["synthetic-alpha", "synthetic-bravo", "synthetic-charlie", "synthetic-delta", "synthetic-echo", "synthetic-foxtrot", "synthetic-golf"];

function templateRatio() {
  return {
    approved: {
      version: 1,
      method: "combat_power",
      origin: "template",
      approved_at: "2026-11-20T00:00:00.000Z",
      ratios: [],
    },
    draft: null,
    sheet_default: null,
    sheetSource: "none",
    sheetSourceReason: "no_policy",
    split_default: { method: "combat_power", params: {} },
    history: [{ version: 1, method: "combat_power", origin: "template", status: "approved", approved_by: "synthetic-operator" }],
  };
}

function people(n) {
  return Array.from({ length: n }, (_, i) => ({
    character_id: `c-${i + 1}`,
    name: NAMES[i] || `synthetic-${i + 1}`,
    power: 1000 * (i + 1),
    attend_n: 1,
  }));
}

function render(role, ratio = templateRatio(), rows = people(4)) {
  return renderToStaticMarkup(h(RatioPanel, { guild: "g-synth", role, ratio, ratioResults: [], rows }));
}

const GONE = [
  "이 비율은 「시트 공식」 방식으로 나누는 기록에만 적용돼요",
  "다음 보상 초안의 분배 방식이",
  "비율을 바꾸려면 고친 뒤 「적용해요」를 눌러요",
  "비율 고치기",
  "적용 전 초안 없음",
  "검토 중인 초안이 없어요",
  "금액 미리 보기",
  "금액을 적으면 지금 비율과 초안 비율의 결과를 나란히 보여요",
  "보상 등록에서 「참여·전투력 비율」로 만드는 새 초안에 적용돼요",
];

test("operator sees method cards with the chosen one marked and one apply button", () => {
  const html = render("operator");
  assert.equal((html.match(/data-chosen="yes"/g) || []).length, 1);
  assert.match(html, /name="ratio_method"/);
  assert.match(html, /이 방식으로 적용해요/);
  assert.match(html, /id="ratio-preview"/);
  assert.match(html, /id="ratio-methods"/);
});

test("approver and member read only", () => {
  for (const role of ["approver", "member"]) {
    const html = render(role);
    assert.doesNotMatch(html, /id="ratio-methods"/, role);
    assert.doesNotMatch(html, /type="range"/, role);
    assert.doesNotMatch(html, /name="action" value="apply"/, role);
    assert.match(html, /이 길드는/, role);
    assert.match(html, /id="ratio-preview"/, role);
  }
});

test("the repeated sentences are gone", () => {
  for (const role of ["operator", "approver", "member"]) {
    const html = render(role);
    for (const line of GONE) {
      assert.equal(html.includes(line), false, `${role}: ${line}`);
    }
    assert.doesNotMatch(html, /id="ratio-template-mix-note"/);
  }
});

test("a member preview shows no roster names", () => {
  const rows = people(4);
  const html = render("member", templateRatio(), rows);
  for (const name of rows.map((row) => row.name)) {
    assert.equal(html.includes(name), false, name);
  }
});

test("preview over five rows has 더 보기 (n) at the card bottom", () => {
  const html = render("operator", templateRatio(), people(7));
  assert.match(html, /더 보기 \(2\)/);
  assert.match(html, /접기/);
});

test("a read-only weighted preview uses the approved pair, never the empty-formula sentence", () => {
  const ratio = {
    approved: {
      version: 1,
      method: "sheet_formula",
      origin: "template",
      approved_at: "2026-11-20T00:00:00.000Z",
      ratios: [
        { key: "w1", role: "participation", label: "참여 비율", pct: 100, group: "weights" },
        { key: "w2", role: "power", label: "전투력 비율", pct: 0, group: "weights" },
      ],
    },
    draft: null,
    sheet_default: null,
    sheetSource: "none",
    sheetSourceReason: "no_policy",
    split_default: { method: "sheet_formula", params: { w_participation: 1, w_power: 0 } },
    history: [],
  };
  const rows = people(3).map((row) => ({ ...row, attend_n: 0 }));
  const shipped = splitWeightedPools(10000, 100, 0, rows.map((row) => row.power));
  for (const role of ["approver", "member"]) {
    const html = render(role, ratio, rows);
    assert.equal(html.includes("이 값으로는 미리 볼 수 없어요"), false, role);
    const preview = html.includes('id="ratio-preview-rows"') ? html.slice(html.indexOf('id="ratio-preview-rows"')) : html;
    for (const share of shipped.shares) {
      assert.ok(preview.includes(moneyText(share.toString())), `${role}: ${share}`);
    }
    assert.ok(preview.includes(moneyText(shipped.remainder.toString())), `${role}: residue`);
  }
});

test("a sheet formula number row is named, never the key", () => {
  const ratio = {
    approved: {
      version: 1,
      method: "sheet_formula",
      origin: "sheet",
      approved_at: "2026-11-20T00:00:00.000Z",
      ratios: [
        { key: "w1", role: "participation", label: "합성 참여 비율", pct: 50, adjustable: true, group: "weights" },
        { key: "w2", role: "power", label: "합성 전투력 비율", pct: 50, adjustable: true, group: "weights" },
        { key: "c1", role: "other", label: "", pct: null, adjustable: false, group: "factors", source: { kind: "formula_literal" } },
      ],
    },
    draft: null,
    sheet_default: {
      version: 1,
      ratios: [
        { key: "w1", pct: 50 },
        { key: "w2", pct: 50 },
        { key: "c1", pct: null },
      ],
    },
    sheetSource: "db_first_version",
    history: [],
  };
  const html = render("operator", ratio);
  assert.equal(html.includes(">c1<"), false);
  assert.match(html, /시트 공식 안의 숫자/);
});

test("the no-adjustable-cells sentence is said once", () => {
  const ratio = {
    approved: null,
    draft: null,
    sheet_default: { version: null, ratios: [], from: "work_server" },
    sheetSource: "work_server",
    sheetSourceReason: "no_rows",
    split_default: { method: "equal_split", params: {} },
    history: [],
  };
  const html = render("operator", ratio);
  assert.equal(html.split(NO_ADJUSTABLE_RATIO_CELLS).length - 1, 1);
  assert.match(html, /id="ratio-sheet-default-empty"/);
});

test("375px: nothing is wider than the screen", () => {
  const css = read("./ratio.module.css");
  assert.match(css, /min-width:\s*0/);
  const boardStart = css.indexOf(".board {");
  const media = css.indexOf("@media (min-width: 900px)");
  assert.ok(boardStart >= 0 && media > boardStart);
  const baseBoard = css.slice(boardStart, media);
  assert.doesNotMatch(baseBoard, /grid-template-columns/);
  const wide = css.slice(media);
  assert.match(wide, /\.board \{[^}]*grid-template-columns: minmax\(0,\s*1\.2fr\) minmax\(0,\s*1fr\)/s);
  assert.match(css, /grid-template-columns: repeat\(auto-fit, minmax\([^,]+,\s*1fr\)\)/);
  assert.match(css, /input\[type="range"\] \{[^}]*width:\s*100%/s);
  for (const match of css.matchAll(/(?:^|[^-])width:\s*(\d+)px/gm)) {
    const n = Number(/(\d+)px/.exec(match[0])[1]);
    assert.ok(n <= 375, match[0]);
  }
});
