import assert from "node:assert/strict";
import { test } from "node:test";

import { splitEqual, splitByPower, splitWeightedPools, splitSheetFormula } from "../../lib/data/splits.js";
import { draftStart } from "../../lib/ratio/draft.js";
import {
  approvedPair,
  currentMethod,
  foldRows,
  methodCards,
  methodSentence,
  previewPeople,
  previewSplit,
  weightPair,
} from "./ratio-preview.js";

const PEOPLE = [
  { key: "c-a", label: "synthetic-alpha", power: 1000, participation: 2 },
  { key: "c-b", label: "synthetic-bravo", power: 3000, participation: 1 },
  { key: "c-c", label: "synthetic-charlie", power: 6000, participation: 2 },
  { key: "c-d", label: "synthetic-delta", power: 2000, participation: 1 },
];
const POWERS = PEOPLE.map((row) => row.power);
const PAIR_50 = {
  a: { key: "w1", label: "참여 비율", value: 50, role: "participation" },
  b: { key: "w2", label: "전투력 비율", value: 50, role: "power" },
};

function amountsOf(result) {
  return result.rows.map((row) => row.amount);
}

test("method cards list the guild's options and mark the chosen one", () => {
  const templateStart = draftStart({
    approved: { origin: "template", method: "combat_power", ratios: [] },
    sheet_default: null,
    sheetSource: "none",
    sheetSourceReason: "no_policy",
  });
  const templateCards = methodCards(templateStart, currentMethod({ approved: { origin: "template", method: "combat_power" } }));
  assert.equal(templateCards.length, 3);
  assert.deepEqual(templateCards.map((card) => card.key), ["equal_split", "combat_power", "sheet_formula"]);
  assert.equal(templateCards.filter((card) => card.chosen).length, 1);
  assert.equal(templateCards.find((card) => card.chosen).key, "combat_power");
  assert.equal(templateCards.find((card) => card.key === "combat_power").value, "combat_power");

  const sheetStart = draftStart({
    approved: {
      origin: "sheet",
      method: "sheet_formula",
      ratios: [
        { key: "w1", pct: 50, adjustable: true },
        { key: "w2", pct: 50, adjustable: true },
      ],
    },
    sheet_default: { ratios: [{ key: "w1", pct: 50 }, { key: "w2", pct: 50 }] },
  });
  const sheetCards = methodCards(sheetStart, currentMethod({ approved: { origin: "sheet", method: "sheet_formula" } }));
  assert.equal(sheetCards.length, 1);
  assert.equal(sheetCards[0].key, "sheet");
  assert.equal(sheetCards[0].chosen, true);
  assert.equal(sheetCards[0].value, undefined);
  assert.equal(sheetCards.some((card) => card.key === "equal_split"), false);
});

test("the preview equals the shipped split for the same inputs", () => {
  const budget = "10000";
  const equal = splitEqual(budget, PEOPLE.length);
  const equalPreview = previewSplit({ method: "equal_split", budget, people: PEOPLE, pair: PAIR_50 });
  assert.equal(equalPreview.ok, true);
  assert.equal(equalPreview.kind, "people");
  assert.deepEqual(amountsOf(equalPreview), equal.shares.map((n) => n.toString()));
  assert.equal(equalPreview.residue, equal.remainder.toString());

  const power = splitByPower(budget, POWERS);
  const powerPreview = previewSplit({ method: "combat_power", budget, people: PEOPLE, pair: PAIR_50 });
  assert.equal(powerPreview.ok, true);
  assert.deepEqual(amountsOf(powerPreview), power.shares.map((n) => n.toString()));
  assert.equal(powerPreview.residue, power.remainder.toString());

  const mix = splitWeightedPools(budget, 50, 50, POWERS);
  const mixPreview = previewSplit({ method: "sheet_formula", budget, people: PEOPLE, pair: PAIR_50 });
  assert.equal(mixPreview.ok, true);
  assert.deepEqual(amountsOf(mixPreview), mix.shares.map((n) => n.toString()));
  assert.equal(mixPreview.residue, mix.remainder.toString());

  const sheet = splitSheetFormula(
    budget,
    { w_participation: 0.5, w_power: 0.5 },
    PEOPLE.map((row) => ({ participation: row.participation, power: row.power })),
  );
  const sheetPreview = previewSplit({ method: "sheet", budget, people: PEOPLE, pair: PAIR_50 });
  assert.equal(sheetPreview.ok, true);
  assert.deepEqual(amountsOf(sheetPreview), sheet.shares.map((n) => n.toString()));
  assert.equal(sheetPreview.residue, sheet.remainder.toString());
});

test("moving the weight changes the preview", () => {
  const at50 = previewSplit({ method: "sheet_formula", budget: "10000", people: PEOPLE, pair: PAIR_50 });
  const pair80 = {
    a: { ...PAIR_50.a, value: 80 },
    b: { ...PAIR_50.b, value: 20 },
  };
  const at80 = previewSplit({ method: "sheet_formula", budget: "10000", people: PEOPLE, pair: pair80 });
  assert.equal(at50.ok, true);
  assert.equal(at80.ok, true);
  assert.notDeepEqual(amountsOf(at50), amountsOf(at80));
  const shipped = splitWeightedPools(10000, 80, 20, POWERS);
  assert.deepEqual(amountsOf(at80), shipped.shares.map((n) => n.toString()));
  assert.equal(at80.residue, shipped.remainder.toString());
});

