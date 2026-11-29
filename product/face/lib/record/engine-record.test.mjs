import assert from "node:assert/strict";
import { test } from "node:test";

import { buildEngineRecord, resolveGroup, valuesFromForm } from "./engine-record.js";

const MEMBERS = [{ id: "m1", name: "합성캐릭터1" }, { id: "m2", name: "합성캐릭터2" }];
const LAYOUT = {
  defaultGroup: "g1",
  groups: [
    { id: "g1", shape: "budget_marks", content: "boss", fields: ["budget", "mark:합성캐릭터1", "mark:합성캐릭터2"] },
    { id: "g2", shape: "rate_rows", content: "other", fields: ["value:품목A", "value:품목B"] },
    { id: "g3", shape: "rate_rows", content: "other", fields: ["value:품목A"] },
  ],
};

test("no layout is unresolved: no draft is made", () => {
  assert.deepEqual(buildEngineRecord({ layout: null, groupId: "g1" }), { ok: false, unresolved: ["no_layout"] });
});

test("budget_marks: the sale and the marks of the present members, with the group id", () => {
  const out = buildEngineRecord({ layout: LAYOUT, groupId: "g1", members: MEMBERS, presentIds: ["m1"], saleMinor: "1000" });
  assert.equal(out.ok, true);
  assert.deepEqual(out.record, { group: "g1", budget: "1000", "mark:합성캐릭터1": 1, "mark:합성캐릭터2": 0 });
});

test("budget_marks without a sale or with a member the layout lacks is refused", () => {
  assert.deepEqual(buildEngineRecord({ layout: LAYOUT, groupId: "g1", members: MEMBERS, presentIds: ["m1"], saleMinor: "" }).unresolved, ["budget_missing"]);
  const other = [{ id: "m9", name: "없는이름" }];
  assert.deepEqual(buildEngineRecord({ layout: LAYOUT, groupId: "g1", members: other, presentIds: [], saleMinor: "1000" }).unresolved, ["name_not_on_layout"]);
});

test("rate_rows: only the typed values, no budget and no marks", () => {
  const out = buildEngineRecord({ layout: LAYOUT, groupId: "g2", values: { "value:품목A": "3", "value:품목B": "" } });
  assert.equal(out.ok, true);
  assert.deepEqual(out.record, { group: "g2", "value:품목A": 3 });
});

test("rate_rows: a field the layout lacks, a bad number, or no value is refused", () => {
  assert.deepEqual(buildEngineRecord({ layout: LAYOUT, groupId: "g2", values: { "value:품목Z": "3" } }).unresolved, ["layout_field"]);
  assert.deepEqual(buildEngineRecord({ layout: LAYOUT, groupId: "g2", values: { "value:품목A": "-1" } }).unresolved, ["bad_value"]);
  assert.deepEqual(buildEngineRecord({ layout: LAYOUT, groupId: "g2", values: {} }).unresolved, ["no_values"]);
});

test("the group: the chosen one, else the default, else the only one; several and none chosen is ambiguous", () => {
  assert.equal(resolveGroup(LAYOUT, "g3").group.id, "g3");
  assert.equal(resolveGroup(LAYOUT, "nope").unresolved[0], "group_unknown");
  assert.equal(resolveGroup({ defaultGroup: null, groups: [LAYOUT.groups[0]] }, null).group.id, "g1");
  assert.equal(resolveGroup({ defaultGroup: null, groups: LAYOUT.groups }, null).unresolved[0], "group_ambiguous");
});

test("valuesFromForm keeps only value: entries", () => {
  const form = new Map([["value:품목A", "2"], ["group", "g2"], ["sale_minor", "5"]]);
  form.entries = () => form[Symbol.iterator]();
  assert.deepEqual(valuesFromForm(form), { "value:품목A": "2" });
  assert.deepEqual(valuesFromForm(null), {});
});

const DERIVED_LAYOUT = {
  defaultGroup: "d1",
  groups: [
    { id: "d1", shape: "rate_rows", content: "boss", fields: ["value:합성인물1", "value:합성인물2"], acceptsTotal: true, rate: "derived", rateReason: "" },
    { id: "f1", shape: "rate_rows", content: "boss", fields: ["value:합성인물1"], acceptsTotal: false, rate: "fixed", rateReason: "rate_literals" },
  ],
};

test("a derived group takes the sale total as the record's total and the typed values; no budget", () => {
  const out = buildEngineRecord({ layout: DERIVED_LAYOUT, groupId: "d1", saleMinor: "1000", values: { "value:합성인물1": "3", "value:합성인물2": "5" } });
  assert.equal(out.ok, true);
  assert.deepEqual(out.record, { group: "d1", total: 1000, "value:합성인물1": 3, "value:합성인물2": 5 });
  assert.equal("budget" in out.record, false);
});

test("a derived group without a sale total, or with a bad one, is refused", () => {
  const values = { "value:합성인물1": "3" };
  assert.deepEqual(buildEngineRecord({ layout: DERIVED_LAYOUT, groupId: "d1", saleMinor: "", values }).unresolved, ["total_missing"]);
  assert.deepEqual(buildEngineRecord({ layout: DERIVED_LAYOUT, groupId: "d1", saleMinor: "0", values }).unresolved, ["bad_total"]);
  assert.deepEqual(buildEngineRecord({ layout: DERIVED_LAYOUT, groupId: "d1", saleMinor: "abc", values }).unresolved, ["bad_total"]);
});

test("a fixed group takes no total at all, even when a sale amount is on the form", () => {
  const out = buildEngineRecord({ layout: DERIVED_LAYOUT, groupId: "f1", saleMinor: "1000", values: { "value:합성인물1": "2" } });
  assert.equal(out.ok, true);
  assert.deepEqual(out.record, { group: "f1", "value:합성인물1": 2 });
});

test("a drifted group takes no record: the relation broke on the last upload, so the sale total waits for the sheet check", () => {
  const drifted = { ...LAYOUT, groups: LAYOUT.groups.map((g) => (g.id === "g2" ? { ...g, rateReason: "rate_drift" } : g)) };
  const out = buildEngineRecord({ layout: drifted, groupId: "g2", members: MEMBERS, presentIds: ["m1"], saleMinor: "1000", values: { "value:품목A": "2" } });
  assert.deepEqual(out, { ok: false, unresolved: ["rate_drift"] });
  const other = buildEngineRecord({ layout: drifted, groupId: "g3", members: MEMBERS, presentIds: ["m1"], saleMinor: "", values: { "value:품목A": "2" } });
  assert.equal(other.ok, true, "a group without drift still records");
});
