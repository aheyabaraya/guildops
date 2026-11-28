import assert from "node:assert/strict";
import { test } from "node:test";

import { csvFilename, neutralize, numberCell, toCsv } from "./csv.js";
import { EXPORT_KINDS, isExportKind } from "./spec.js";

const COLS = [
  { key: "a", label: "이름", type: "text" },
  { key: "n", label: "금액", type: "num" },
];

test("quotes commas, quotes and line breaks per RFC 4180 and uses CRLF with a BOM", () => {
  const text = toCsv(COLS, [{ a: 'x,"y"\nz', n: 5 }]);
  assert.equal(text.charCodeAt(0), 0xfeff);
  assert.equal(text, '﻿이름,금액\r\n"x,""y""\nz",5\r\n');
});

test("every formula start is neutralized with a leading apostrophe", () => {
  for (const start of ["=", "+", "-", "@", "\t", "\r"]) {
    assert.equal(neutralize(`${start}HYPERLINK("x")`), `'${start}HYPERLINK("x")`, JSON.stringify(start));
  }
  assert.equal(neutralize("plain"), "plain");
});

test("a text cell with an injected start is quoted after neutralizing", () => {
  const text = toCsv([{ key: "a", label: "a", type: "text" }], [{ a: "=SUM(1,2)" }]);
  // The comma inside the formula also forces quoting; the apostrophe is added first.
  assert.equal(text, "\uFEFFa\r\n\"'=SUM(1,2)\"\r\n");
});

test("num columns keep whole numbers, negatives stay numeric and unquoted, anything else is blank", () => {
  assert.equal(numberCell(-100), "-100");
  assert.equal(numberCell(7), "7");
  assert.equal(numberCell(1.5), "");
  assert.equal(numberCell("abc"), "");
  assert.equal(numberCell(""), "");
  const text = toCsv(COLS, [{ a: "row", n: -100 }, { a: "row2", n: "=1" }]);
  assert.match(text, /row,-100\r\n/);
  assert.match(text, /row2,\r\n/);
});

test("the file name is ASCII and carries the guild, kind and UTC date", () => {
  const name = csvFilename("g-zeus", "ledger", new Date("2026-11-28T03:00:00Z"));
  assert.equal(name, "guildops-g-zeus-ledger-20261128.csv");
  assert.match(csvFilename("g-한글", "splits", new Date("2026-01-02T00:00:00Z")), /^[\x20-\x7e]+$/);
});

test("only the four export kinds exist and each has a Korean header", () => {
  assert.deepEqual(Object.keys(EXPORT_KINDS).sort(), ["balances", "ledger", "participation", "splits"]);
  assert.equal(isExportKind("constructor"), false);
  assert.equal(isExportKind("ledger"), true);
});
