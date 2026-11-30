// 040: what happens to a reward written with no one checked. Not a roster-only record and no people:
// - equal_split / combat_power / ratio_weights (043, 참여·전투력 비율): the terms wait on the event, and the first roster
//   save makes the draft (awaitsRoster). A ratio draft takes the ratio version approved when it is made;
// - custom / sheet_formula: they need the people first, so nothing waits and no draft is made (noDraft).
// Both stores (lib/data/postgres.js, lib/data/fixture.js) use this; SQL 040/043 (events_reward_terms_check) holds the same rule.
export const WAITING_METHODS = new Set(["equal_split", "combat_power", "ratio_weights"]);
export function rewardWithoutRoster({ participants, onlyRoster, splitMethod, saleMinor }) {
  const people = Array.isArray(participants) ? participants.filter(Boolean).length : 0;
  if (people || onlyRoster) return { terms: null, result: {} };
  const method = splitMethod || "equal_split";
  if (!WAITING_METHODS.has(method)) return { terms: null, result: { noDraft: "needs_participants" } };
  const budget = Number(saleMinor);
  return {
    terms: { method, budget_minor: Number.isInteger(budget) && budget >= 0 ? budget : 0 },
    result: { awaitsRoster: true },
  };
}
