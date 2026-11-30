import { invalidateGuild } from "../../../../../lib/cache";
import { parseContentKind } from "../../../../../lib/content-kind";
import {
  badRequestResponse,
  deniedResponse,
  gateWrite,
  redirectFace,
  unauthorizedResponse,
} from "../../../../../lib/http";
import { confirmRead, rowsFromForm } from "../../../../../lib/screenshot/confirm.js";
import { valuesFromForm } from "../../../../../lib/record/engine-record.js";

// The engine-side reasons that mean "no engine here" keep the one-line notice; every other reason gets its own sentence.
const NO_ENGINE = new Set(["engine_off", "engine_unavailable", "engine_missing", "engine_failed", "no_layout", "calc_off"]);
function noticeForRefusal(code) {
  return NO_ENGINE.has(code) ? "engine-needed" : `calc-${code}`;
}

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
  const contentKind = parseContentKind(fields.content_kind);
  if (!contentKind) return badRequestResponse("보탐 또는 공성만 고를 수 있어요.");
  const confirmed = await confirmRead({
    store: access.store,
    guildId: guild,
    actorId: access.session?.userId,
    kind,
    rows: rowsFromForm(fields),
    boss: fields.boss_name,
    contentKind,
    saleMinor: fields.sale_minor,
    splitMethod: fields.split_method,
    splitPcts: fields.split_pcts,
    groupId: fields.group || null,
    values: valuesFromForm(fields.form),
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
  // 040: a reward read with no one on the roster: same notices as the manual form (tonight).
  // The legacy one-kind confirms (loot, participation) keep their notice; the terms wait the same way.
  if (confirmed?.awaitsRoster && kind === "raid") {
    return redirectFace(request, guild, {
      role: access.role,
      area: "guild",
      tab: "raids",
      period: fields.period,
      notice: "reward-awaits-roster",
    });
  }
  if (confirmed?.noDraft && kind === "raid") {
    return redirectFace(request, guild, { role: access.role, area: "raid", period: fields.period, notice: "reward-needs-roster" });
  }
  if (confirmed?.rosterOnly && kind !== "combat_power") {
    return redirectFace(request, guild, {
      role: access.role,
      area: "guild",
      tab: "raids",
      period: fields.period,
      notice: "roster-saved",
    });
  }
  const failed = Number(confirmed?.auctionFailed) || 0;
  // A refused record says why (one sentence per reason); the attendance stays and nothing is written.
  const refused = confirmed?.calcUnresolved?.length ? noticeForRefusal(confirmed.calcUnresolved[0]) : null;
  return redirectFace(request, guild, {
    role: access.role,
    area,
    period: fields.period,
    notice: refused || notice,
    auction_failed: failed > 0 ? String(failed) : "",
  });
}
