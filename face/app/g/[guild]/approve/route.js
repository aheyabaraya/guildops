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
  return redirectFace(request, guild, {
    role: access.role,
    area: "approve",
    period: fields.period,
    notice: "held",
  });
}
