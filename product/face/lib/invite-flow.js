import { getStore } from "./data/store.js";
import {
  SESSION_MAX_AGE,
  clientIpHash,
  redeemInviteCreateSession,
} from "./data/session.js";
import {
  attachInviteCookie,
  attachSessionCookie,
  clearInviteCookie,
  csrfRejected,
  deniedResponse,
  inviteConfirmPage,
  inviteCookieValue,
  refusalResponse,
  requireSameOrigin,
} from "./http.js";

// A used, expired or unknown invite is a normal page with a way back, never a 500 (QA 2026-12-01: pressing the
// join button twice, or on an invite already used, failed with the database's invite_used).
export const INVITE_REFUSALS = {
  used: { status: 409, message: "이미 쓴 초대예요. 이 링크로는 한 번만 들어올 수 있어요. 이미 들어왔다면 아래에서 처음 화면으로 가요. 아니면 총무에게 새 링크를 받아요." },
  expired: { status: 410, message: "초대 기간이 지났어요. 총무에게 새 링크를 받아요." },
  invalid: { status: 404, message: "이 초대를 찾지 못했어요. 링크를 다시 확인하거나 총무에게 새 링크를 받아요." },
  rate_limited: { status: 429, message: "잠시 뒤에 다시 눌러 주세요. 짧은 시간에 너무 많이 시도했어요." },
  // 059: the invite's character got an owner after the invite was made. The invite is not used; nothing is taken over.
  character_taken: { status: 409, message: "이 캐릭터는 이미 다른 사람과 연결됐어요. 총무에게 새 초대를 받아요." },
};

export function inviteRefusal(reason) {
  const entry = INVITE_REFUSALS[reason] || INVITE_REFUSALS.invalid;
  return refusalResponse(entry.status, entry.message, "/");
}

export async function inviteGet(_request, context) {
  const { token } = await context.params;
  if (!token) return deniedResponse("이 초대는 쓸 수 없어요.");
  const response = inviteConfirmPage();
  return attachInviteCookie(response, token);
}

export async function invitePost(request) {
  if (!requireSameOrigin(request)) return csrfRejected();
  const token = inviteCookieValue(request);
  if (!token) {
    // The second press of a button already answered (the first cleared the invite cookie) lands here too.
    return deniedResponse("이 초대는 쓸 수 없어요. 이미 들어왔다면 아래에서 처음 화면으로 가요.", "/");
  }
  const store = getStore();
  const redeemed = await redeemInviteCreateSession(store, {
    inviteToken: token,
    expiresAt: new Date(Date.now() + SESSION_MAX_AGE * 1000),
    ipHash: clientIpHash(request),
  });
  if (!redeemed?.ok) {
    return clearInviteCookie(inviteRefusal(redeemed?.reason));
  }
  // 같은 출처 경로만 쓴다(redirectFace와 같은 이유). request.url의 호스트를 옮기지 않는다.
  // D110 (P2-5): welcome=1 shows the one-time "…로 들어왔어요" line on 내 현황; the page drops it from the address.
  const response = new Response(null, { status: 303, headers: { Location: `/g/${redeemed.guildId}?welcome=1` } });
  attachSessionCookie(response, redeemed.sessionToken);
  return clearInviteCookie(response);
}
