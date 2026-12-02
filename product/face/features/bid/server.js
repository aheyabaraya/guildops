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
  const raidRows = typeof access.store.listRaidEvidence === "function" ? await access.store.listRaidEvidence({ guildId: guild, userId }) : [];
  const raidImages = raidRows.map((row) => ({
    id: row.id,
    label: `읽은 사진 · ${Math.max(0, Math.round((Date.parse(row.expiresAt) - Date.now()) / 3600e3))}시간 뒤 사라져요`,
  }));
  return (
    <BidView
      guild={guild}
      role={role}
      state={state}
      auctions={packed.auctions || []}
      loot={packed.loot || []}
      characterId={packed.characterId || access.characterId || ""}
      bidEligibility={packed.bidEligibility || "participants"}
      raidImages={raidImages}
    />
  );
}
