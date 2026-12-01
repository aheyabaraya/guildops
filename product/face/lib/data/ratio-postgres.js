// Distribution policy versions, Postgres store (029b). Every rule lives in the SQL functions.
function jsonOf(value) {
  if (value == null) return null;
  return typeof value === "string" ? JSON.parse(value) : value;
}

// The ratio functions' refusal codes. asUser wraps every database error as v07_query_failed and names only a shared
// list of codes, so the ratio store names its own here (the route turns the code into a sentence).
export const RATIO_CODES = [
  "not_operator", "not_approver", "draft_exists", "ratios_missing", "duplicate_key", "bad_percent", "not_adjustable",
  "derived_rate", "pct_not_100", "method_unknown", "method_fixed_by_sheet", "bad_sheet", "no_policy", "not_a_draft",
  "approver_must_differ", "not_staff", "not_template_weights",
];
export function ratioCodeOf(err) {
  if (err?.code && RATIO_CODES.includes(err.code)) return err.code;
  const text = `${err?.message || ""} ${err?.cause?.message || ""}`;
  return RATIO_CODES.find((code) => text.includes(code)) || err?.code || null;
}
function named(asUser) {
  return async (userId, fn) => {
    try {
      return await asUser(userId, fn);
    } catch (err) {
      const code = ratioCodeOf(err);
      if (code) err.code = code;
      throw err;
    }
  };
}

export function ratioPostgresMethods(rawAsUser) {
  const asUser = named(rawAsUser);
  return {
    async proposeDistributionVersion({ guildId, actorId, note, ratios }) {
      const list = Array.isArray(ratios) ? ratios : [];
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.propose_distribution_version(${guildId}, ${actorId}::uuid, ${String(note || "")}, ${tx.json(list)}::jsonb) as id`;
        return { id: Number(rows[0]?.id) };
      });
    },
    // 041: every guild can start a draft. `sheet` is the work server's policy, read on the app server (never the browser).
    async proposeRatioDraft({ guildId, actorId, note, method, ratios, sheet }) {
      const list = Array.isArray(ratios) ? ratios : [];
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.propose_ratio_draft(${guildId}, ${actorId}::uuid, ${String(note || "")}, ${method || null}, ${tx.json(list)}::jsonb, ${sheet ? tx.json(sheet) : null}::jsonb) as id`;
        return { id: Number(rows[0]?.id) };
      });
    },
    async approveDistributionVersion({ guildId, actorId, policyId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.approve_distribution_version(${guildId}, ${actorId}::uuid, ${Number(policyId)}::bigint) as version`;
        return { version: Number(rows[0]?.version) };
      });
    },
    // 050: the waiting draft for 반영 대기 (version, proposer, created). Null for members, and on a database
    // without 050 yet (the desk then shows what distribution_policy_read gives: version and whose draft it is).
    async ratioDraftBrief({ guildId, userId }) {
      try {
        return await asUser(userId, async (tx) => {
          const rows = await tx`select guildops_v07.ratio_draft_brief(${guildId}, ${userId}::uuid) as r`;
          return jsonOf(rows[0]?.r);
        });
      } catch (err) {
        if (err?.cause?.code === "42883" || err?.code === "42883") return null;
        throw err;
      }
    },
    async distributionPolicyRead({ guildId, userId }) {
      return asUser(userId, async (tx) => {
        const rows = await tx`select guildops_v07.distribution_policy_read(${guildId}, ${userId}::uuid) as r`;
        return jsonOf(rows[0]?.r);
      });
    },
  };
}
