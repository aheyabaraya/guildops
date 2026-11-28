import { invalidateGuild } from "../../../../lib/cache";
import { badRequestResponse, gateWrite, redirectFace } from "../../../../lib/http";

// Rejects a draft (approver only, not the one who made it). A calc-backed draft also puts its record back.
export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["approver"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const reason = String(fields.reason || "").trim().slice(0, 200);
  if (!reason) return badRequestResponse("반려 이유를 적어 주세요.");
  if (!fields.run_id) return badRequestResponse("반려할 초안을 골라 주세요.");
  let notice = "rejected";
  try {
    const out = await access.store.rejectDraft({
      guildId: guild,
      actorId: access.session?.userId,
      runId: fields.run_id,
      reason,
    });
    notice = out?.restored ? "rejected-restored" : "rejected";
    await invalidateGuild(guild);
  } catch (err) {
    const code = String(err?.code || err?.message || "");
    if (code.includes("reject_not_supported")) notice = "reject-unavailable";
    else if (code.includes("same_person")) notice = "same";
    else notice = "held";
  }
  return redirectFace(request, guild, { role: access.role, area: "approve", period: fields.period, notice });
}
