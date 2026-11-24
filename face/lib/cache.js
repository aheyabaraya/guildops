export const cacheHooks = {
  revalidateTag: async (tag) => {
    const { revalidateTag } = await import("next/cache");
    return revalidateTag(tag);
  },
};

export function guildCacheTag(guild) {
  return "g:" + String(guild || "");
}

export async function invalidateGuild(guild) {
  if (!guild) return;
  await cacheHooks.revalidateTag(guildCacheTag(guild));
}
