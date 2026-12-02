import { getStore } from "../../lib/data";
import { readSession, revokeSession } from "../../lib/data/session";
import { isShowcaseSession } from "../../lib/showcase";
import { clearSessionCookie, cookieValue, csrfRejected, requireSameOrigin } from "../../lib/http";

export const dynamic = "force-dynamic";

export async function POST(request) {
  if (!requireSameOrigin(request)) return csrfRejected();
  const store = getStore();
  const session = await readSession(store, cookieValue(request));
  // D107: a showcase user is shared by every visitor with that role, so 모든 기기에서 나가기 ends only this session.
  if (isShowcaseSession(session)) {
    await revokeSession(store, session);
  } else if (session?.userId && typeof store.revokeAllSessions === "function") {
    await store.revokeAllSessions(session.userId);
  }
  const response = new Response(null, { status: 303, headers: { Location: new URL("/", request.url).href } });
  return clearSessionCookie(response);
}
