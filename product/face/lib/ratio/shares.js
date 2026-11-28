// Distribution ratios (B ratio), shaped by A's distribution-policy contract (v0.1 proposal).
// Pure: no I/O. A ratio row has key, label, pct (0..100 integer, or null for a formula literal),
// adjustable. Money is integer minor units (BigInt); the rounding remainder is the guild residue.

export const METHOD_LABEL = {
  equal_split: "엔빵",
  combat_power: "전투력",
  sheet_formula: "시트 공식",
  custom: "기타 %",
};
export const ORIGIN_LABEL = { sheet: "시트 기준", template: "템플릿" };
export const SCOPE_NOTE = "공성·포인트·세금은 이 화면 밖이에요. 시트 기준 그대로 두고 조정하지 않아요.";
export const REMAINDER_NOTE = "나누어 떨어지지 않은 금액은 길드 잔여로 둬요. 한 사람에게 몰아주지 않아요.";

// Percent inputs (integers 0..100). Anything else is refused before it reaches the store.
export function parsePct(value) {
  const text = String(value ?? "").trim();
  if (!/^\d{1,3}$/.test(text)) return { ok: false, reason: "bad_percent" };
  const n = Number(text);
  return n >= 0 && n <= 100 ? { ok: true, pct: n } : { ok: false, reason: "bad_percent" };
}

// The pct-bearing rows (adjustable or fixed) must sum to exactly 100.
export function pctSum(rows) {
  return rows.reduce((acc, row) => (row.pct == null ? acc : acc + Number(row.pct)), 0);
}

export function sumCheck(rows) {
  const total = pctSum(rows);
  return total === 100 ? { ok: true, total } : { ok: false, total, reason: "pct_not_100" };
}

// Money for one budget, row by row. pct null rows get nothing (formula literals are not shares).
export function amountsByRatio(budget, rows) {
  const total = BigInt(String(budget || 0));
  let given = 0n;
  const out = rows.map((row) => {
    const amount = row.pct == null ? 0n : (total * BigInt(row.pct)) / 100n;
    given += amount;
    return { key: row.key, label: row.label, amount: amount.toString() };
  });
  return { rows: out, residue: (total - given).toString() };
}

// What a member may see of a policy: the approved version without source cells.
export function memberView(policy) {
  if (!policy || !policy.approved) return null;
  const { approved } = policy;
  return {
    version: approved.version,
    method: approved.method,
    origin: approved.origin,
    approved_at: approved.approved_at,
    ratios: (approved.ratios || []).map((row) => ({ key: row.key, label: row.label, pct: row.pct, adjustable: row.adjustable })),
  };
}
