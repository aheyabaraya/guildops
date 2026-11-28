// Distribution policy versions, Postgres store (029b). Every rule lives in the SQL functions.
function jsonOf(value) {
  if (value == null) return null;
  return typeof value === "string" ? JSON.parse(value) : value;
}

export function ratioPostgresMethods(asUser) {
  return {
    async proposeDistributionVersion({ guildId, actorId, note, ratios }) {
      const list = Array.isArray(ratios) ? ratios : [];
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.propose_distribution_version(${guildId}, ${actorId}::uuid, ${String(note || "")}, ${JSON.stringify(list)}::jsonb) as id`;
        return { id: Number(rows[0]?.id) };
      });
    },
    async approveDistributionVersion({ guildId, actorId, policyId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.approve_distribution_version(${guildId}, ${actorId}::uuid, ${Number(policyId)}::bigint) as version`;
        return { version: Number(rows[0]?.version) };
      });
    },
    async distributionPolicyRead({ guildId, userId }) {
      return asUser(userId, async (tx) => {
        const rows = await tx`select guildops_v07.distribution_policy_read(${guildId}, ${userId}::uuid) as r`;
        return jsonOf(rows[0]?.r);
      });
    },
  };
}
