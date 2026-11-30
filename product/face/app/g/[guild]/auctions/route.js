import { invalidateGuild } from "../../../../lib/cache";
import { badRequestResponse, cookieValue, csrfRejected, deniedResponse, redirectFace, unauthorizedResponse } from "../../../../lib/http";
import { refusalFor } from "../../../../lib/bids/refusal";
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
  // G2: a visible result for every press (the redirect used to say nothing).
  let notice =
    { close: "auction-closed", extend: "auction-extended", attach_photo: "auction-photo", cancel: "auction-result-cancelled" }[action] ||
    "auction-opened";
  try {
    if (action === "close") {
      await access.store.closeAuction({ auctionId: get(form, "auction_id"), actorId });
    } else if (action === "extend") {
      await access.store.extendAuction({
        auctionId: get(form, "auction_id"),
        actorId,
        hours: get(form, "hours"),
      });
    } else if (action === "attach_photo") {
      // D70: an operator attaches a kept read photo to an auction; the photo then lives 24h past the close.
      const imageId = get(form, "image_id");
      if (!/^[0-9a-f-]{36}$/i.test(imageId)) {
        return badRequestResponse("사진을 골라 주세요.", `/g/${guild}?area=bid`);
      }
      await access.store.attachTempImageToAuction({ guildId: guild, imageId, auctionId: get(form, "auction_id"), actorId });
    } else if (action === "cancel") {
      await access.store.cancelAuctionResult({
        resultId: get(form, "result_id"),
        reason: get(form, "reason"),
        actorId,
      });
    } else {
      const opened = await access.store.openAuction({
        guildId: guild,
        eventId: get(form, "event_id"),
        lootId: get(form, "loot_id"),
        item: get(form, "item"),
        category: get(form, "category"),
        qty: get(form, "qty"),
        startMinor: get(form, "start_minor"),
        actorId,
      });
      // 045: the same item, kind and qty within a minute returns the auction already open; say so.
      if (opened?.duplicate) notice = "auction-repeat";
    }
  } catch (err) {
    const code = err?.code || String(err?.message || "");
    if (code === "not_operator" || String(code).includes("not_operator")) {
      return deniedResponse();
    }
    // 정정·마감·연장 규칙 거절은 403 상태를 그대로 두고, 사유를 모달에 보여 준다.
    return deniedResponse(refusalFor(err, "이 작업은 처리하지 못했어요."), `/g/${guild}?area=bid`);
  }
  await invalidateGuild(guild);
  return redirectFace(request, guild, {
    role: access.role,
    area: "bid",
    period,
    notice,
  });
}
