// G2: the fixture side of SQL 045. Same rule: the same write from the same person within 60 seconds is a repeat,
// and a repeat only matches a write that is still live.
import { ONCE_KEY_WINDOW_MS, REPEAT_WINDOW_MS, stableJson } from "../write-once.js";

function guards(state) {
  state.writeGuards = state.writeGuards || [];
  return state.writeGuards;
}

export function recentGuard(state, { guildId, actorId, action, key, now = Date.now(), windowMs = REPEAT_WINDOW_MS }) {
  return (
    guards(state)
      .filter(
        (row) =>
          row.guildId === guildId &&
          row.actorId === actorId &&
          row.action === action &&
          row.key === key &&
          now - row.at < windowMs,
      )
      .at(-1) || null
  );
}

export function rememberGuard(state, { guildId, actorId, action, key, target = null, now = Date.now() }) {
  guards(state).push({ guildId, actorId, action, key, target, at: now });
}

export function onceFixtureMethods(state) {
  return {
    async claimRewardRecord({ guildId, actorId, terms }) {
      const key = stableJson(terms || {});
      if (recentGuard(state, { guildId, actorId, action: "reward_record", key, windowMs: ONCE_KEY_WINDOW_MS })) return false;
      rememberGuard(state, { guildId, actorId, action: "reward_record", key });
      return true;
    },
    async releaseRewardRecord({ guildId, actorId, terms }) {
      const key = stableJson(terms || {});
      state.writeGuards = guards(state).filter(
        (row) => !(row.guildId === guildId && row.actorId === actorId && row.action === "reward_record" && row.key === key),
      );
    },
  };
}
