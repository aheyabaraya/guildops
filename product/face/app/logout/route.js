import { NextResponse } from "next/server";

import { getStore } from "../../lib/data";
import { readSession, revokeSession } from "../../lib/data/session";
import { clearSessionCookie, cookieValue, csrfRejected, requireSameOrigin } from "../../lib/http";

export async function POST(request) {
  if (!requireSameOrigin(request)) return csrfRejected();
  const store = getStore();
  const session = await readSession(store, cookieValue(request));
  if (session) await revokeSession(store, session);
  const response = NextResponse.redirect(new URL("/", request.url), 303);
  return clearSessionCookie(response);
}
