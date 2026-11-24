import { ROLES, replyCode } from "../../../../lib/fixture";
import { readForm, redirectFace } from "../../../../lib/http";

export async function POST(request, context) {
  const { guild } = await context.params;
  const fields = await readForm(request);
  const role = ROLES.includes(fields.role) ? fields.role : "member";
  return redirectFace(request, guild, {
    role,
    area: fields.area,
    tab: fields.tab,
    period: fields.period,
    reply: replyCode(fields.question),
    event: fields.event,
  });
}
