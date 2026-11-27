import { cookies } from "next/headers";

import { resolveGuildAccess } from "../../lib/data/access";
import { sessionCookieName } from "../../lib/data/session";
import { BidView } from "./view";

export async function BidArea({ guild, role, state }) {
  const jar = await cookies();
  const access = await resolveGuildAccess({
    guildId: guild,
    roleHint: role,
    cookieValue: jar.get(sessionCookieName())?.value || "",
  });
  const userId = access.session?.userId || "";
  const packed =
    typeof access.store.listAuctions === "function"
      ? await access.store.listAuctions(guild, userId)
      : { auctions: [], loot: [], characterId: access.characterId || "" };
  return (
    <BidView
      guild={guild}
      role={role}
      state={state}
      auctions={packed.auctions || []}
      loot={packed.loot || []}
      characterId={packed.characterId || access.characterId || ""}
    />
  );
}
