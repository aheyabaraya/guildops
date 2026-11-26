import { invalidateGuild } from "../../../../../lib/cache";
import { deniedResponse, gateWrite, redirectFace, unauthorizedResponse } from "../../../../../lib/http";
import { confirmRead, rowsFromForm } from "../../../../../lib/screenshot/confirm.js";

export const runtime = "nodejs";

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  const kind = fields.kind || "unknown";
  const confirmed = await confirmRead({
    store: access.store,
    guildId: guild,
    actorId: access.session?.userId,
    kind,
    rows: rowsFromForm(fields),
    boss: fields.boss_name,
    saleMinor: fields.sale_minor,
    splitMethod: fields.split_method,
    splitPcts: fields.split_pcts,
  });
  await invalidateGuild(guild);
  const area = kind === "combat_power" ? "power" : "raid";
  const notice =
    kind === "combat_power"
      ? "power-saved"
      : kind === "raid"
        ? "draft-preview"
        : kind === "loot" || kind === "participation"
          ? "screenshot-saved"
          : "screenshot-saved";
  const failed = Number(confirmed?.auctionFailed) || 0;
  return redirectFace(request, guild, {
    role: access.role,
    area,
    period: fields.period,
    notice,
    auction_failed: failed > 0 ? String(failed) : "",
  });
}
