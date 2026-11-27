import { invalidateGuild } from "../../../../lib/cache";
import { ROLES } from "../../../../lib/fixture";
import { inviteRoleAllowed } from "../../../../lib/invite-roles";
import { deniedResponse, gateWrite, inviteCreatedResponse } from "../../../../lib/http";

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const role = ROLES.includes(fields.invite_role) ? fields.invite_role : "member";
  const isAdmin = Boolean(access.session?.userId) && (await access.store.isAdmin(access.session.userId));
  if (!inviteRoleAllowed(role, isAdmin)) {
    return deniedResponse("이 역할은 만들 수 없어요.");
  }
  const created = await access.store.createInvite({
    guildId: guild,
    createdBy: access.session?.userId,
    role,
  });
  await invalidateGuild(guild);
  const link = new URL(created.path, request.url);
  return inviteCreatedResponse(`${link.origin}${created.path}`);
}
