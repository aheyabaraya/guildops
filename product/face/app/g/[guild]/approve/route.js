import { invalidateGuild } from "../../../../lib/cache";
import { CREATOR } from "../../../../lib/fixture";
import { gateWrite, redirectFace } from "../../../../lib/http";

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["approver", "operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  if (access.role !== "approver" || fields.actor === CREATOR) {
    return redirectFace(request, guild, {
      role: access.role,
      area: "approve",
      period: fields.period,
      notice: "same",
    });
  }
  try {
    await access.store.approveAndPost({
      guildId: guild,
      actorId: access.session?.userId,
      runId: fields.run_id,
      idemKey: fields.run_id || `approve:${guild}`,
    });
    await invalidateGuild(guild);
  } catch (err) {
    const code = err?.code || String(err?.message || "");
    if (code === "approver_must_differ" || String(code).includes("approver_must_differ")) {
      return redirectFace(request, guild, {
        role: access.role,
        area: "approve",
        period: fields.period,
        notice: "same",
      });
    }
    if (String(code).includes("roster_not_confirmed")) {
      return redirectFace(request, guild, {
        role: access.role,
        area: "approve",
        period: fields.period,
        notice: "roster-not-confirmed",
      });
    }
    return redirectFace(request, guild, {
      role: access.role,
      area: "approve",
      period: fields.period,
      notice: "held",
    });
  }
  return redirectFace(request, guild, {
    role: access.role,
    area: "approve",
    period: fields.period,
    notice: "posted",
  });
}
