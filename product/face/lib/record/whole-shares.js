// Shares are in-game currency, counted in whole units (D105, min 2026-12-02: "원단위 아니야, 실제로는 게임 내 재화").
// The sheet calc may give a member a fraction (a ratio that does not divide). Each line is floored to a whole unit and
// what the flooring leaves goes to the guild remainder line (D15: a remainder that does not divide is never given to
// one member). The draft's SQL (create_calc_draft, 031) writes remainder = budget − sum(lines), so lines + remainder
// equal the budget exactly. A budget that is itself not whole is still refused (amount_not_whole).

// Float noise from the engine (33.99999999999999 for 34) is not a fraction: within this distance of a whole number
// the value is that whole number.
const NOISE = 1e-6;

export function toWholeUnit(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return null;
  const near = Math.round(n);
  if (Math.abs(n - near) < NOISE) return near;
  return Math.floor(n);
}

// A budget is whole when it is a whole number (float noise allowed); null otherwise.
export function wholeBudget(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return null;
  const near = Math.round(n);
  return Math.abs(n - near) < NOISE ? near : null;
}

// Lines in either shape ({character_id, amount} or {characterId, amount}); each amount floored to a whole unit.
// A line whose amount is not a number keeps it, so the SQL refuses it as before (amount_invalid).
export function floorLines(lines) {
  return (lines || []).map((line) => {
    const whole = toWholeUnit(line.amount);
    return whole === null ? line : { ...line, amount: whole };
  });
}
