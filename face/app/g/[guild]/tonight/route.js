import { deniedResponse, readForm, redirectFace } from "../../../../lib/http";

export async function POST(request, context) {
  const { guild } = await context.params;
  const fields = await readForm(request);
  if (fields.role !== "operator") return deniedResponse();
  return redirectFace(request, guild, {
    role: "operator",
    area: "raid",
    period: fields.period,
    notice: "draft-held",
  });
}
