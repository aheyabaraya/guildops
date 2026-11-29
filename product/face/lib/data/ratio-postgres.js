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
        const rows = await tx`select guildops_v07.propose_distribution_version(${guildId}, ${actorId}::uuid, ${String(note || "")}, ${tx.json(list)}::jsonb) as id`;
        return { id: Number(rows[0]?.id) };
      });
    },
    // The workbook the guild's last confirmed intake came from: the reference the work server reads a nomination against.
    async latestWorkbookRef({ guildId, actorId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`select workbook_ref from guildops_v07.ingest_jobs where guild_id = guild_uuid(${guildId}) and status = 'done' order by finished_at desc nulls last limit 1`;
        return String(rows[0]?.workbook_ref || "");
      });
    },
    // A nomination of the cells a formula number came from (038). `ratio` is the cut row the adoption would add.
    async proposeEvidenceDraft({ guildId, actorId, note, ratio, evidence }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.propose_evidence_draft(${guildId}, ${actorId}::uuid, ${String(note || "")}, ${tx.json(ratio)}::jsonb, ${tx.json(evidence)}::jsonb) as id`;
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
