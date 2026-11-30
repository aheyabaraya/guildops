/** Face-test mirror of guildops_v07 split functions. Amounts are bigint. */

function asBudget(budget) {
  const value = typeof budget === "bigint" ? budget : BigInt(budget);
  if (value < 0n) throw new Error("budget_negative");
  return value;
}

export function splitEqual(budget, n) {
  const b = asBudget(budget);
  const count = Number(n);
  if (!Number.isInteger(count) || count <= 0) throw new Error("n_required");
  const each = b / BigInt(count);
  const remainder = b - each * BigInt(count);
  return { each, remainder, shares: Array.from({ length: count }, () => each) };
}

export function splitByPower(budget, powers) {
  const b = asBudget(budget);
  if (!Array.isArray(powers) || powers.length === 0) throw new Error("missing_power");
  const values = powers.map((item) => {
    if (item == null) throw new Error("missing_power");
    const value = typeof item === "bigint" ? item : BigInt(item);
    if (value === 0n) throw new Error("missing_power");
    return value;
  });
  const total = values.reduce((sum, item) => sum + item, 0n);
  const shares = values.map((item) => (b * item) / total);
  const remainder = b - shares.reduce((sum, item) => sum + item, 0n);
  return { shares, remainder };
}

function floorPct(budget, pct) {
  const text = String(pct);
  if (/^-?\d+$/.test(text)) {
    return (budget * BigInt(text)) / 100n;
  }
  const [whole, frac = ""] = text.split(".");
  const scale = BigInt(frac.length);
  const digits = BigInt(`${whole}${frac}` || "0");
  const den = 100n * 10n ** scale;
  return (budget * digits) / den;
}

export function splitCustomPct(budget, pcts) {
  const b = asBudget(budget);
  if (!Array.isArray(pcts) || pcts.length === 0) throw new Error("pct_not_100");
  const sum = pcts.reduce((total, item) => total + Number(item), 0);
  if (sum !== 100) throw new Error("pct_not_100");
  const shares = pcts.map((item) => floorPct(b, item));
  const remainder = b - shares.reduce((total, item) => total + item, 0n);
  return { shares, remainder };
}

function weightOf(params, keys) {
  if (!params || typeof params !== "object") return null;
  for (const key of keys) {
    if (params[key] != null && params[key] !== "") return Number(params[key]);
  }
  return null;
}

export function splitSheetFormula(budget, params, rows) {
  const b = asBudget(budget);
  if (!params || typeof params !== "object" || Array.isArray(params)) {
    throw new Error("formula_unresolved");
  }
  if (!Array.isArray(rows) || rows.length === 0) throw new Error("formula_unresolved");
  const wPartRaw = weightOf(params, ["w_participation", "adopted_attendance"]);
  const wPowRaw = weightOf(params, ["w_power", "adopted_power"]);
  if (wPartRaw == null && wPowRaw == null) throw new Error("formula_unresolved");
  const wPart = wPartRaw == null ? 0 : wPartRaw;
  const wPow = wPowRaw == null ? 0 : wPowRaw;
  if (wPart === 0 && wPow === 0) throw new Error("formula_unresolved");
  if (wPow !== 0) {
    for (const row of rows) {
      if (row == null || row.power == null || Number(row.power) === 0) {
        throw new Error("missing_power");
      }
    }
  }
  const powerSum = rows.reduce((total, row) => total + Number(row?.power || 0), 0);
  if (wPow !== 0 && powerSum === 0) throw new Error("missing_power");
  const scores = rows.map((row) => {
    const part = Number(row?.participation || 0);
    const power = Number(row?.power || 0);
    const pnorm = powerSum === 0 ? 0 : power / powerSum;
    return wPart * part + wPow * pnorm;
  });
  const scoreSum = scores.reduce((total, item) => total + item, 0);
  if (scoreSum === 0) throw new Error("formula_unresolved");
  const scale = 1_000_000_000n;
  const scaled = scores.map((score) => BigInt(Math.floor(score * 1e9)));
  const scaledSum = scaled.reduce((total, item) => total + item, 0n);
  const shares = scaled.map((score) => (b * score) / scaledSum);
  const remainder = b - shares.reduce((total, item) => total + item, 0n);
  void scale;
  return { shares, remainder };
}

export const SPLIT_METHODS = [
  { id: "equal_split", label: "엔빵" },
  { id: "combat_power", label: "전투력" },
  { id: "sheet_formula", label: "시트 공식" },
  { id: "custom", label: "기타 %" },
];

export function parsePcts(raw) {
  return String(raw || "")
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => Number(part));
}

// Mirror of SQL 043 split_weighted_pools: w1% of the pot equally among the present members, w2% by combat power.
// share_i = floor(B x (w1 x P + w2 x n x p_i) / (100 x n x P)). A null or 0 power is missing_power when w2 > 0.
export function splitWeightedPools(budget, wParticipation, wPower, powers) {
  const b = asBudget(budget);
  const w1 = Number(wParticipation);
  const w2 = Number(wPower);
  if (!Number.isInteger(w1) || !Number.isInteger(w2) || w1 < 0 || w2 < 0 || w1 + w2 !== 100) throw new Error("pct_not_100");
  if (!Array.isArray(powers) || powers.length === 0) throw new Error("participants_required");
  const n = BigInt(powers.length);
  let total = 1n;
  if (w2 > 0) {
    total = 0n;
    for (const item of powers) {
      if (item == null || item === "") throw new Error("missing_power");
      const value = typeof item === "bigint" ? item : BigInt(item);
      if (value <= 0n) throw new Error("missing_power");
      total += value;
    }
  }
  const den = 100n * n * total;
  const shares = powers.map((item) => {
    const p = w2 > 0 ? (typeof item === "bigint" ? item : BigInt(item)) : 0n;
    return (b * (BigInt(w1) * total + BigInt(w2) * n * p)) / den;
  });
  const remainder = b - shares.reduce((sum, item) => sum + item, 0n);
  return { shares, remainder };
}
