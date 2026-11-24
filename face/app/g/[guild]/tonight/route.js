import { invalidateGuild } from "../../../../lib/cache";
import { gateWrite, redirectFace } from "../../../../lib/http";

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  await access.store.recordAttendance({
    guildId: guild,
    actorId: access.session?.userId,
    boss: fields.boss_name,
    participants: fields.participant,
    saleMinor: fields.sale_minor,
    splitMethod: fields.split_method,
    splitPcts: fields.split_pcts,
  });
  await invalidateGuild(guild);
  return redirectFace(request, guild, {
    role: access.role,
    area: "raid",
    period: fields.period,
    notice: "draft-preview",
  });
}
