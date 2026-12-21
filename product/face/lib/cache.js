const payloadCache = new Map();

export const cacheHooks = {
  revalidateTag: async (tag) => {
    const { revalidateTag } = await import("next/cache");
    return revalidateTag(tag);
  },
};

export function guildCacheTag(guild) {
  return "g:" + String(guild || "");
}

export function faceReadCacheKey({ guild, area, tab, period, userKey, today }) {
  return [guild, area, tab || "", period, userKey || "anon", today || ""].join("\0");
}

export function readCachedPayload(key) {
  return payloadCache.get(key) || null;
}

export function writeCachedPayload(key, payload) {
  if (!payload || payload.status !== 200 || payload.staff != null) return false;
  payloadCache.set(key, payload);
  return true;
}

export function clearCachedGuild(guild) {
  const slug = String(guild || "");
  for (const key of [...payloadCache.keys()]) {
    if (key === slug || key.startsWith(slug + "\0")) payloadCache.delete(key);
  }
}

export function resetPayloadCache() {
  payloadCache.clear();
}

export async function invalidateGuild(guild) {
  if (!guild) return;
  clearCachedGuild(guild);
  await cacheHooks.revalidateTag(guildCacheTag(guild));
}
