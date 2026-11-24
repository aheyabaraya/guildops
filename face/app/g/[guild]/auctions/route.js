import { invalidateGuild } from "../../../../lib/cache";
import { cookieValue, csrfRejected, deniedResponse, redirectFace, unauthorizedResponse } from "../../../../lib/http";
import { resolveWriteAccess } from "../../../../lib/data/access";
import { sameOrigin } from "../../../../lib/data/csrf";

function get(form, key) {
  const value = form.get(key);
  return value == null ? "" : String(value);
}

export async function POST(request, context) {
  if (!sameOrigin(request)) return csrfRejected();
  const { guild } = await context.params;
  const form = await request.formData();
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint: get(form, "role"),
    cookieValue: cookieValue(request),
    roles: ["operator"],
  });
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  const action = get(form, "action") || "open";
  const period = get(form, "period");
  const actorId = access.session?.userId;
  try {
    if (action === "close") {
      await access.store.closeAuction({ auctionId: get(form, "auction_id"), actorId });
    } else if (action === "extend") {
      await access.store.extendAuction({
        auctionId: get(form, "auction_id"),
        actorId,
        hours: get(form, "hours"),
      });
    } else if (action === "cancel") {
      await access.store.cancelAuctionResult({
        resultId: get(form, "result_id"),
        reason: get(form, "reason"),
        actorId,
      });
    } else {
      await access.store.openAuction({
        guildId: guild,
        eventId: get(form, "event_id"),
        lootId: get(form, "loot_id"),
        item: get(form, "item"),
        category: get(form, "category"),
        qty: get(form, "qty"),
        startMinor: get(form, "start_minor"),
        actorId,
      });
    }
  } catch (err) {
    const code = err?.code || String(err?.message || "");
    if (code === "not_operator" || String(code).includes("not_operator")) {
      return deniedResponse();
    }
    return deniedResponse();
  }
  await invalidateGuild(guild);
  return redirectFace(request, guild, {
    role: access.role,
    area: "bid",
    period,
    notice: "ok",
  });
}
