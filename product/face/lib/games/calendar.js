// Weekly reset (patch day/time) per game. One place. Not in the screenshot-read game
// profile JSON, because that whole profile is sent to the model as input.
// Values stay null until min confirms them (D65 rule: a source and status are required).
// Shape: { weekday: 1-7 (Mon=1), time: "HH:MM", timezone: "Asia/Seoul", status, source }
export const WEEKLY_RESET = {
  zeus: null,
  lordsnine: null,
  hit2: null,
};

export function weeklyResetFor(game) {
  return WEEKLY_RESET[game] || null;
}
