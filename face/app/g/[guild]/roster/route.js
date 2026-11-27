import { invalidateGuild } from "../../../../lib/cache";
import { parseContentKind } from "../../../../lib/content-kind";
import { badRequestResponse, gateWrite, redirectFace } from "../../../../lib/http";

// 명단 기록 (D84 ②): the operator records who was present at a boss raid or siege
// without a reward. Event and participation only; no settlement draft, no amounts.
export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const contentKind = parseContentKind(fields.content_kind);
  if (!contentKind) return badRequestResponse("보탐 또는 공성만 고를 수 있어요.");
  const participants = [...new Set((fields.participant || []).filter(Boolean))];
  if (!participants.length) return badRequestResponse("참석한 사람을 한 명 이상 골라 주세요.");
  const roster = typeof access.store.listRoster === "function" ? await access.store.listRoster(guild) : [];
  const known = new Set(roster.map((row) => String(row.id)));
  if (participants.some((id) => !known.has(String(id)))) {
    return badRequestResponse("명단에 없는 사람은 기록할 수 없어요.");
  }
  const name = String(fields.boss_name || "").trim().slice(0, 40) || "침공";
  await access.store.recordAttendance({
    guildId: guild,
    actorId: access.session?.userId,
    boss: name,
    contentKind,
    participants,
    saleMinor: "",
    loot: [],
    rosterOnly: true,
  });
  await invalidateGuild(guild);
  return redirectFace(request, guild, {
    role: access.role,
    area: "guild",
    tab: "raids",
    period: fields.period,
    notice: "roster-saved",
  });
}
