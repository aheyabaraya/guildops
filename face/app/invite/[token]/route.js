import { NextResponse } from "next/server";

import { getStore } from "../../../lib/data";
import { createSession } from "../../../lib/data/session";
import { attachSessionCookie, deniedResponse } from "../../../lib/http";

export const dynamic = "force-dynamic";

export async function GET(request, context) {
  const { token } = await context.params;
  const store = getStore();
  const redeemed = await store.redeemInvite(token);
  if (!redeemed?.ok) {
    return deniedResponse("이 초대는 쓸 수 없어요.");
  }
  const sessionToken = await createSession(store, redeemed.userId, "invite");
  const dest = new URL(`/g/${redeemed.guildId}`, request.url);
  const response = NextResponse.redirect(dest, 303);
  return attachSessionCookie(response, sessionToken);
}
