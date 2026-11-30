// G2: the reward write's repeat guard (SQL 045 claim_reward_record / release_reward_record).
// Auctions and withdrawals call their *_once wrappers directly from bids-postgres.js and bank-postgres.js.
import { stableJson } from "../write-once.js";

export function oncePostgresMethods(asUser) {
  return {
    async claimRewardRecord({ guildId, actorId, terms }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.claim_reward_record(${guildId}, ${actorId}::uuid, ${stableJson(terms || {})}::jsonb) as ok
        `;
        return Boolean(rows[0]?.ok);
      });
    },
    async releaseRewardRecord({ guildId, actorId, terms }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.release_reward_record(${guildId}, ${actorId}::uuid, ${stableJson(terms || {})}::jsonb)`;
      });
    },
  };
}
