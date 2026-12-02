import { invalidateGuild } from "./cache.js";
import { ROLES } from "./fixture.js";
import { inviteRoleAllowed } from "./invite-roles.js";
import { INVITE_CHARACTER_REFUSALS, LINK_NOTICE_BY_CODE, inviteCharacterCheck } from "./member-link.js";
import { showcaseBlocks, SHOWCASE_REFUSALS } from "./showcase.js";
import { badRequestResponse, deniedResponse, gateWrite, inviteCreatedResponse, redirectFace, refusalResponse } from "./http.js";

// POST /g/[guild]/invites. 059: a member invite may carry one roster character with no owner yet (empty = 나중에
// 연결). The joining member is linked to it on redemption. Picked by the operator, never matched by name (D93).
// Operator/approver invites (admin only) keep working as before and carry no character.
export async function invitesPost(request, context, { roles = ["operator"] } = {}) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, roles);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  // D107: nobody joins the shared showcase guild by invite (067 refuses it in SQL too).
  if (showcaseBlocks(access.guild, "invite")) return refusalResponse(SHOWCASE_REFUSALS.blocked.status, SHOWCASE_REFUSALS.blocked.message, `/g/${guild}`);
  const role = ROLES.includes(fields.invite_role) ? fields.invite_role : "member";
  const isAdmin = Boolean(access.session?.userId) && (await access.store.isAdmin(access.session.userId));
  if (!inviteRoleAllowed(role, isAdmin)) {
    return deniedResponse("이 역할은 만들 수 없어요.");
  }
  const back = `/g/${guild}`;
  const refuse = (reason) => {
    const refusal = INVITE_CHARACTER_REFUSALS[reason];
    return refusalResponse(refusal.status, refusal.message, back);
  };
  let characterId = null;
  if (role === "member") {
    const checked = await inviteCharacterCheck(access.store, { guildId: guild, userId: access.session?.userId, characterId: fields.character_id });
    if (!checked.ok) return refuse(checked.reason);
    characterId = checked.characterId;
  }
  let created;
  try {
    created = await access.store.createInvite({ guildId: guild, createdBy: access.session?.userId, role, characterId });
  } catch (err) {
    // The database checks again (059): the character got an owner or left the guild between the read and the write.
    if (err?.code === "invite_character_taken") return refuse("taken");
    if (err?.code === "invite_character_missing") return refuse("missing");
    throw err;
  }
  await invalidateGuild(guild);
  const link = new URL(created.path, request.url);
  return inviteCreatedResponse(`${link.origin}${created.path}`, `${back}?area=guild&tab=roster`);
}

// POST /g/[guild]/members — 059 명단 › 구성원 연결 (operator only, audited in the database).
// - link: a member of this guild with no character gets one roster character with no owner. One character per member,
//   never two owners. The operator picks both; nothing is matched by name (D93).
// - unlink: the character has no owner again. Needs the confirm box (confirm_unlink=yes).
export const LINK_ACTIONS = new Set(["link", "unlink"]);

export async function membersPost(request, context, { roles = ["operator"], actions = LINK_ACTIONS } = {}) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, roles);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const action = String(fields.action || "");
  if (!actions.has(action)) return badRequestResponse("알 수 없는 작업이에요.");
  // D107: the showcase member's character link is shared by every visitor; it is not changed from the screen.
  if (showcaseBlocks(access.guild, action === "unlink" ? "member_unlink" : "member_link")) {
    return refusalResponse(SHOWCASE_REFUSALS.blocked.status, SHOWCASE_REFUSALS.blocked.message, `/g/${guild}`);
  }
  const back = (notice) =>
    redirectFace(request, guild, { role: access.role, area: "guild", tab: "roster", period: fields.period, notice });
  const characterId = String(fields.character_id || "").trim();
  const actorId = access.session?.userId;
  try {
    if (action === "link") {
      const memberId = String(fields.member_id || "").trim();
      if (!memberId || !characterId) return back("member-link-pick");
      await access.store.linkMemberCharacter({ guildId: guild, actorId, memberId, characterId });
      await invalidateGuild(guild);
      return back("member-linked");
    }
    if (!characterId) return back("member-link-pick");
    if (fields.confirm_unlink !== "yes") return back("member-unlink-confirm");
    await access.store.unlinkMemberCharacter({ guildId: guild, actorId, characterId });
    await invalidateGuild(guild);
    return back("member-unlinked");
  } catch (err) {
    const notice = LINK_NOTICE_BY_CODE[err?.code];
    if (notice) return back(notice);
    throw err;
  }
}
