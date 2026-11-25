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
  requireSameOrigin,
} from "./http.js";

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
    return deniedResponse("이 초대는 쓸 수 없어요.");
  }
  const store = getStore();
  const redeemed = await redeemInviteCreateSession(store, {
    inviteToken: token,
    expiresAt: new Date(Date.now() + SESSION_MAX_AGE * 1000),
    ipHash: clientIpHash(request),
  });
  if (!redeemed?.ok) {
    return clearInviteCookie(deniedResponse("이 초대는 쓸 수 없어요."));
  }
  const dest = new URL(`/g/${redeemed.guildId}`, request.url);
  const response = new Response(null, { status: 303, headers: { Location: dest.href } });
  attachSessionCookie(response, redeemed.sessionToken);
  return clearInviteCookie(response);
}
