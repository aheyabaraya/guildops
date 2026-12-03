// §4.2 (D110): numbers on screen always carry thousands commas.
import test from "node:test";
import assert from "node:assert/strict";
import { formatNumber, formatSigned, figureMinor } from "./display.js";

const MINUS = "−";

test("formatNumber groups thousands", () => {
  assert.equal(formatNumber(10500), "10,500");
  assert.equal(formatNumber(999), "999");
  assert.equal(formatNumber(1000), "1,000");
  assert.equal(formatNumber(1234567), "1,234,567");
  assert.equal(formatNumber("41950"), "41,950");
});

test("formatNumber shows negatives with the minus sign and zero without a sign", () => {
  assert.equal(formatNumber(-50), `${MINUS}50`);
  assert.equal(formatNumber(-10500), `${MINUS}10,500`);
  assert.equal(formatNumber("-2000"), `${MINUS}2,000`);
  assert.equal(formatNumber(0), "0");
  assert.equal(formatNumber(-0), "0");
  assert.equal(formatNumber("0"), "0");
});

test("formatNumber keeps bigint strings exact and leaves non-numbers alone", () => {
  assert.equal(formatNumber("9007199254740993"), "9,007,199,254,740,993");
  assert.equal(formatNumber(10n ** 18n), "1,000,000,000,000,000,000");
  assert.equal(formatNumber(12.5), "12.5");
  assert.equal(formatNumber("1,000"), "1,000");
  assert.equal(formatNumber("abc"), "abc");
  assert.equal(formatNumber(null), "—");
  assert.equal(formatNumber(undefined), "—");
  assert.equal(formatNumber(""), "—");
  assert.equal(formatNumber(Number.NaN), "—");
  assert.equal(formatNumber(Infinity), "—");
});

test("formatSigned adds + to positive amounts only", () => {
  assert.equal(formatSigned(10500), "+10,500");
  assert.equal(formatSigned(-50), `${MINUS}50`);
  assert.equal(formatSigned(0), "0");
  assert.equal(formatSigned(null), "—");
});

test("figureMinor matches formatNumber (commas, minus sign, empty as —)", () => {
  assert.equal(figureMinor(41950), "41,950");
  assert.equal(figureMinor(-50), `${MINUS}50`);
  assert.equal(figureMinor(0), "0");
  assert.equal(figureMinor(null), "—");
  assert.equal(figureMinor(undefined), "—");
  assert.equal(figureMinor(""), "—");
  assert.equal(figureMinor(10500), formatNumber(10500));
});