test("a missing power is refused, never counted as 0", () => {
  const people = PEOPLE.map((row, i) => (i === 1 ? { ...row, power: null } : row));
  for (const method of ["combat_power", "sheet_formula", "sheet"]) {
    const out = previewSplit({ method, budget: "10000", people, pair: PAIR_50 });
    assert.equal(out.ok, false, method);
    assert.equal(out.code, "missing_power", method);
  }
});

test("a member preview carries no names", () => {
  const rows = PEOPLE.map((row) => ({
    character_id: row.key,
    name: row.label,
    power: row.power,
    attend_n: row.participation,
  }));
  const { people } = previewPeople(rows, { member: true });
  for (const person of people) {
    for (const name of rows.map((row) => row.name)) {
      assert.equal(String(person.label).includes(name), false, person.label);
      assert.equal(String(person.key).includes(name), false, person.key);
    }
  }
});

test("period attendees first, the roster when nobody attended", () => {
  const rows = [
    { name: "synthetic-alpha", attend_n: 2, power: 1 },
    { name: "synthetic-bravo", attend_n: 0, power: 1 },
  ];
  const period = previewPeople(rows);
  assert.equal(period.basis, "period");
  assert.equal(period.people.length, 1);
  assert.equal(period.people[0].label, "synthetic-alpha");

  const roster = previewPeople([{ name: "synthetic-alpha", attend_n: 0, power: 1 }]);
  assert.equal(roster.basis, "roster");
  assert.equal(roster.people.length, 1);

  const none = previewPeople([]);
  assert.equal(none.basis, "none");
  assert.deepEqual(none.people, []);
});

test("the sentence uses the right particle", () => {
  assert.equal(methodSentence("엔빵"), "이 길드는 엔빵으로 나눠요");
  assert.equal(methodSentence("참여·전투력 비율"), "이 길드는 참여·전투력 비율로 나눠요");
  assert.equal(methodSentence("시트 공식"), "이 길드는 시트 공식으로 나눠요");
});

test("more than five rows fold", () => {
  const rows = Array.from({ length: 7 }, (_, i) => ({ key: `p-${i + 1}` }));
  const { shown, rest } = foldRows(rows);
  assert.equal(shown.length, 5);
  assert.equal(rest.length, 2);
});

test("approvedPair reads participation and power weights from the approved board", () => {
  const template = approvedPair({
    origin: "template",
    method: "sheet_formula",
    ratios: [
      { key: "w1", role: "participation", label: "참여 비율", pct: 100, group: "weights" },
      { key: "w2", role: "power", label: "전투력 비율", pct: 0, group: "weights" },
    ],
  });
  assert.equal(template.a.role, "participation");
  assert.equal(template.a.value, 100);
  assert.equal(template.b.role, "power");
  assert.equal(template.b.value, 0);

  const sheet = approvedPair({
    origin: "sheet",
    method: "sheet_formula",
    ratios: [
      { key: "w1", role: "power", label: "합성 전투력 비율", pct: 40 },
      { key: "w2", role: "participation", label: "합성 참여 비율", pct: 60 },
      { key: "c1", role: "other", label: "", pct: null },
      { key: "r1", role: "other", label: "뗄 비율", pct: 20, group: "cut" },
    ],
  });
  assert.equal(sheet.a.key, "w2");
  assert.equal(sheet.a.role, "participation");
  assert.equal(sheet.a.value, 60);
  assert.equal(sheet.b.key, "w1");
  assert.equal(sheet.b.role, "power");
  assert.equal(sheet.b.value, 40);

  assert.equal(
    approvedPair({
      ratios: [
        { key: "w1", role: "participation", pct: 100, group: "weights" },
        { key: "w2", role: "power", pct: 0, group: "factors" },
      ],
    }),
    null,
  );
  assert.equal(
    approvedPair({
      ratios: [
        { key: "w1", role: "participation", pct: 50 },
        { key: "w2", label: "전투력 비율", pct: 50 },
      ],
    }),
    null,
  );
  assert.equal(approvedPair({ ratios: [{ key: "w1", role: "participation", pct: 100 }] }), null);
  assert.equal(approvedPair({ ratios: [] }), null);
  assert.equal(approvedPair(null), null);
});

test("weightPair orders participation then power from sheet roles", () => {
  const start = draftStart({
    approved: {
      origin: "sheet",
      method: "sheet_formula",
      ratios: [
        { key: "w1", label: "합성 전투력 비율", pct: 40, adjustable: true },
        { key: "w2", label: "합성 참여 비율", pct: 60, adjustable: true },
      ],
    },
    sheet_default: { ratios: [{ key: "w1", pct: 40 }, { key: "w2", pct: 60 }] },
  });
  const pair = weightPair(start);
  assert.equal(pair.a.key, "w2");
  assert.equal(pair.a.role, "participation");
  assert.equal(pair.a.value, 60);
  assert.equal(pair.b.key, "w1");
  assert.equal(pair.b.role, "power");
});
