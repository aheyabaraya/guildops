import { CREATOR } from "../../../../lib/fixture";
import { deniedResponse, readForm, redirectFace } from "../../../../lib/http";

export async function POST(request, context) {
  const { guild } = await context.params;
  const fields = await readForm(request);
  if (fields.role === "member") return deniedResponse();
  if (fields.role !== "approver" || fields.actor === CREATOR) {
    return redirectFace(request, guild, {
      role: fields.role === "approver" ? "approver" : "operator",
      area: "approve",
      period: fields.period,
      notice: "same",
    });
  }
  return redirectFace(request, guild, {
    role: "approver",
    area: "approve",
    period: fields.period,
    notice: "held",
  });
}
