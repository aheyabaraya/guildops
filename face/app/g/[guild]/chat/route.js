import { replyCode } from "../../../../lib/fixture";
import { gateWrite, redirectFace } from "../../../../lib/http";

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["member", "operator", "approver"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  return redirectFace(request, guild, {
    role: access.role,
    area: fields.area,
    tab: fields.tab,
    period: fields.period,
    reply: replyCode(fields.question),
    event: fields.event,
  });
}
