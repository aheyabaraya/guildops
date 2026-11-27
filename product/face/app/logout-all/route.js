import { getStore } from "../../lib/data";
import { readSession } from "../../lib/data/session";
import { clearSessionCookie, cookieValue, csrfRejected, requireSameOrigin } from "../../lib/http";

export const dynamic = "force-dynamic";

export async function POST(request) {
  if (!requireSameOrigin(request)) return csrfRejected();
  const store = getStore();
  const session = await readSession(store, cookieValue(request));
  if (session?.userId && typeof store.revokeAllSessions === "function") {
    await store.revokeAllSessions(session.userId);
  }
  const response = new Response(null, { status: 303, headers: { Location: new URL("/", request.url).href } });
  return clearSessionCookie(response);
}
