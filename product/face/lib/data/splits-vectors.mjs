import { splitByPower, splitCustomPct, splitEqual, splitSheetFormula } from "./splits.js";

function pack(result) {
  const out = { remainder: Number(result.remainder) };
  if (result.each !== undefined) out.each = Number(result.each);
  if (result.shares) out.shares = result.shares.map(Number);
  return out;
}

const report = {
  equal: pack(splitEqual(100n, 3)),
  power: pack(splitByPower(100n, [10n, 20n, 30n])),
  custom: pack(splitCustomPct(100n, [40, 40, 20])),
  sheet: pack(
    splitSheetFormula(
      100n,
      { w_participation: 0.5, w_power: 0.5 },
      [
        { participation: 1, power: 100 },
        { participation: 1, power: 300 },
      ],
    ),
  ),
};

process.stdout.write(`${JSON.stringify(report)}\n`);
