import { cookies } from "next/headers";
import { forbidden, unauthorized } from "next/navigation";

import { GuildFace } from "../../../components/GuildFace";
import { resolveGuildAccess } from "../../../lib/data/access";
import { COOKIE } from "../../../lib/data/session";
import { one } from "../../../lib/fixture";
import { loadFrame } from "../../../lib/frame";

export const dynamic = "force-dynamic";

export default async function GuildPage({ params, searchParams }) {
  const { guild } = await params;
  const query = await searchParams;
  const jar = await cookies();
  const access = await resolveGuildAccess({
    guildId: guild,
    roleHint: one(query.role),
    cookieValue: jar.get(COOKIE)?.value,
  });
  if (!access.ok) {
    if (access.status === 401) unauthorized();
    forbidden();
  }
  const forced = one(query.frame) === "1";
  const enabled = process.env.GUILDOPS_FACE_LIVE !== "0";
  const frame = forced || enabled ? loadFrame(guild) : null;
  const extras =
    typeof access.store.getFaceState === "function"
      ? await access.store.getFaceState({
          guildId: guild,
          userId: access.session?.userId,
          role: access.role,
        })
      : { splitMethod: "equal_split", splitPreview: null, pendingRuns: [], userId: access.session?.userId || "" };
  return (
    <GuildFace
      guild={guild}
      query={{ ...query, role: access.role }}
      frame={frame}
      signedIn={Boolean(access.session)}
      extras={extras}
    />
  );
}
