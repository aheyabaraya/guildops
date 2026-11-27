import assert from "node:assert/strict";
import { test } from "node:test";

import { splitByPower, splitCustomPct, splitEqual, splitSheetFormula } from "./splits.js";

test("100 among 3 equal is 33 each and guild remainder 1", () => {
  const result = splitEqual(100n, 3);
  assert.equal(result.each, 33n);
  assert.equal(result.remainder, 1n);
  assert.deepEqual(result.shares, [33n, 33n, 33n]);
});

test("power split with a missing power raises missing_power", () => {
  assert.throws(() => splitByPower(100n, [10n, null, 20n]), { message: "missing_power" });
  assert.throws(() => splitByPower(100n, [10n, 0n, 20n]), { message: "missing_power" });
});

test("custom pct summing 99 raises pct_not_100", () => {
  assert.throws(() => splitCustomPct(100n, [40, 40, 19]), { message: "pct_not_100" });
});

test("unknown sheet formula raises formula_unresolved", () => {
  assert.throws(
    () => splitSheetFormula(100n, { formula: "legacy-v2" }, [{ participation: 1, power: 100 }]),
    { message: "formula_unresolved" },
  );
});

test("weighted participation and power uses input-cell weights", () => {
  const result = splitSheetFormula(
    100n,
    { w_participation: 0.5, w_power: 0.5 },
    [
      { participation: 1, power: 100 },
      { participation: 1, power: 300 },
    ],
  );
  assert.deepEqual(result.shares, [41n, 58n]);
  assert.equal(result.remainder, 1n);
});

test("power split floors shares and leaves guild remainder", () => {
  const result = splitByPower(100n, [10n, 20n, 30n]);
  assert.deepEqual(result.shares, [16n, 33n, 50n]);
  assert.equal(result.remainder, 1n);
});
