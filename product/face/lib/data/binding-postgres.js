// B3 and B5 on Postgres (028). Every rule lives in binding_screen_read and export_rows.
function jsonOf(value) {
  if (value == null) return null;
  return typeof value === "string" ? JSON.parse(value) : value;
}

export function bindingPostgresMethods(asUser) {
  return {
    // Sheet results for one guild, all screens. Null when the actor is not a member.
    async bindingScreens({ guildId, userId }) {
      return asUser(userId, async (tx) => {
        const rows = await tx`select guildops_v07.binding_screen_read(${guildId}, ${userId}::uuid, null) as r`;
        return jsonOf(rows[0]?.r);
      });
    },
    async exportRows(guildId, userId, kind, period) {
      return asUser(userId, async (tx) => {
        const rows = await tx`select guildops_v07.export_rows(${guildId}, ${userId}::uuid, ${kind}, ${period}) as r`;
        return jsonOf(rows[0]?.r) || [];
      });
    },
  };
}
