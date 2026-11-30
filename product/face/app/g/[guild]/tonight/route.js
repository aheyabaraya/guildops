import { invalidateGuild } from "../../../../lib/cache";
import { parseContentKind } from "../../../../lib/content-kind";
import { badRequestResponse, gateWrite, redirectFace } from "../../../../lib/http";
import { onceKey } from "../../../../lib/write-once";

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const contentKind = parseContentKind(fields.content_kind);
  if (!contentKind) return badRequestResponse("보탐 또는 공성만 고를 수 있어요.");
  const actorId = access.session?.userId;
  // 045: the form carries a key made when it was drawn. The same key again (a second press, a resend) is a
  // repeat of the press before: write nothing. A post without a key (no page, older page) is not guarded.
  const once = onceKey(fields.once);
  const terms = once ? { once } : null;
  if (terms && !(await access.store.claimRewardRecord({ guildId: guild, actorId, terms }))) {
    return redirectFace(request, guild, { role: access.role, area: "raid", period: fields.period, notice: "reward-repeat" });
  }
  let recorded;
  try {
    recorded = await access.store.recordAttendance({
      guildId: guild,
      actorId,
      boss: fields.boss_name,
      contentKind,
      participants: fields.participant,
      saleMinor: fields.sale_minor,
      splitMethod: fields.split_method,
      splitPcts: fields.split_pcts,
    });
  } catch (err) {
    await invalidateGuild(guild);
    // Nothing was written by this press (or only attendance the next press may add again): let it be sent again.
    if (terms) await access.store.releaseRewardRecord({ guildId: guild, actorId, terms }).catch(() => {});
    // 036: the sheet formula needs the calc engine; no draft, attendance kept (same rule as calc-unresolved).
    if (err?.code === "ratio_needs_calc" || String(err?.message || "").includes("ratio_needs_calc")) {
      return redirectFace(request, guild, { role: access.role, area: "raid", period: fields.period, notice: "engine-needed" });
    }
    // 043: 참여·전투력 비율 without approved weights: nothing was written.
    if (err?.code === "not_template_weights" || String(err?.message || "").includes("not_template_weights")) {
      return redirectFace(request, guild, { role: access.role, area: "raid", period: fields.period, notice: "ratio-not-approved" });
    }
    throw err;
  }
  await invalidateGuild(guild);
  if (recorded?.calcUnresolved?.length) {
    // The sheet calc could not take the record: no draft was made, and the attendance stays.
    return redirectFace(request, guild, { role: access.role, area: "raid", period: fields.period, notice: "calc-unresolved" });
  }
  // 043: a present member without combat power: no 참여·전투력 비율 draft (never 0); the reward waits on the record.
  if (recorded?.ratioUnresolved) {
    return redirectFace(request, guild, { role: access.role, area: "guild", tab: "raids", period: fields.period, notice: "ratio-missing-power" });
  }
  // 040: no one checked. Equal/power rewards wait for the roster (the first roster save makes the draft);
  // custom and sheet formula need the people first, so nothing was drafted. Neither is "계산됨".
  if (recorded?.awaitsRoster) {
    return redirectFace(request, guild, {
      role: access.role,
      area: "guild",
      tab: "raids",
      period: fields.period,
      notice: "reward-awaits-roster",
    });
  }
  if (recorded?.noDraft) {
    return redirectFace(request, guild, { role: access.role, area: "raid", period: fields.period, notice: "reward-needs-roster" });
  }
  if (recorded?.rosterOnly) {
    return redirectFace(request, guild, {
      role: access.role,
      area: "guild",
      tab: "raids",
      period: fields.period,
      notice: "roster-saved",
    });
  }
  return redirectFace(request, guild, {
    role: access.role,
    area: "raid",
    period: fields.period,
    notice: "draft-preview",
    record_event: recorded?.eventId ? String(recorded.eventId) : "",
  });
}
