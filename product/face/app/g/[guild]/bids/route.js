import { invalidateGuild } from "../../../../lib/cache";
import { cookieValue, csrfRejected, deniedResponse, redirectFace, unauthorizedResponse } from "../../../../lib/http";
import { refusalFor } from "../../../../lib/bids/refusal";
import { resolveWriteAccess } from "../../../../lib/data/access";
import { sameOrigin } from "../../../../lib/data/csrf";

function get(form, key) {
  const value = form.get(key);
  return value == null ? "" : String(value);
}

async function refusalContext(access, guild, characterId) {
  let bidEligibility = "participants";
  try {
    if (typeof access.store.bidEligibility === "function") {
      bidEligibility = await access.store.bidEligibility(guild, access.session?.userId || "");
    }
  } catch {
    // 정책을 읽지 못하면 DB 기본값(participants)의 문장을 쓴다.
  }
  return { bidEligibility, hasCharacter: Boolean(characterId) };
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
    // 자격 거절은 길드의 입찰 자격 정책과 내 캐릭터 연결 여부로 이유를 말한다.
    const context = await refusalContext(access, guild, get(form, "character_id") || access.characterId);
    return deniedResponse(refusalFor(err, "이 입찰은 할 수 없어요.", context), `/g/${guild}?area=bid`);
  }
  await invalidateGuild(guild);
  return redirectFace(request, guild, {
    role: access.role,
    area: "bid",
    period,
    notice: action === "withdraw" ? "bid-withdrawn" : "bid-placed",
  });
}
