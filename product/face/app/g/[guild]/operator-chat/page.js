import { cookies } from "next/headers";
import { notFound, unauthorized } from "next/navigation";

import { OperatorChat } from "../../../../features/operator-chat/client/OperatorChat";
import { CHAT_ROLES, chatOwner, getChatStore } from "../../../../features/operator-chat/server/routes";
import { resolveWriteAccess } from "../../../../lib/data/access";
import { allowDevRoleOverride, sessionCookieName } from "../../../../lib/data/session";
import { one } from "../../../../lib/fixture";

export const dynamic = "force-dynamic";
export const metadata = { title: "총무 AI 대화 · GuildOps" };

// Separate feature first (갈래 C): not linked from the platform nav yet.
export default async function OperatorChatPage({ params, searchParams }) {
  const { guild } = await params;
  const query = await searchParams;
  const jar = await cookies();
  const cookieValue =
    jar.get(sessionCookieName())?.value || jar.get("go_session")?.value || jar.get("__Host-go_session")?.value || "";
  const roleHint = one(query.role) || "";
  const access = await resolveWriteAccess({ guildId: guild, roleHint, cookieValue, roles: CHAT_ROLES });
  if (!access.ok) {
    if (access.status === 401) unauthorized();
    notFound();
  }
  let conversations = [];
  try {
    conversations = await getChatStore().list(guild, chatOwner(access));
  } catch {
    conversations = []; // the list is a convenience; the client reloads it and shows the store's own message
  }
  return (
    <OperatorChat
      guild={guild}
      guildLabel={access.guild?.label || guild}
      roleHint={allowDevRoleOverride() && roleHint ? roleHint : ""}
      initialConversations={conversations}
      canAttach={access.role === "operator"}
    />
  );
}
