import { invalidateGuild } from "../../../../lib/cache";
import { cookieValue, csrfRejected, deniedResponse, redirectFace, unauthorizedResponse } from "../../../../lib/http";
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
  const roleHint = get(form, "role");
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint,
    cookieValue: cookieValue(request),
    roles: ["member", "operator", "approver"],
  });
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  const action = get(form, "action") || "place";
  const period = get(form, "period");
  try {
    if (action === "withdraw") {
      await access.store.withdrawBid({
        auctionId: get(form, "auction_id"),
        characterId: get(form, "character_id") || access.characterId,
        actorId: access.session?.userId,
      });
    } else {
      await access.store.placeBid({
        auctionId: get(form, "auction_id"),
        characterId: get(form, "character_id") || access.characterId,
        min: get(form, "min_minor"),
        max: get(form, "max_minor"),
        actorId: access.session?.userId,
      });
    }
  } catch (err) {
    // 상태 코드 403과 원장 무변경은 그대로. 사유 문장과 돌아갈 링크만 붙인다(모달이 문장을 보여 준다).
    return deniedResponse(refusalFor(err, "이 입찰은 할 수 없어요."), `/g/${guild}?area=bid`);
  }
  await invalidateGuild(guild);
  return redirectFace(request, guild, {
    role: access.role,
    area: "bid",
    period,
    notice: action === "withdraw" ? "bid-withdrawn" : "bid-placed",
  });
}
