// G2 (SQL 045): what makes two writes "the same" for the repeat guard.
// The Postgres store sends these to guildops_v07.*_once / claim_reward_record; the fixture store compares the
// same keys in memory. Nothing here computes an amount.

export const REPEAT_WINDOW_MS = 60 * 1000;
// The reward form key: the same rendered form sent again within 10 minutes is the same press.
export const ONCE_KEY_WINDOW_MS = 10 * 60 * 1000;

// The reward form's one-time key (features/staff/view.js draws a fresh one each render). Anything that is not a
// plain uuid is ignored, so a made-up value cannot reach the database.
export function onceKey(value) {
  const text = String(value ?? "").trim().toLowerCase();
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(text) ? text : "";
}

export function auctionKey({ item, category, qty, lootId }) {
  return [String(item ?? "").trim(), String(category ?? "").trim(), String(Number(qty) || 1), String(lootId ?? "")].join("\u001f");
}

export function withdrawalKey({ characterId, receiveCharacterId, amountMinor }) {
  return [String(characterId), String(receiveCharacterId || characterId), String(amountMinor ?? "")].join("\u001f");
}

// Key-ordered JSON so the same terms always give the same text (Postgres jsonb does the same on its side).
export function stableJson(value) {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value)
      .sort()
      .map((key) => `${JSON.stringify(key)}:${stableJson(value[key])}`)
      .join(",")}}`;
  }
  return JSON.stringify(value);
}
