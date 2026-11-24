import { GuildFace } from "../../../components/GuildFace";
import { loadFrame } from "../../../lib/frame";
import { one } from "../../../lib/fixture";

export const dynamic = "force-dynamic";

export default async function GuildPage({ params, searchParams }) {
  const { guild } = await params;
  const query = await searchParams;
  const forced = one(query.frame) === "1";
  const enabled = process.env.GUILDOPS_FACE_LIVE !== "0";
  const frame = forced || enabled ? loadFrame(guild) : null;
  return <GuildFace guild={guild} query={query} frame={frame} />;
}
