import { invalidateGuild } from "../../../../lib/cache";
import { ROLES } from "../../../../lib/fixture";
import { gateWrite, inviteCreatedResponse } from "../../../../lib/http";

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const role = ROLES.includes(fields.invite_role) ? fields.invite_role : "member";
  const created = await access.store.createInvite({
    guildId: guild,
    createdBy: access.session?.userId,
    role,
  });
  await invalidateGuild(guild);
  const link = new URL(created.path, request.url);
  return inviteCreatedResponse(`${link.origin}${created.path}`);
}
